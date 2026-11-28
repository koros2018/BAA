"""墙方向标注（斜墙/弧形墙识别）回归测试。

classify 阶段 wall/window 实体在 properties 上扩展：
- orientation: "h" / "v" / "diag"（直线墙方向，10° 容差内视为正交轴）
- wall_arc: True（大半径弧墙，ARC radius>=2000 归为 wall 并标 wall_arc）

纯属性扩展：type/confidence 不变，规则匹配与金标准验收不受影响。
"""

import math

from src.baa_engine.drawing_parser import RawPrimitive
from src.baa_engine.semantic_analyzer.classify import (
    _line_orientation_angle_deg,
    _wall_orientation_label,
    _is_wall_arc_radius,
)


def _prim(dxf_type, layer, angle=None, points=None, radius=None):
    """构造最小 RawPrimitive（bbox 按 angle/radius 粗算，分类只用 props）。"""
    props = {}
    if angle is not None:
        rad = math.radians(angle)
        props["length"] = 3000.0
        props["angle"] = angle
        props["start_point"] = {"x": 0.0, "y": 0.0}
        props["end_point"] = {"x": 3000 * math.cos(rad), "y": 3000 * math.sin(rad)}
    if points:
        props["points"] = [(float(x), float(y)) for x, y in points]
        props["point_count"] = len(points)
        props["length"] = max(
            abs(b[0] - a[0]) + abs(b[1] - a[1]) for a, b in zip(points, points[1:])
        )
    if radius is not None:
        props["radius"] = radius
    return RawPrimitive(
        dxf_type=dxf_type,
        layer=layer,
        handle="TEST",
        bbox={"x": 0, "y": 0, "width": 3000, "height": 3000},
        properties=props,
    )


class TestWallOrientationLabel:
    def test_horizontal(self):
        assert _wall_orientation_label(0.0) == "h"
        assert _wall_orientation_label(179.0) == "h"

    def test_vertical(self):
        assert _wall_orientation_label(90.0) == "v"
        assert _wall_orientation_label(97.0) == "v"

    def test_diagonal(self):
        assert _wall_orientation_label(45.0) == "diag"
        assert _wall_orientation_label(30.0) == "diag"


class TestLineOrientationAngle:
    def test_line_angle_read_from_props(self):
        prim = _prim("LINE", "WALL", angle=45)
        assert abs(_line_orientation_angle_deg(prim) - 45.0) < 1e-9

    def test_lwpolyline_longest_segment(self):
        # 两段：长斜线（1000,1000）与短竖线；取斜线 45°
        prim = _prim(
            "LWPOLYLINE",
            "WALL",
            points=[(0, 0), (1000, 1000), (0, 500)],
        )
        assert abs(_line_orientation_angle_deg(prim) - 45.0) < 1e-9

    def test_no_geometry_returns_none(self):
        prim = _prim("LINE", "WALL")
        assert _line_orientation_angle_deg(prim) is None


class TestWallArcRadius:
    def test_large_radius_is_arc_wall(self):
        assert _is_wall_arc_radius(2000.0) is True
        assert _is_wall_arc_radius(5000.0) is True

    def test_door_arc_radius_not_arc_wall(self):
        assert _is_wall_arc_radius(1500.0) is False

    def test_invalid_radius_not_arc_wall(self):
        assert _is_wall_arc_radius(None) is False
        assert _is_wall_arc_radius("abc") is False


class TestEntityOrientationInjection:
    """实体层注入：wall 实体带 orientation，大半径 ARC 带 wall_arc。"""

    def test_diagonal_wall_line_gets_orientation_diag(self):
        prim = _prim("LINE", "WALL", angle=45)
        from src.baa_engine.semantic_analyzer.classify import _classify_by_geometry

        assert _classify_by_geometry(None, prim) == "wall"
        # 注入逻辑与 classify 主循环一致：diag 斜墙
        ang = _line_orientation_angle_deg(prim)
        assert _wall_orientation_label(ang) == "diag"

    def test_vertical_wall_line_gets_orientation_v(self):
        from src.baa_engine.semantic_analyzer.classify import (
            _classify_by_geometry,
            _line_orientation_angle_deg,
            _wall_orientation_label,
        )

        prim = _prim("LINE", "WALL", angle=90)
        assert _classify_by_geometry(None, prim) == "wall"
        assert _wall_orientation_label(_line_orientation_angle_deg(prim)) == "v"

    def test_large_arc_gets_wall_arc_flag(self):
        from src.baa_engine.semantic_analyzer.classify import _classify_by_geometry

        prim = _prim("ARC", "WALL", radius=3000)
        # 大半径 ARC 是弧形墙段（wall_arc），非窗（实测东莞通 69 个 ARC>=2000
        # 全部 bbox 4877~24118mm 远超真实窗宽，为弧形墙/装饰弧）。
        assert _classify_by_geometry(None, prim) == "wall"
        assert _is_wall_arc_radius(prim.properties.get("radius")) is True

    def test_door_arc_not_wall_arc(self):
        from src.baa_engine.semantic_analyzer.classify import _classify_by_geometry

        prim = _prim("ARC", "doors", radius=900)
        assert _classify_by_geometry(None, prim) == "door"
        assert _is_wall_arc_radius(prim.properties.get("radius")) is False


class TestEntityOrientationEndToEnd:
    """完整 SemanticAnalyzer 管线的实体级标注（非 helper 单测）。"""

    def _analyze(self, prim):
        from src.baa_engine.semantic_analyzer import SemanticAnalyzer

        out = SemanticAnalyzer().analyze([prim], [])
        return out.get("entities", [])

    def _wall_entities(self, ents):
        return [e for e in ents if e.get("type") == "wall"]

    def test_slanted_line_on_wall_layer_gets_diag(self):
        # 斜向 LINE 落在 WALL 层：图层规则命中 wall，几何角度 45° → orientation=diag
        prim = _prim("LINE", "WALL", angle=45)
        walls = self._wall_entities(self._analyze(prim))
        assert walls, "斜向 LINE 应识别为 wall 实体"
        assert all(e.get("properties", {}).get("orientation") == "diag" for e in walls)

    def test_large_arc_on_wall_layer_flagged_wall_arc(self):
        # 大半径 ARC 落在 WALL 层：图层规则短路为 wall（非 window），
        # 且半径>=2000 触发 wall_arc=True。
        prim = _prim("ARC", "WALL", radius=3000)
        walls = self._wall_entities(self._analyze(prim))
        assert walls, "墙图层上的大半径 ARC 应识别为 wall 实体"
        assert all(e.get("properties", {}).get("wall_arc") is True for e in walls)

    def test_door_arc_on_door_layer_not_wall_arc(self):
        # 门弧（半径 900，doors 层）：既非 wall 也非 wall_arc。
        prim = _prim("ARC", "doors", radius=900)
        ents = self._analyze(prim)
        assert not self._wall_entities(ents)
        assert not any(
            e.get("properties", {}).get("wall_arc") for e in ents
        )
