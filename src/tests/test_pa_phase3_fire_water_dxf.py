"""P-A Phase 3 (P-A2) · 消防水系统合成图纸解析与实体识别验证。

验收标准（摘自 ema3-unreachable-rules-expansion-plan §3.1.2）：
  - synth_fire_water.dxf 解析后 water_tank ≥ 1、siamese_connection ≥ 1
  - drawing-52 v5 不产生 water_tank/siamese_connection false positive
  - EXIST-008/014 (water_tank)、COUNT-006 (siamese_connection) applicable ≥ 1
  - 全量 pytest ≥ 3333 passed
"""
import os
import sys
from pathlib import Path

import pytest

# ── 项目根路径注入 ──
ROOT = Path(__file__).resolve().parent.parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.baa_engine.drawing_parser import DrawingParser  # noqa: E402
from src.baa_engine.semantic_analyzer import SemanticAnalyzer  # noqa: E402


SYNTH_DIR = ROOT / "data" / "drawings" / "real" / "synth"
DRAWING_52_V5 = ROOT / "data" / "drawings" / "real" / "nasji" / "drawing-52_corridor_fix_v5.dxf"


@pytest.fixture(scope="module")
def parser():
    return DrawingParser()


@pytest.fixture(scope="module")
def analyzer():
    return SemanticAnalyzer()


class TestSynthFireWaterEntityRecognition:
    """端到端：synth_fire_water.dxf 解析 → 消防水系统新实体类型识别验证。"""

    @pytest.fixture(scope="class", autouse=True)
    def parsed(self, parser, analyzer):
        path = SYNTH_DIR / "synth_fire_water.dxf"
        if not path.exists():
            pytest.skip(f"{path} 未入库")
        result = parser.parse(str(path), "synth_fire_water")
        assert result.success, f"synth_fire_water 解析失败: {result.error}"
        semantic = analyzer.analyze(result.primitives, result.dimensions)
        return semantic["entities"]

    def test_water_tank_entity_exists(self, parsed):
        """WATER_TANK 层闭合多边形 → type=water_tank（通过图层规则 SHORT_RULES/WATER_TANK 识别）。"""
        tanks = [e for e in parsed if e.get("type") == "water_tank"]
        assert len(tanks) >= 1, f"缺少 water_tank 实体，当前 types={set(e.get('type') for e in parsed)}"

    def test_water_reservoir_entity_exists(self, parsed):
        """WATER_RESERVOIR 层闭合多边形 → type=water_reservoir（通过图层规则 CORE 映射识别）。"""
        pools = [e for e in parsed if e.get("type") == "water_reservoir"]
        assert len(pools) >= 1, f"缺少 water_reservoir 实体，当前 types={set(e.get('type') for e in parsed)}"

    def test_siamese_connection_entity_exists(self, parsed):
        """SIAMESE_CONNECTION 层 CIRCLE → type=siamese_connection（通过图层规则 CORE 映射识别）。"""
        conn = [e for e in parsed if e.get("type") == "siamese_connection"]
        assert len(conn) >= 1, f"缺少 siamese_connection 实体，当前 types={set(e.get('type') for e in parsed)}"

    def test_no_false_positive_stairs_in_synth(self, parsed):
        """合成图中不应出现 stair 类假阳性。"""
        stairs = [e for e in parsed if e.get("type") in ("stair", "scissor_stair")]
        assert not stairs, f"合成消防水系统图不应含 stair 实体: {[e.get('layer') for e in stairs]}"


class TestDrawing52V5NoRegression:
    """drawing-52 v5 继续不产生 water_tank/siamese_connection 误报。"""

    def test_drawing52_v5_no_water_tank_entities(self, parser, analyzer):
        if not DRAWING_52_V5.exists():
            pytest.skip(f"{DRAWING_52_V5} 未入库")
        result = parser.parse(str(DRAWING_52_V5), "dw52_fw_regression_wt")
        assert result.success
        entities = analyzer.analyze(result.primitives, result.dimensions)["entities"]
        tanks = [e for e in entities if e.get("type") == "water_tank"]
        assert not tanks, f"drawing-52 v5 不应产生 water_tank false positive，发现 {len(tanks)} 个"

    def test_drawing52_v5_no_siamese_entities(self, parser, analyzer):
        if not DRAWING_52_V5.exists():
            pytest.skip(f"{DRAWING_52_V5} 未入库")
        result = parser.parse(str(DRAWING_52_V5), "dw52_fw_regression_sc")
        assert result.success
        entities = analyzer.analyze(result.primitives, result.dimensions)["entities"]
        sc = [e for e in entities if e.get("type") == "siamese_connection"]
        assert not sc, f"drawing-52 v5 不应产生 siamese_connection false positive，发现 {len(sc)} 个"


class TestFireWaterRulesApplicable:
    """消防水系统规则在 synth_fire_water 图上应被激活（applicable ≥ 1）。"""

    def test_exist008_applicable_on_water_tank(self, parser, analyzer):
        """EXIST-008（消防水箱存在性判定）在 water_tank 实体上 applicable。"""
        path = SYNTH_DIR / "synth_fire_water.dxf"
        if not path.exists():
            pytest.skip(f"{path} 未入库")
        result = parser.parse(str(path), "exist008_check")
        assert result.success
        entities = analyzer.analyze(result.primitives, result.dimensions)["entities"]
        tanks = [e for e in entities if e.get("type") == "water_tank"]
        assert len(tanks) >= 1
        from src.baa_engine.atomic_functions import FuncRegistry
        func = FuncRegistry().get("EXIST-008")
        matched = sum(1 for e in tanks if func.matches(e))
        assert matched >= 1, "EXIST-008 应在 water_tank 实体上命中"

    def test_exist014_applicable_on_water_tank(self, parser, analyzer):
        """EXIST-014（消防水箱存在性判定 L3）在 water_tank 实体上 applicable。"""
        path = SYNTH_DIR / "synth_fire_water.dxf"
        if not path.exists():
            pytest.skip(f"{path} 未入库")
        result = parser.parse(str(path), "exist014_check")
        assert result.success
        entities = analyzer.analyze(result.primitives, result.dimensions)["entities"]
        tanks = [e for e in entities if e.get("type") == "water_tank"]
        assert len(tanks) >= 1
        from src.baa_engine.atomic_functions import FuncRegistry
        func = FuncRegistry().get("EXIST-014")
        matched = sum(1 for e in tanks if func.matches(e))
        assert matched >= 1, "EXIST-014 应在 water_tank 实体上命中"

    def test_count006_applicable_on_siamese_connection(self, parser, analyzer):
        """COUNT-006（水泵接合器数量）在 siamese_connection 实体上 applicable。"""
        path = SYNTH_DIR / "synth_fire_water.dxf"
        if not path.exists():
            pytest.skip(f"{path} 未入库")
        result = parser.parse(str(path), "count006_check")
        assert result.success
        entities = analyzer.analyze(result.primitives, result.dimensions)["entities"]
        sc = [e for e in entities if e.get("type") == "siamese_connection"]
        assert len(sc) >= 1
        from src.baa_engine.atomic_functions import FuncRegistry
        func = FuncRegistry().get("COUNT-006")
        matched = sum(1 for e in sc if func.matches(e))
        assert matched >= 1, "COUNT-006 应在 siamese_connection 实体上命中"
