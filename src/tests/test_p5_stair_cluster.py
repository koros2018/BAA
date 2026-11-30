"""P5：平行线群聚类 stair 踏步识别单元测试。"""

import sys
import os
import pytest
import math

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from src.baa_engine.semantic_analyzer.stair_cluster import (
    detect_stair_clusters,
    _line_angle_deg,
    _line_midpoint,
    _snap_angle,
    MIN_LINES,
    detect_floor_view_titles,
    associate_floor_view,
)


def _make_line(x, y, length_mm, angle_deg):
    """构造一个模拟 LINE primitive dict（含 _length_mm / start / end）。"""
    rad = math.radians(angle_deg)
    dx = length_mm * math.cos(rad)
    dy = length_mm * math.sin(rad)
    return {
        "dxf_type": "LINE",
        "handle": f"L_{x}_{y}",
        "start": {"x": x, "y": y},
        "end": {"x": x + dx, "y": y + dy},
        "_length_mm": length_mm,
    }


class TestLineHelpers:
    def test_midpoint_vertical(self):
        p = _make_line(0, 0, 1000, 90)
        mid = _line_midpoint(p)
        assert abs(mid[0]) < 1e-6
        assert abs(mid[1] - 500.0) < 1e-6

    def test_midpoint_horizontal(self):
        p = _make_line(0, 0, 800, 0)
        mid = _line_midpoint(p)
        assert abs(mid[0] - 400.0) < 1e-6
        assert abs(mid[1]) < 1e-6

    def test_angle_90(self):
        p = _make_line(0, 0, 1000, 90)
        assert abs(_line_angle_deg(p) - 90.0) < 0.01

    def test_snap_angle(self):
        # _snap_angle 使用 Python round（银行家舍入）：round(x/30)*30
        assert _snap_angle(8) == 0       # 8/30≈0.27 → 0
        assert _snap_angle(17) == 30     # 17/30≈0.57 → 1 → 30
        assert _snap_angle(22) == 30     # 22/30≈0.73 → 1 → 30
        assert _snap_angle(45) == 60     # 45/30=1.5 → round(1.5)=2（banker's rounding）→ 60
        assert _snap_angle(58) == 60     # 58/30≈1.93 → 2 → 60


class TestDetectStairClusters:
    def test_vertical_parallel_lines_detected(self):
        """竖直踏步线沿梯段（水平）方向等距排列 → 检测为 stair。

        真实楼梯：踏步线垂直于梯段方向。竖直踏步线（angle=90）横跨梯段，
        梯段沿水平（x）方向延伸，故踏步线沿 x 等距排列、y 相同（共线）。
        """
        prims = [_make_line(x=i * 250, y=0, length_mm=1000, angle_deg=90)
                 for i in range(5)]
        clusters = detect_stair_clusters(prims)
        assert len(clusters) >= 1, f"应检测到竖直平行线簇，实际 {clusters}"
        c = clusters[0]
        assert c["type"] == "stair"
        assert c["properties"]["_cluster_lines"] >= 3
        # width = 踏步线长度（梯段净宽），tread_depth = 步深
        depth = c["properties"]["width"]
        assert abs(depth - 1000.0) < 1e-6, f"width={depth} 应为踏步线长度 1000"
        assert 180 <= c["properties"]["_tread_depth"] <= 350, f"tread_depth={c['properties']['_tread_depth']}"

    def test_horizontal_parallel_lines_detected(self):
        """水平踏步线沿梯段（竖直）方向等距排列 → 检测为 stair。"""
        prims = [_make_line(x=0, y=i * 250, length_mm=1000, angle_deg=0)
                 for i in range(5)]
        clusters = detect_stair_clusters(prims)
        assert len(clusters) >= 1
        assert clusters[0]["type"] == "stair"
        depth = clusters[0]["properties"]["width"]
        assert abs(depth - 1000.0) < 1e-6, f"horizontal width={depth}"

    def test_angled_parallel_lines_detected(self):
        """倾斜 45° 踏步线沿梯段（135°）方向等距排列 → 应被识别。"""
        prims = [_make_line(x=-i * 180, y=i * 180, length_mm=1000, angle_deg=45)
                 for i in range(5)]
        clusters = detect_stair_clusters(prims)
        assert len(clusters) >= 1
        assert clusters[0]["type"] == "stair"
        assert clusters[0]["properties"]["width"] > 0

    def test_non_uniform_spacing_partial_detection(self):
        """间距不均匀：前5条等距应被检出，第6、7条不等距不应并入同一簇。"""
        prims = [
            _make_line(x=i * 250 if i < 5 else i * 400, y=0,
                       length_mm=1000, angle_deg=90)
            for i in range(7)
        ]
        clusters = detect_stair_clusters(prims)
        # 前5条均匀间距被检测，后2条因间距过大被排除，应只有 1 个 cluster
        assert len(clusters) == 1, f"应只检出 1 个均匀子簇，得到 {len(clusters)} 个"
        assert clusters[0]["properties"]["_cluster_lines"] == 5

    def test_random_noise_no_detection(self):
        """随机杂乱 LINE 不应被误报为 stair。"""
        import random
        random.seed(42)
        prims = []
        for i in range(30):
            x = random.uniform(0, 5000)
            y = random.uniform(0, 5000)
            angle = random.uniform(0, 180)
            length = random.uniform(50, 1000)
            prims.append(_make_line(x, y, length, angle))
        clusters = detect_stair_clusters(prims)
        assert len(clusters) == 0

    def test_fewer_than_min_lines_not_detected(self):
        """少于 MIN_LINES 条线不应触发检测。"""
        prims = [_make_line(x=i * 250, y=0, length_mm=1000, angle_deg=90)
                 for i in range(MIN_LINES - 1)]
        clusters = detect_stair_clusters(prims)
        assert len(clusters) == 0

    def test_short_tread_lines_not_detected(self):
        """踏步线过短（窗框百叶/格栅装饰线）不应误报为 stair。

        回归：东莞通 layer="0" 的 6×200mm 等长细线群（bbox 高 24.6m）
        是窗框装饰线而非楼梯，长度下限守卫须排除。
        """
        prims = [_make_line(x=i * 250, y=0, length_mm=200, angle_deg=90)
                 for i in range(6)]
        clusters = detect_stair_clusters(prims)
        assert len(clusters) == 0, f"短踏步线误报为 stair: {clusters}"

    def test_out_of_range_length_filtered(self):
        """超出 [MIN_TREAD_MM, MAX_TREAD_MM] 长度的 LINE 不参与检测。"""
        from src.baa_engine.semantic_analyzer.stair_cluster import MIN_TREAD_MM, MAX_TREAD_MM
        short_prims = [_make_line(x=i * 250, y=0, length_mm=50, angle_deg=90)
                       for i in range(10)]  # 太短
        long_prims = [_make_line(x=i * 250, y=0, length_mm=4000, angle_deg=90)
                      for i in range(10)]  # 太长（>MAX_TREAD_MM）
        assert detect_stair_clusters(short_prims) == []
        assert detect_stair_clusters(long_prims) == []

    def test_over_wide_cluster_bbox_guarded(self):
        """梯段 bbox 最大边 > MAX_FLIGHT_BBOX_MM 的 over-cluster 应被拒绝。

        回归：A23 P5_STAIR_007348（12 条踏步中点横跨 22m）是同角度桶/横向带内
        混入的远端平行线，非单跑楼梯。守卫须保证任何返回簇的 bbox 最大边
        不超过 MAX_FLIGHT_BBOX_MM（真实单跑楼梯 ≤ ~5m）。
        """
        from src.baa_engine.semantic_analyzer.stair_cluster import MAX_FLIGHT_BBOX_MM
        # 25 条竖直踏步线沿 x 等距 500mm（步深方向跨 12m），形成超大 over-band。
        prims = [_make_line(x=i * 500, y=0, length_mm=1000, angle_deg=90)
                 for i in range(25)]
        clusters = detect_stair_clusters(prims)
        for c in clusters:
            bb = c["bbox"]
            assert max(bb["width"], bb["height"]) <= MAX_FLIGHT_BBOX_MM, (
                f"返回了超宽簇 bbox={bb}，应被紧凑性守卫拒绝")

    def test_mixed_types_ignored(self):
        """非 LINE 类型图元（如 POLYLINE、CIRCLE）应被跳过。"""
        prims = [
            {"dxf_type": "POLYLINE", "handle": "PL1"},
            {"dxf_type": "CIRCLE", "handle": "C1", "radius": 100},
            {"dxf_type": "TEXT", "handle": "T1", "text": "stair"},
        ]
        clusters = detect_stair_clusters(prims)
        assert clusters == []

    def test_cluster_outside_drawing_rejected(self):
        """坐标合理性守卫：簇 bbox 中心落在图纸有效范围外应被拒绝。

        回归：A23 P5_STAIR_007349（x=37, y=-2595 靠图框）L=1442 未超 10m
        紧凑性阈值，但 bbox 中心在图纸有效范围外（y 为负，远离主体图元），
        属坐标异常而非真实楼梯。
        """
        # 主体图元：图纸有效范围 [0,0]~[10000,10000]
        body = [
            _make_line(x=0, y=0, length_mm=10000, angle_deg=0),
            _make_line(x=0, y=10000, length_mm=10000, angle_deg=0),
            _make_line(x=0, y=0, length_mm=10000, angle_deg=90),
            _make_line(x=10000, y=0, length_mm=10000, angle_deg=90),
        ]
        # 异常簇：竖直踏步线在 y=-5000（远离主体，中心在有效范围外）
        outlier = [_make_line(x=i * 250, y=-5000, length_mm=1000, angle_deg=90)
                   for i in range(5)]
        clusters = detect_stair_clusters(body + outlier)
        # 异常簇应被坐标守卫拒绝（不产出任何簇）
        assert clusters == [], f"应拒绝范围外簇，实际 {clusters}"

    def test_cluster_inside_drawing_kept(self):
        """坐标合理性守卫反例：簇中心在图纸有效范围内应保留。"""
        body = [
            _make_line(x=0, y=0, length_mm=10000, angle_deg=0),
            _make_line(x=0, y=10000, length_mm=10000, angle_deg=0),
            _make_line(x=0, y=0, length_mm=10000, angle_deg=90),
            _make_line(x=10000, y=0, length_mm=10000, angle_deg=90),
        ]
        # 正常簇：竖直踏步线在图纸中心 (5000, 5000) 附近
        stair = [_make_line(x=5000 + i * 250, y=5000, length_mm=1000, angle_deg=90)
                 for i in range(5)]
        clusters = detect_stair_clusters(body + stair)
        assert len(clusters) >= 1, f"应保留范围内簇，实际 {clusters}"


class TestRealDrawingsIntegration:
    """对真实图纸运行 P5 并检查是否有新 stair 实体产出。"""

    def test_drawing_52_v5_no_false_positive(self):
        """drawing-52 v5 是纯走廊图纸，不应产生假 stair。"""
        from pathlib import Path
        from src.baa_engine.drawing_parser import DrawingParser
        from src.baa_engine.semantic_analyzer import SemanticAnalyzer

        p = Path("data/drawings/real/nasji/drawing-52_corridor_fix_v5.dxf")
        if not p.exists():
            pytest.skip(f"图纸不存在：{p}")
        parser = DrawingParser()
        analyzer = SemanticAnalyzer()
        result = parser.parse(str(p), "p5_test_52")
        assert result.success
        semantic = analyzer.analyze(result.primitives or [], result.dimensions)
        stair_entities = [e for e in semantic["entities"] if e.get("type") == "stair"]
        p5_stairs = [e for e in stair_entities
                     if e.get("subtype") == "stair_detected_by_parallel_lines"]
        assert len(p5_stairs) == 0, f"drawing-52 v5 出现 false positive: {p5_stairs}"


class TestFloorViewTitles:
    """P2'：楼层图名检测与 P5 楼梯关联（多视图叠加图纸）。"""

    def _text_prim(self, text, x, y, layer="PUB_TEXT"):
        return {
            "dxf_type": "TEXT",
            "layer": layer,
            "properties": {"text": text},
            "bbox": {"x": x, "y": y, "width": 500, "height": 300},
        }

    def test_detect_floor_view_titles(self):
        prims = [
            self._text_prim("二层平面图", 100000, 200000),
            self._text_prim("楼梯负一层平面图", 200000, 200000),
            self._text_prim("总平面图", 300000, 200000),
            self._text_prim("见平面标注", 100, 100, layer="PUB_DIM"),  # 不以平面图结尾
            self._text_prim("A2云计算中心首层平面图", 50000, 50000),     # 11 字，保留
        ]
        titles = detect_floor_view_titles(prims)
        labels = {t["label"] for t in titles}
        assert "二层平面图" in labels
        assert "楼梯负一层平面图" in labels
        assert "总平面图" in labels
        assert "A2云计算中心首层平面图" in labels
        assert "见平面标注" not in labels

    def test_detect_filters_multiline_and_long(self):
        prims = [
            self._text_prim("三层平面图\n（虚线为新增）", 1000, 1000),  # 多行
            self._text_prim("X" * 20 + "平面图", 1000, 1000),          # 超长
            {"dxf_type": "LINE", "properties": {"text": "二层平面图"},
             "bbox": {"x": 0, "y": 0, "width": 1, "height": 1}},       # 非 TEXT
        ]
        assert detect_floor_view_titles(prims) == []

    def test_associate_picks_nearest_within_threshold(self):
        titles = [
            {"label": "楼梯二层平面图", "x": 274767, "y": 81459, "width": 506, "height": 337},
            {"label": "楼梯一层平面图", "x": 221406, "y": 81186, "width": 506, "height": 337},
        ]
        # P5_STAIR_007344 bbox（A23 实测）：(240233, 82044, 0, 1981)
        bbox = {"x": 240233, "y": 82044, "width": 0, "height": 1981}
        hit = associate_floor_view(bbox, titles)
        assert hit is not None
        label, dist = hit
        assert label in ("楼梯二层平面图", "楼梯一层平面图")
        assert dist > 0

    def test_associate_beyond_threshold_returns_none(self):
        titles = [
            {"label": "楼梯二层平面图", "x": 274767, "y": 81459, "width": 506, "height": 337},
        ]
        # A23 P5_STAIR_007346 bbox：(368647, 82490, 0, 1536)，距图名 >20m → 不关联
        bbox = {"x": 368647, "y": 82490, "width": 0, "height": 1536}
        assert associate_floor_view(bbox, titles) is None

    def test_associate_empty_titles(self):
        assert associate_floor_view({"x": 0, "y": 0, "width": 0, "height": 0}, []) is None
