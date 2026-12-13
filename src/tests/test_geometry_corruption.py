# -*- coding: utf-8 -*-
"""坐标尺度爆炸门禁：解析器几何损坏检测 + 审计基线剔除。

背景：个别 DWG（1号厂房平面图）经转换链坐标随机放大，LINE 长度中位数
31m、长尾至千米级，语义层产出假防火分区，EXIST 作用域聚合误报 13 条。
门禁在解析层单位归一化（统一 mm）之后按 LINE 长度分布识别，命中标记
result.corrupt（保留图元），生产入口 CORRUPT_FILE、审计基线剔除。

阈值（四条件合取）：LINE 数 ≥50、>100m 长线占比 ≥3%、中位数 >4000mm、
整体跨度 >1e8mm。全量 1829 张真实图纸扫描定标呈双峰间隙：损坏族 15 张
不同图纸（116 条记录）命中，合法图纸无一命中（见评估报告）。
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.baa_engine.drawing_parser import (
    DrawingParser,
    RawPrimitive,
    _detect_geometry_corruption,
)


def _line(length, x=0.0):
    return RawPrimitive(
        "LINE",
        "0",
        "h",
        {"x": float(x), "y": 0, "width": length, "height": 0},
        {"length": float(length)},
    )


def _lines(lengths, spacing=0.0):
    return [_line(v, i * spacing) for i, v in enumerate(lengths)]


class TestDetectGeometryCorruption:
    def test_normal_mm_lines_not_corrupt(self):
        lengths = [600.0 + (i % 20) * 170 for i in range(100)]
        assert _detect_geometry_corruption(_lines(lengths)) is None

    def test_exploded_lines_corrupt(self):
        lengths = [31000.0] * 54 + [5000000.0] * 7
        r = _detect_geometry_corruption(_lines(lengths, spacing=10_000_000))
        assert r is not None
        assert r["corrupt"] is True
        assert r["recoverable"] is False
        assert r["geometry"]["line_median_mm"] == 31000.0
        assert r["geometry"]["line_count"] == 61
        assert r["geometry"]["span_mm"] > 100_000_000

    def test_span_path_moderate_median_corrupt(self):
        # 扫描损坏族形态：中位数仅 8.4m、长线占比 3.3%，但整体跨度 >1e8mm
        lengths = [8400.0] * 58 + [500000.0] * 2
        r = _detect_geometry_corruption(_lines(lengths, spacing=2_000_000))
        assert r is not None and r["corrupt"] is True

    def test_uniform_huge_lines_not_corrupt(self):
        # 中位数大但无长尾（长线占比 0）不拦截（合法侧实测形态）
        assert _detect_geometry_corruption(_lines([25000.0] * 60, spacing=10_000_000)) is None

    def test_few_lines_not_corrupt(self):
        # 样本太少时分布统计不稳定，不拦截
        assert _detect_geometry_corruption(_lines([31000.0] * 6 + [5000000.0] * 4, spacing=10_000_000)) is None

    def test_big_median_compact_not_corrupt(self):
        # 中位数与长线占比均超阈值但整体跨度紧凑（span 守卫）
        lengths = [29900.0] * 40 + [200000.0] * 21
        assert _detect_geometry_corruption(_lines(lengths)) is None

    def test_far_apart_views_not_corrupt(self):
        # 远距离多视图：跨度 >1e8mm 但 LINE 长度正常（中位数守卫）
        lengths = [600.0 + (i % 10) * 100 for i in range(60)]
        assert _detect_geometry_corruption(_lines(lengths, spacing=20_000_000)) is None

    def test_no_lines_not_corrupt(self):
        assert _detect_geometry_corruption([]) is None


def _write_lines_dxf(path, lengths, spacing):
    import ezdxf

    doc = ezdxf.new()
    msp = doc.modelspace()
    for i, length in enumerate(lengths):
        x = i * spacing
        msp.add_line((x, 0), (x + length, 0))
        msp.add_line((x, 1000), (x + length, 1000))
    doc.saveas(str(path))


class TestParseIntegration:
    def test_exploded_mm_dxf_flagged_corrupt(self, tmp_path):
        path = tmp_path / "exploded_mm.dxf"
        _write_lines_dxf(path, [31000.0] * 54 + [5000000.0] * 7, 2_000_000)
        result = DrawingParser().parse(str(path), "geom-corrupt-mm")
        assert result.success  # 图元保留，仅标记损坏
        assert result.primitives
        assert result.corrupt.get("corrupt") is True
        assert "geometry" in result.corrupt

    def test_exploded_meter_dxf_flagged_corrupt(self, tmp_path):
        path = tmp_path / "exploded_m.dxf"
        _write_lines_dxf(path, [31.0] * 54 + [5000.0] * 7, 2000)
        result = DrawingParser().parse(str(path), "geom-corrupt-m")
        assert result.success
        assert result.unit_normalization["source_unit"] == "m"
        assert result.corrupt.get("corrupt") is True

    def test_normal_dxf_not_corrupt(self, tmp_path):
        path = tmp_path / "normal_mm.dxf"
        _write_lines_dxf(path, [600.0 + (i % 20) * 170 for i in range(100)], 5000)
        result = DrawingParser().parse(str(path), "geom-corrupt-normal")
        assert result.success
        assert not result.corrupt.get("corrupt")


class TestAuditGate:
    def test_exploded_dxf_excluded_from_baseline(self, tmp_path):
        from scripts.fp_rate_audit import run_review

        path = tmp_path / "exploded_mm.dxf"
        _write_lines_dxf(path, [31000.0] * 54 + [5000000.0] * 7, 2_000_000)
        report = run_review(path)
        assert report["success"] is True
        assert report["valid"] is False
        assert report["content_validity"] == "corrupt_geometry"
        assert report["findings"] == []
        assert report["corrupt"]["corrupt"] is True

    def test_normal_dxf_passes_gate(self, tmp_path):
        from scripts.fp_rate_audit import run_review

        path = tmp_path / "normal_mm.dxf"
        _write_lines_dxf(path, [600.0 + (i % 20) * 170 for i in range(100)], 5000)
        report = run_review(path)
        assert report["success"] is True
        assert report["valid"] is True
