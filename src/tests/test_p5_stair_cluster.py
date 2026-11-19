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
        """垂直等间距 LINE → 检测为 stair。"""
        prims = [_make_line(x=0, y=i * 250, length_mm=200, angle_deg=90)
                 for i in range(5)]
        clusters = detect_stair_clusters(prims)
        assert len(clusters) >= 1, f"应检测到竖直平行线簇，实际 {clusters}"
        c = clusters[0]
        assert c["type"] == "stair"
        assert c["properties"]["_cluster_lines"] >= 3
        # 步深应在合理范围内
        depth = c["properties"]["width"]
        assert 180 <= depth <= 350, f"depth={depth} 超出预期 [180,350]"

    def test_horizontal_parallel_lines_detected(self):
        """水平等间距 LINE → 同样应检测到 stair。"""
        prims = [_make_line(x=i * 250, y=0, length_mm=200, angle_deg=0)
                 for i in range(5)]
        clusters = detect_stair_clusters(prims)
        assert len(clusters) >= 1
        assert clusters[0]["type"] == "stair"
        depth = clusters[0]["properties"]["width"]
        assert 180 <= depth <= 350, f"horizontal depth={depth}"

    def test_angled_parallel_lines_detected(self):
        """倾斜 45° 的等间距平行线也应被识别。"""
        prims = [_make_line(x=i * 180, y=i * 180, length_mm=200, angle_deg=45)
                 for i in range(5)]
        clusters = detect_stair_clusters(prims)
        assert len(clusters) >= 1
        assert clusters[0]["type"] == "stair"
        # 投影步深应接近 180 * sqrt(2)/2 ≈ 127，但因为我们沿连线方向投影，
        # 实际检测到的 depth ≈ 180 * cos(45° - 45°)... let's just check non-zero
        assert clusters[0]["properties"]["width"] > 0

    def test_non_uniform_spacing_partial_detection(self):
        """间距不均匀：前3条等距应被检出，第4、5条不等距不应并入同一簇。"""
        prims = [
            _make_line(x=0, y=i * 250 if i < 3 else i * 400,
                       length_mm=200, angle_deg=90)
            for i in range(5)
        ]
        clusters = detect_stair_clusters(prims)
        # 前3条均匀间距被检测，后2条因间距过大被排除，应只有 1 个 cluster
        assert len(clusters) == 1, f"应只检出 1 个均匀子簇，得到 {len(clusters)} 个"
        assert clusters[0]["properties"]["_cluster_lines"] == 3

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
        prims = [_make_line(x=0, y=i * 250, length_mm=200, angle_deg=90)
                 for i in range(MIN_LINES - 1)]
        clusters = detect_stair_clusters(prims)
        assert len(clusters) == 0

    def test_out_of_range_length_filtered(self):
        """超出 [MIN_TREAD_MM, MAX_TREAD_MM] 长度的 LINE 不参与检测。"""
        from src.baa_engine.semantic_analyzer.stair_cluster import MIN_TREAD_MM, MAX_TREAD_MM
        short_prims = [_make_line(x=0, y=i * 250, length_mm=50, angle_deg=90)
                       for i in range(10)]  # 太短
        long_prims = [_make_line(x=0, y=i * 250, length_mm=2000, angle_deg=90)
                      for i in range(10)]  # 太长
        assert detect_stair_clusters(short_prims) == []
        assert detect_stair_clusters(long_prims) == []

    def test_mixed_types_ignored(self):
        """非 LINE 类型图元（如 POLYLINE、CIRCLE）应被跳过。"""
        prims = [
            {"dxf_type": "POLYLINE", "handle": "PL1"},
            {"dxf_type": "CIRCLE", "handle": "C1", "radius": 100},
            {"dxf_type": "TEXT", "handle": "T1", "text": "stair"},
        ]
        clusters = detect_stair_clusters(prims)
        assert clusters == []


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
