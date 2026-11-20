"""P-B Phase 3 · 探测器类图层关键词扩展验证。

覆盖 P-B §3.2.1 方案 A：图层关键词补全
  - SD → smoke_detector（短词，SHORT_LAYER_RULES 全词匹配）
  - SMOKE_DET → smoke_detector（长词，LAYER_RULES 子串匹配）
  - HEAT_DET → heat_detector
  - DET_ → detector（通用探测器前缀）
  - VESDA → smoke_detector（已在 _layer_rules_fire.py，回归用）
  - "温感" TEXT → heat_detector（TEXT classifier 新增分支）

验收标准：
  - synth_detector.dxf 解析后 smoke_detector ≥ 2、heat_detector ≥ 1、detector ≥ 1
  - drawing-52 v5 不产生 smoke_detector/heat_detector false positive
  - 全量 pytest ≥ 3349 passed
"""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.baa_engine.drawing_parser import DrawingParser
from src.baa_engine.semantic_analyzer import SemanticAnalyzer


SYNTH_DIR = ROOT / "data" / "drawings" / "real" / "synth"
DRAWING_52_V5 = ROOT / "data" / "drawings" / "real" / "nasji" / "drawing-52_corridor_fix_v5.dxf"


@pytest.fixture(scope="module")
def parser():
    return DrawingParser()


@pytest.fixture(scope="module")
def analyzer():
    return SemanticAnalyzer()


class TestDetectorLayerKeywords:
    """P-B §3.2.1：探测器图层关键词识别（通过 _classify_by_layer）。"""

    def test_sd_short_keyword(self, analyzer):
        """SD 两字符 ASCII → SHORT_LAYER_RULES 全词匹配 → smoke_detector"""
        assert analyzer._classify_by_layer("SD") == "smoke_detector"

    def test_smoke_det_long_keyword(self, analyzer):
        """SMOKE_DET 长词 → LAYER_RULES 子串匹配 → smoke_detector"""
        assert analyzer._classify_by_layer("SMOKE_DET") == "smoke_detector"

    def test_heat_det_long_keyword(self, analyzer):
        """HEAT_DET → heat_detector"""
        assert analyzer._classify_by_layer("HEAT_DET") == "heat_detector"

    def test_det_prefix_generic(self, analyzer):
        """DET_ 前缀 → detector（通用探测器）"""
        assert analyzer._classify_by_layer("DET_1") == "detector"
        assert analyzer._classify_by_layer("DET_SMOKE") == "detector"

    def test_vesda_regression(self, analyzer):
        """VESDA → smoke_detector（_layer_rules_fire.py，回归保护）"""
        assert analyzer._classify_by_layer("VESDA") == "smoke_detector"

    def test_chinese_heat_text_classified(self, analyzer):
        """'温感' 文本应被 TEXT classifier 归为 heat_detector（非 smoke_detector）"""
        # 走 _classify_text 路径（传入 dxf_type=None 触发文本分类逻辑）
        assert analyzer._classify_by_layer("温感") == "heat_detector"


class TestSynthDetectorEntityRecognition:
    """端到端：synth_detector.dxf 解析 → 探测器实体类型识别验证。"""

    @pytest.fixture(scope="class", autouse=True)
    def parsed(self, parser, analyzer):
        path = SYNTH_DIR / "synth_detector.dxf"
        if not path.exists():
            pytest.skip(f"{path} 未入库")
        result = parser.parse(str(path), "synth_detector")
        assert result.success, f"synth_detector 解析失败: {result.error}"
        semantic = analyzer.analyze(result.primitives, result.dimensions)
        return semantic["entities"]

    def test_smoke_detector_exists(self, parsed):
        """SMOKE_DET 层 CIRCLE + 烟感 TEXT → type=smoke_detector（≥2 个）"""
        sds = [e for e in parsed if e.get("type") == "smoke_detector"]
        assert len(sds) >= 2, f"缺少 smoke_detector，当前={Counter(e.get('type') for e in parsed)}"

    def test_heat_detector_exists(self, parsed):
        """HEAT_DET 层 CIRCLE + 温感 TEXT → type=heat_detector（≥1）"""
        hds = [e for e in parsed if e.get("type") == "heat_detector"]
        assert len(hds) >= 1, f"缺少 heat_detector"

    def test_generic_detector_exists(self, parsed):
        """DET_1 层 CIRCLE → type=detector（通用探测器，≥1）"""
        det = [e for e in parsed if e.get("type") == "detector"]
        assert len(det) >= 1, f"缺少 detector 实体"

    def test_no_false_positive_on_drawing52(self, parser, analyzer):
        """drawing-52 v5 不应误报 smoke_detector 或 heat_detector"""
        if not DRAWING_52_V5.exists():
            pytest.skip(f"{DRAWING_52_V5} 未入库")
        result = parser.parse(str(DRAWING_52_V5), "dw52_det_check")
        assert result.success
        entities = analyzer.analyze(result.primitives, result.dimensions)["entities"]
        sds = [e for e in entities if e.get("type") in ("smoke_detector", "heat_detector")]
        assert not sds, f"drawing-52 v5 不应含探测器误报，发现: {[(e['type'], e.get('layer')) for e in sds]}"


class TestDetectorRulesApplicable:
    """EXIST-100/101 在合成探测器图上应被激活（applicable ≥ 1）。"""

    def test_exist100_applicable(self, parser, analyzer):
        """EXIST-100（感烟探测器设置判定）在 smoke_detector 上 applicable。"""
        path = SYNTH_DIR / "synth_detector.dxf"
        if not path.exists():
            pytest.skip(f"{path} 未入库")
        result = parser.parse(str(path), "exist100_check")
        assert result.success
        entities = analyzer.analyze(result.primitives, result.dimensions)["entities"]
        sds = [e for e in entities if e.get("type") == "smoke_detector"]
        assert len(sds) >= 1
        from src.baa_engine.atomic_functions import FuncRegistry
        func = FuncRegistry().get("EXIST-100")
        matched = sum(1 for e in sds if func.matches(e))
        assert matched >= 1, "EXIST-100 应在 smoke_detector 实体上命中"

    def test_exist101_applicable(self, parser, analyzer):
        """EXIST-101（感温探测器设置判定）在 heat_detector 上 applicable。"""
        path = SYNTH_DIR / "synth_detector.dxf"
        if not path.exists():
            pytest.skip(f"{path} 未入库")
        result = parser.parse(str(path), "exist101_check")
        assert result.success
        entities = analyzer.analyze(result.primitives, result.dimensions)["entities"]
        hds = [e for e in entities if e.get("type") == "heat_detector"]
        assert len(hds) >= 1
        from src.baa_engine.atomic_functions import FuncRegistry
        func = FuncRegistry().get("EXIST-101")
        matched = sum(1 for e in hds if func.matches(e))
        assert matched >= 1, "EXIST-101 应在 heat_detector 实体上命中"
