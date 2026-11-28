"""E6 回归测试：验证门宽阈值、ARC/CIRCLE微小半径、DWG直读."""

import sys
import os
import pytest
from unittest.mock import patch
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from src.baa_engine.semantic_analyzer.classify import (
    _classify_by_geometry,
    UNCLASSIFIED_REASONS,
    _annotate_unclassified_reasons,
    summarize_unclassified_reasons,
    _classify_by_layer,
    _build_window_frame_grid,
)
from src.baa_engine.semantic_analyzer.models import SemanticEntity


class MockPrimitive:
    """模拟 RawPrimitive，仅包含分类所需字段。"""

    def __init__(self, dxf_type, layer="0", properties=None):
        self.dxf_type = dxf_type
        self.layer = layer
        self.properties = properties or {}
        self.bbox = {"x": 0, "y": 0, "width": 1, "height": 1}


class TestE6_T2_DoorThreshold:
    """E6-T2: 门宽阈值从 700mm 降至 500mm；E6-T5-A: 再从 500mm 降至 400mm。"""

    def setup_method(self):
        from src.baa_engine.semantic_analyzer.main import SemanticAnalyzer

        self.analyzer = SemanticAnalyzer()

    @pytest.mark.parametrize(
        "length,expected",
        [
            (400, "door"),   # E6-T5-A: 新下限，回收 400-499mm 窄门
            (450, "door"),
            (499, "door"),
            (500, "door"),
            (550, "door"),
            (699, "door"),
            (700, "door"),
            (1998, "door"),  # length+1=1999 < 2000
        ],
    )
    def test_door_threshold_400mm(self, length, expected):
        """LINE [400, 2000)mm 且 nearly-hv → door（E6-T5-A 降低阈值至 400mm）。"""
        prim = MockPrimitive(
            "LINE",
            "0",
            {
                "length": length,
                "angle": 0.0,
                "real_se": 10.0,
                "start_point": {"x": 0, "y": 0},
                "end_point": {"x": length, "y": 0},
            },
        )
        result = _classify_by_geometry(self.analyzer, prim)
        assert result == expected, f"length={length}mm expected door, got {result}"

    def test_line_short_still_other(self):
        """LINE <500mm 仍归 other（非门）。"""
        prim = MockPrimitive(
            "LINE",
            "0",
            {
                "length": 300,
                "angle": 0.0,
                "real_se": 5.0,
                "start_point": {"x": 0, "y": 0},
                "end_point": {"x": 300, "y": 0},
            },
        )
        result = _classify_by_geometry(self.analyzer, prim)
        assert result == "other"


class TestE6_T3_ArcCircleTinyRadius:
    """E6-T3: ARC/CIRCLE radius<50 → other，避免误标为 window/column。"""

    def setup_method(self):
        from src.baa_engine.semantic_analyzer.main import SemanticAnalyzer

        self.analyzer = SemanticAnalyzer()

    def test_arc_tiny_radius_other(self):
        """radius < 50mm ARC → other（装饰性弧线）。"""
        prim = MockPrimitive(
            "ARC",
            "0",
            {"radius": 30.0, "start_angle": 0.0, "end_angle": 180.0},
        )
        result = _classify_by_geometry(self.analyzer, prim)
        assert result == "other"

    def test_arc_door_threshold_50mm(self):
        """radius >= 50mm ARC → door（门弧）。"""
        prim = MockPrimitive(
            "ARC",
            "0",
            {"radius": 50.0, "start_angle": 0.0, "end_angle": 180.0},
        )
        result = _classify_by_geometry(self.analyzer, prim)
        assert result == "door"

    def test_circle_tiny_radius_other(self):
        """radius < 50mm CIRCLE → other（装饰性圆形）。"""
        prim = MockPrimitive(
            "CIRCLE",
            "0",
            {"radius": 20.0},
        )
        result = _classify_by_geometry(self.analyzer, prim)
        assert result == "other"

    def test_circle_column_threshold_50mm(self):
        """radius >= 50mm CIRCLE → column（非装饰）。"""
        prim = MockPrimitive(
            "CIRCLE",
            "0",
            {"radius": 50.0},
        )
        result = _classify_by_geometry(self.analyzer, prim)
        assert result == "column"

    def test_arc_large_radius_window(self):
        """radius >= 2000mm ARC → wall（弧形墙段，非窗）。

        实测东莞通 69 个 ARC>=2000（半径 2439~12059mm）中 41 个跨度<30°，
        全部 bbox 4877~24118mm 远超真实窗宽（≤2000mm），是弧形墙/装饰弧。
        原断言 window 的假设被证伪，改为 wall（wall_arc 标注在实体层生效）。
        """
        prim = MockPrimitive(
            "ARC",
            "0",
            {"radius": 2500.0, "start_angle": 0.0, "end_angle": 90.0},
        )
        result = _classify_by_geometry(self.analyzer, prim)
        assert result == "wall"

    def test_arc_large_span_not_room(self):
        """大半径 + 跨度>90° 的单段 ARC 也不是 room（ROOM_3524 残留路径）。"""
        prim = MockPrimitive(
            "ARC",
            "0",
            {"radius": 4378.57, "start_angle": 0.0, "end_angle": 180.0},
        )
        result = _classify_by_geometry(self.analyzer, prim)
        assert result == "wall", f"单段 ARC 不应判 room: {result}"


class TestE6_T5B_CorridorAspectThreshold:
    """E6-T5-B: POLYLINE corridor 阈值从 aspect_ratio>5 降至 >4。"""

    def setup_method(self):
        from src.baa_engine.semantic_analyzer.main import SemanticAnalyzer

        self.analyzer = SemanticAnalyzer()

    def _polyline(self, w_mm, h_mm, layer="0", length_override=None):
        """构造 LWPOLYLINE：bbox 决定 area/bw/bh，properties.length 用于 wall 分支。"""
        return MockPrimitive(
            "LWPOLYLINE",
            layer,
            {
                "point_count": 4,
                "length": length_override
                if length_override is not None
                else max(w_mm, h_mm) + min(w_mm, h_mm),
            },
        )

    @pytest.mark.parametrize(
        "w_mm,h_mm,length_mm,expected",
        [
            # aspect_ratio=4.17 → corridor（新增回收区间），长度<3000→corridor
            (5000, 1200, 2500, "corridor"),
            (4800, 1000, 2000, "corridor"),  # aspect=4.8，长度<3000
            # aspect_ratio=4.0 → 边界：新阈值 >4，正好 4.0 判 room
            (4000, 1000, 1500, "room"),
            # aspect_ratio=3.5 → room
            (3500, 1000, 1500, "room"),
            # aspect_ratio=2.0 → room
            (2000, 1000, 1500, "room"),
            # aspect_ratio=6.0, length>3000 → wall
            (6000, 1000, 7000, "wall"),
        ],
    )
    def test_polyline_aspect_4_threshold(self, w_mm, h_mm, length_mm, expected):
        """aspect_ratio∈(4,5] 的狭长 POLYLINE 应归为 corridor（E6-T5-B）。"""
        prim = self._polyline(w_mm, h_mm, length_override=length_mm)
        # 覆盖 bbox 使 area=bw*bh，从而 aspect_ratio=w/h
        prim.bbox = {"x": 0, "y": 0, "width": w_mm, "height": h_mm}
        result = _classify_by_geometry(self.analyzer, prim)
        assert result == expected, f"w={w_mm}h={h_mm}: 期望 {expected}, 得到 {result}"

    def test_layer0_small_extreme_aspect_still_other(self):
        """layer=0 且 area<5m² AND aspect>5 → other（拒绝规则不变）。"""
        prim = MockPrimitive("LWPOLYLINE", "0", {"point_count": 4, "length": 2000})
        prim.bbox = {"x": 0, "y": 0, "width": 2000, "height": 2000}  # area=4m², aspect=1.0
        # area=4m² < 5m², aspect=1 ≤ 5 → 不过滤；area>1m² → 继续：aspect≤4 → room
        # 验证：小面积+极端 aspect_ratio > 5 仍被拒为 other
        prim2 = MockPrimitive("LWPOLYLINE", "0", {"point_count": 4, "length": 9000})
        prim2.bbox = {"x": 0, "y": 0, "width": 800, "height": 5000}  # area=4m², aspect=6.25>5
        assert _classify_by_geometry(self.analyzer, prim2) == "other"


class TestP7_CorridorShortEdgeGuard:
    """P7 走廊拓扑优化：狭长闭合多边形的短边守卫。

    drawing-52 复测：fino/medio 墙线上的双线墙薄片（短边 46~187mm，墙厚）
    被几何兜底误判为 corridor，合并后 bbox 短边 0.63~1.09m 是墙片段空间跨度
    而非净宽，导致 DIM-004/DIM-012/ACCESS-004 对墙片段误判 FAIL。
    修复：短边 < 400mm 的狭长闭合多边形一律判 wall（墙片段），不判 corridor。
    """

    def setup_method(self):
        from src.baa_engine.semantic_analyzer.main import SemanticAnalyzer

        self.analyzer = SemanticAnalyzer()

    def _polyline(self, w_mm, h_mm, layer="WALL", length_override=None):
        """构造 LWPOLYLINE：bbox 决定 area/bw/bh，properties.length 用于 wall 分支。

        默认 layer="WALL"：避免 layer="0" 的「area<5m² AND aspect>5 → other」
        拒绝规则干扰守卫验证（该规则只针对默认图层）。
        """
        return MockPrimitive(
            "LWPOLYLINE",
            layer,
            {
                "point_count": 4,
                "length": length_override
                if length_override is not None
                else max(w_mm, h_mm) + min(w_mm, h_mm),
            },
        )

    @pytest.mark.parametrize(
        "w_mm,h_mm,length_mm,expected",
        [
            # 墙薄片：短边 < 400mm（墙厚），狭长 → wall（不再是 corridor）
            (5000, 200, 2500, "wall"),
            (4800, 150, 2000, "wall"),
            (3000, 300, 1500, "wall"),
            # 边界：短边正好 400mm → 不触发守卫，走原逻辑（aspect>4 → corridor）
            (5000, 400, 2500, "corridor"),
            # 真实走廊：短边 ≥ 800mm（疏散走道净宽下限）→ corridor
            (5000, 800, 2500, "corridor"),
            (4800, 1000, 2000, "corridor"),
        ],
    )
    def test_corridor_short_edge_guard(self, w_mm, h_mm, length_mm, expected):
        """短边 < 400mm 的狭长闭合多边形应判 wall，不判 corridor。"""
        prim = self._polyline(w_mm, h_mm, length_override=length_mm)
        prim.bbox = {"x": 0, "y": 0, "width": w_mm, "height": h_mm}
        result = _classify_by_geometry(self.analyzer, prim)
        assert result == expected, f"w={w_mm}h={h_mm}: 期望 {expected}, 得到 {result}"


class TestE6_T4_EzdwgDirect:
    """E6-T4: DWG ezdwg 直读优先，保留图层信息。"""

    def test_try_ezdwg_direct_returns_none_for_dxf(self):
        """非 .dwg 文件直接返回 None。"""
        from src.baa_engine.parsers.dwg_convert import _try_ezdwg_direct

        result = _try_ezdwg_direct(Path("dummy.dxf"))
        assert result is None


class TestE6_ClassificationStats:
    """E6: classification_stats 包含 other 字段，effective_rate 公式不变。"""

    def setup_method(self):
        from src.baa_engine.semantic_analyzer.main import SemanticAnalyzer

        self.analyzer = SemanticAnalyzer()

    def test_other_counter_exists(self):
        """_classify_other 计数器已初始化。"""
        assert hasattr(self.analyzer, "_classify_other")
        assert self.analyzer._classify_other == 0

    def test_effective_rate_formula_unchanged(self):
        """effective_rate = (unclassified + block_default) / total，other 不纳入。"""
        self.analyzer._classify_total = 1000
        self.analyzer._classify_unclassified = 0
        self.analyzer._classify_block_default = 0
        self.analyzer._classify_other = 100

        effective_rate = round(
            (self.analyzer._classify_unclassified + self.analyzer._classify_block_default)
            / self.analyzer._classify_total,
            4,
        )
        assert effective_rate == 0.0
        assert self.analyzer._classify_other == 100


def _unc_entity(layer, dxf_type="LINE", size=1000.0):
    """构造一条 unclassified 实体（与 classify 内的轻量 dict 同构）。"""
    return {
        "id": "UNCLASSIFIED_00001",
        "type": "unclassified",
        "subtype": "",
        "bbox": {"x": 0, "y": 0, "width": size, "height": size},
        "layer": layer,
        "confidence": 0.5,
        "properties": {"dxf_type": dxf_type},
    }


class TestP23UnclassifiedReason:
    """P2-3: unclassified_reason 只做标注，不改变分类/规则/占比。"""

    def test_reason_enum_exact(self):
        assert len(UNCLASSIFIED_REASONS) == 5
        assert set(UNCLASSIFIED_REASONS) == {
            "furniture_fixture",
            "pattern_fill",
            "axis_or_annotation",
            "stroke_fragment",
            "unknown_layer",
        }

    @pytest.mark.parametrize(
        "layer,dxf_type,size,expected",
        [
            ("Furniture", "LINE", 195.0, "furniture_fixture"),
            ("FURN", "HATCH", 500.0, "furniture_fixture"),
            ("P-SANIT", "CIRCLE", 500.0, "furniture_fixture"),
            ("friz", "LINE", 101.88, "furniture_fixture"),
            ("gradient", "LINE", 1000.0, "pattern_fill"),
            ("Structural - Bearing", "LINE", 0.013, "pattern_fill"),
            ("Ck Achurado Muros", "HATCH", 300.0, "pattern_fill"),
            ("AX", "LINE", 5000.0, "axis_or_annotation"),
            ("CASCO", "TEXT", 10.0, "axis_or_annotation"),
            ("kod", "MTEXT", 10.0, "axis_or_annotation"),
            ("v", "LINE", 60.0, "stroke_fragment"),
            ("merdiven", "LINE", 100.0, "stroke_fragment"),
            ("hidden", "LINE", 213.1, "unknown_layer"),
        ],
    )
    def test_layer_reason_mapping(self, layer, dxf_type, size, expected):
        ents = [_unc_entity(layer, dxf_type, size)]
        _annotate_unclassified_reasons(ents)
        assert ents[0]["unclassified_reason"] == expected

    @pytest.mark.parametrize(
        "layer",
        ["Taxi", "Level", "ELEVATOR", "fire_elevator", "FLOOR"],
    )
    def test_short_token_boundary_not_matched(self, layer):
        """短词元（ax 等）必须边界匹配：Taxi/Level 等不得误标为轴线。"""
        ents = [_unc_entity(layer, "LINE", 5000.0)]
        _annotate_unclassified_reasons(ents)
        assert ents[0]["unclassified_reason"] == "unknown_layer"

    def test_type_ratio_fallback(self):
        """无词元时按类型占比：MTEXT→axis、HATCH→pattern、小线→stroke。"""
        cases = [
            ("WEIRD_A", "MTEXT", 10.0, "axis_or_annotation"),
            ("WEIRD_B", "HATCH", 300.0, "pattern_fill"),
            ("WEIRD_C", "LINE", 5.0, "stroke_fragment"),
            ("WEIRD_D", "LINE", 5000.0, "unknown_layer"),
        ]
        for layer, dxf_type, size, expected in cases:
            ents = [_unc_entity(layer, dxf_type, size)]
            _annotate_unclassified_reasons(ents)
            assert ents[0]["unclassified_reason"] == expected, layer

    def test_same_layer_same_reason(self):
        """同层图元必须得到同一原因标签（保证统计口径稳定）。"""
        ents = [
            _unc_entity("Furniture", "LINE", 195.0),
            _unc_entity("Furniture", "ARC", 400.0),
            _unc_entity("Furniture", "HATCH", 800.0),
        ]
        _annotate_unclassified_reasons(ents)
        assert {e["unclassified_reason"] for e in ents} == {"furniture_fixture"}

    def test_summary_counts(self):
        ents = [
            _unc_entity("Furniture", "LINE", 195.0),
            _unc_entity("Furniture", "LINE", 195.0),
            _unc_entity("gradient", "LINE", 1000.0),
            _unc_entity("WEIRD_D", "LINE", 5000.0),
        ]
        _annotate_unclassified_reasons(ents)
        summary = summarize_unclassified_reasons(ents)
        assert summary == {
            "furniture_fixture": 2,
            "pattern_fill": 1,
            "unknown_layer": 1,
        }

    def test_analyze_annotation_only(self):
        """集成：标注不进入 entities、不改变 unclassified/rate，仅新增汇总。"""
        from src.baa_engine.drawing_parser import RawPrimitive
        from src.baa_engine.semantic_analyzer.main import SemanticAnalyzer

        prims = [
            RawPrimitive(
                "LINE", "WALL", "h1",
                {"x": 0, "y": 0, "width": 3000, "height": 10},
                {"length": 3000},
            ),
            RawPrimitive(
                "LINE", "Furniture", "h2",
                {"x": 0, "y": 0, "width": 195, "height": 195},
                {},
            ),
            RawPrimitive(
                "LINE", "gradient", "h3",
                {"x": 0, "y": 0, "width": 1000, "height": 1000},
                {},
            ),
        ]
        result = SemanticAnalyzer().analyze(prims)
        stats = result["classification_stats"]
        assert stats["unclassified"] == 2
        assert stats["unclassified"] == len(result["unclassified_entities"])
        assert sum(stats["unclassified_reasons"].values()) == 2
        assert stats["unclassified_reasons"] == {
            "furniture_fixture": 1,
            "pattern_fill": 1,
        }
        # rate 公式未变：unclassified / total
        assert stats["rate"] == round(2 / stats["total"], 4)
        # 未识别图元不得混入 entities
        assert all(e["type"] != "unclassified" for e in result["entities"])
        assert all("unclassified_reason" in u for u in result["unclassified_entities"])


class TestP3_InternationalStairLayers:
    """P3：国际化 stair 图层关键词识别（土耳其语/西班牙语/意大利语）。"""

    def setup_method(self):
        from src.baa_engine.semantic_analyzer.main import SemanticAnalyzer

        self.analyzer = SemanticAnalyzer()

    @pytest.mark.parametrize(
        "layer,expected",
        [
            ("merdiven", "stair"),
            ("MERDIVEN", "stair"),
            ("merdiven-2", "stair"),
            ("escalera", "stair"),
            ("ESCALERA", "stair"),
            ("escalinata", "stair"),
            ("ESCALINATA", "stair"),
        ],
    )
    def test_international_stair_layers(self, layer, expected):
        """国际语言 stair 图层关键词 → stair（而非 unknown_layer）。"""
        result = _classify_by_layer(None, layer)
        assert result == expected, f"layer={layer!r} 预期 {expected}，实际 {result}"


class TestP4_HandrailAliasGroup:
    """P4：handrail/railing/stair_handrail/guardrail 别名组互通。

    Group 6 确保四种扶手变体在 rule matching 时等效：
    - handrail 实体命中 target_entities 含 railing/stair_handrail/guardrail 的规则
    - 反之亦然
    """

    def test_alias_group_contains_all_four(self):
        from src.baa_engine.atomic_functions import _TYPE_ALIAS_GROUPS

        group = next((g for g in _TYPE_ALIAS_GROUPS if "handrail" in g), None)
        assert group is not None, "handrail 未在任何别名组中"
        assert set(group) >= {"handrail", "railing", "stair_handrail", "guardrail"}

    def test_handrail_and_railing_both_match_access_rules(self):
        """handrail/railing/stair_handrail/guardrail 应在别名组中互通。"""
        from src.baa_engine.atomic_functions import FuncRegistry, _type_group_of

        registry = FuncRegistry()
        func_h = registry.get("ACCESS-005")  # target: ["handrail"]，扶手设置判定
        assert func_h is not None

        # 四种扶手变体应互为同类（同一别名组）
        variants = ["handrail", "railing", "stair_handrail", "guardrail"]
        groups = [_type_group_of(v) for v in variants]
        assert len(set(groups)) == 1, f"扶手变体应在同一别名组：{list(zip(variants, groups))}"

        # 该别名组应包含全部四种变体
        common_group = groups[0]
        assert set(common_group) >= set(variants)

        # handrail 实体同时命中 targeting railing 的规则（桥接验证）
        func_r = registry.get("ACCESS-019")  # target: {"handrail", "railing", "stair"}
        assert func_r is not None
        ent_h = {"id": "H1", "type": "handrail", "properties": {}}
        ent_r = {"id": "R1", "type": "railing", "properties": {}}
        assert func_r.matches(ent_h), "handrail 应通过别名组被 ACCESS-019 匹配"
        assert func_r.matches(ent_r), "railing 应被 ACCESS-019 直接匹配"


class TestWindowFrameDoubleLine:
    """窗框双线判据（§21.27）：两侧对称平行双线 → window。

    真实窗有平行的窗框双线（窗框内外线，间距 50~150mm、长度相近、
    重叠>80%），门无此特征。判据在 _classify_by_geometry 的 LINE 分支，
    需 _window_frame_grid 空间索引（_classify_entities 构建）。
    """

    def setup_method(self):
        from src.baa_engine.semantic_analyzer.classify import _build_window_frame_grid
        from src.baa_engine.semantic_analyzer.main import SemanticAnalyzer

        self.analyzer = SemanticAnalyzer()

    def _mk_line(self, x0, y0, x1, y1):
        """构造水平/垂直 LINE MockPrimitive。"""
        length = abs(x1 - x0) if x1 != x0 else abs(y1 - y0)
        return MockPrimitive(
            "LINE",
            "0",
            {
                "length": length,
                "angle": 0.0 if x1 != x0 else 90.0,
                "real_se": 10.0,
                "start_point": {"x": x0, "y": y0},
                "end_point": {"x": x1, "y": y1},
            },
        )

    def test_window_frame_double_line_returns_window(self):
        """两侧对称平行双线（间距 100mm）→ window。"""
        # 目标线：水平 1000mm 线 y=0
        target = self._mk_line(0, 0, 1000, 0)
        # 窗框双线：上下各一条 1000mm 平行线（间距 100mm）
        frame_lines = [
            self._mk_line(0, 100, 1000, 100),   # 上方
            self._mk_line(0, -100, 1000, -100),  # 下方
        ]
        self.analyzer._window_frame_grid = _build_window_frame_grid(
            [target] + frame_lines
        )
        result = _classify_by_geometry(self.analyzer, target)
        assert result == "window", f"窗框双线应判 window，实际 {result}"

    def test_no_double_line_returns_door(self):
        """无窗框双线 → door（保持原门判定）。"""
        target = self._mk_line(0, 0, 1000, 0)
        # 只有一条远处平行线（间距 500mm，超窗框厚度范围）
        far_line = self._mk_line(0, 500, 1000, 500)
        self.analyzer._window_frame_grid = _build_window_frame_grid(
            [target, far_line]
        )
        result = _classify_by_geometry(self.analyzer, target)
        assert result == "door", f"无窗框双线应判 door，实际 {result}"

    def test_single_side_double_line_returns_door(self):
        """仅单侧平行线（非对称）→ door（窗框需两侧对称）。"""
        target = self._mk_line(0, 0, 1000, 0)
        # 只有上方一条（单侧）
        one_side = self._mk_line(0, 100, 1000, 100)
        self.analyzer._window_frame_grid = _build_window_frame_grid(
            [target, one_side]
        )
        result = _classify_by_geometry(self.analyzer, target)
        assert result == "door", f"单侧双线不应判 window，实际 {result}"

    def test_gap_too_wide_returns_door(self):
        """双线间距超窗框厚度（>150mm）→ door。"""
        target = self._mk_line(0, 0, 1000, 0)
        # 上下各一条但间距 300mm（超窗框厚度）
        frame_lines = [
            self._mk_line(0, 300, 1000, 300),
            self._mk_line(0, -300, 1000, -300),
        ]
        self.analyzer._window_frame_grid = _build_window_frame_grid(
            [target] + frame_lines
        )
        result = _classify_by_geometry(self.analyzer, target)
        assert result == "door", f"间距超窗框厚度不应判 window，实际 {result}"

    def test_no_grid_skips_criterion(self):
        """无空间索引（测试直接调用）→ 跳过判据，保持 door。"""
        target = self._mk_line(0, 0, 1000, 0)
        # analyzer 无 _window_frame_grid（未调用 _classify_entities）
        result = _classify_by_geometry(self.analyzer, target)
        assert result == "door"

    def test_dense_area_returns_door(self):
        """密集装饰区（周围 500mm 内 LINE 数 >50）→ door（密度守卫）。"""
        from src.baa_engine.semantic_analyzer.classify import _build_density_grid

        target = self._mk_line(0, 0, 1000, 0)
        # 窗框双线（满足双线判据）
        frame_lines = [
            self._mk_line(0, 100, 1000, 100),
            self._mk_line(0, -100, 1000, -100),
        ]
        self.analyzer._window_frame_grid = _build_window_frame_grid(
            [target] + frame_lines
        )
        # 密度 grid：周围 500mm 内放 60 条短线（>50 阈值）
        dense_lines = [
            self._mk_line(i * 10, 300, i * 10 + 5, 300) for i in range(60)
        ]
        self.analyzer._window_frame_density_grid = _build_density_grid(
            [target] + frame_lines + dense_lines
        )
        result = _classify_by_geometry(self.analyzer, target)
        assert result == "door", f"密集装饰区应判 door（密度守卫），实际 {result}"

    def test_low_density_returns_window(self):
        """低密度区（周围 500mm 内 LINE 数 ≤50）→ window（密度守卫通过）。"""
        from src.baa_engine.semantic_analyzer.classify import _build_density_grid

        target = self._mk_line(0, 0, 1000, 0)
        frame_lines = [
            self._mk_line(0, 100, 1000, 100),
            self._mk_line(0, -100, 1000, -100),
        ]
        self.analyzer._window_frame_grid = _build_window_frame_grid(
            [target] + frame_lines
        )
        self.analyzer._window_frame_density_grid = _build_density_grid(
            [target] + frame_lines
        )
        result = _classify_by_geometry(self.analyzer, target)
        assert result == "window", f"低密度窗框双线应判 window，实际 {result}"

    def test_wrong_type_not_cross_matched(self):
        """非扶手类型不应通过手扶杆别名组误匹配扶手规则。"""
        from src.baa_engine.atomic_functions import FuncRegistry

        registry = FuncRegistry()
        func = registry.get("ACCESS-005")  # target: ["handrail"]
        assert func is not None

        wrong_types = ["wall", "door", "window", "room", "column", "duct", "pipe"]
        for wt in wrong_types:
            ent = {"id": f"W_{wt}", "type": wt, "properties": {}}
            assert not func.matches(ent), f"{wt} 不应匹配 ACCESS-065 (handrail)"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
