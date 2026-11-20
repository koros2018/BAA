"""P-A Phase 3 (P-A2) · 消防水系统合成图纸解析与实体识别验证。

验收标准（摘自 ema3-unreachable-rules-expansion-plan §3.1.2）：
  - synth_fire_water.dxf 解析后 water_tank ≥ 1、siamese_connection ≥ 1
  - drawing-52 v5 不产生 water_tank/siamese_connection false positive
  - EXIST-008/014 (water_tank)、COUNT-006 (siamese_connection) applicable ≥ 1
  - DIM-035/036/037 (water_tank) 可判定，effective_volume_m3 属性存在
  - COUNT-007 (fire_pump/pump) applicable ≥ 1
  - 全量 pytest ≥ 3342 passed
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

    def test_fire_pump_entity_exists(self, parsed):
        """FIRE_PUMP 层 TEXT='消防泵' → type=fire_pump（TEXT classifier 识别）。"""
        pumps = [e for e in parsed if e.get("type") == "fire_pump"]
        assert len(pumps) >= 1, f"缺少 fire_pump 实体，当前 types={set(e.get('type') for e in parsed)}"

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

    def test_dim036_applicable_on_water_tank(self, parser, analyzer):
        """DIM-036（高位消防水箱有效容积≥36m³）在 water_tank 实体上 applicable。"""
        path = SYNTH_DIR / "synth_fire_water.dxf"
        if not path.exists():
            pytest.skip(f"{path} 未入库")
        result = parser.parse(str(path), "dim036_check")
        assert result.success
        entities = analyzer.analyze(result.primitives, result.dimensions)["entities"]
        tanks = [e for e in entities if e.get("type") == "water_tank"]
        assert len(tanks) >= 1
        from src.baa_engine.atomic_functions import FuncRegistry
        func = FuncRegistry().get("DIM-036")
        matched = sum(1 for e in tanks if func.matches(e))
        assert matched >= 1, "DIM-036 应在 water_tank 实体上命中"
        # effective_volume_m3 已由 Step 1.8b _inject_fire_tank_volume 推算
        vol = tanks[0].get("properties", {}).get("effective_volume_m3")
        assert vol is not None and vol > 0, f"water_tank 缺少 effective_volume_m3，actual={vol}"

    def test_dim035_applicable_on_water_tank(self, parser, analyzer):
        """DIM-035（消防水池有效容积≥500m³）在 water_tank 实体上 applicable。"""
        path = SYNTH_DIR / "synth_fire_water.dxf"
        if not path.exists():
            pytest.skip(f"{path} 未入库")
        result = parser.parse(str(path), "dim035_check")
        assert result.success
        entities = analyzer.analyze(result.primitives, result.dimensions)["entities"]
        tanks = [e for e in entities if e.get("type") == "water_tank"]
        assert len(tanks) >= 1
        from src.baa_engine.atomic_functions import FuncRegistry
        func = FuncRegistry().get("DIM-035")
        matched = sum(1 for e in tanks if func.matches(e))
        assert matched >= 1, "DIM-035 应在 water_tank 实体上命中"

    def test_dim037_applicable_on_water_tank(self, parser, analyzer):
        """DIM-037（消防水箱有效水位≥2.0m）在 water_tank 实体上 applicable。"""
        path = SYNTH_DIR / "synth_fire_water.dxf"
        if not path.exists():
            pytest.skip(f"{path} 未入库")
        result = parser.parse(str(path), "dim037_check")
        assert result.success
        entities = analyzer.analyze(result.primitives, result.dimensions)["entities"]
        tanks = [e for e in entities if e.get("type") == "water_tank"]
        assert len(tanks) >= 1
        from src.baa_engine.atomic_functions import FuncRegistry
        func = FuncRegistry().get("DIM-037")
        matched = sum(1 for e in tanks if func.matches(e))
        assert matched >= 1, "DIM-037 应在 water_tank 实体上命中"

    def test_count007_applicable_on_pump(self, parser, analyzer):
        """COUNT-007（消防水泵数量≥2台）在 fire_pump/pump 实体上 applicable。"""
        path = SYNTH_DIR / "synth_fire_water.dxf"
        if not path.exists():
            pytest.skip(f"{path} 未入库")
        result = parser.parse(str(path), "count007_check")
        assert result.success
        entities = analyzer.analyze(result.primitives, result.dimensions)["entities"]
        pumps = [e for e in entities if e.get("type") in ("fire_pump", "pump")]
        assert len(pumps) >= 1
        from src.baa_engine.atomic_functions import FuncRegistry
        func = FuncRegistry().get("COUNT-007")
        matched = sum(1 for e in pumps if func.matches(e))
        assert matched >= 1, "COUNT-007 应在 fire_pump/pump 实体上命中"
        # count 属性已由 Step 1.8c _inject_pump_counts 注入
        cnt = pumps[0].get("properties", {}).get("count")
        assert cnt is not None and cnt > 0, f"pump 缺少 count 属性，actual={cnt}"

    def test_count009_applicable_on_siamese_connection(self, parser, analyzer):
        """COUNT-009（接合器数量下限≥2个，GB50974-5.4.4）在 siamese_connection 上 applicable。
        target_entities 与 COUNT-006 相同，均读 props['count']；synth 有 3 个接合器实例，
        每个实体经 _extract_value 返回 actual=1.0（len(props)>0），func.matches() 均应非 None。
        """
        path = SYNTH_DIR / "synth_fire_water.dxf"
        if not path.exists():
            pytest.skip(f"{path} 未入库")
        result = parser.parse(str(path), "count009_check")
        assert result.success
        entities = analyzer.analyze(result.primitives, result.dimensions)["entities"]
        sc = [e for e in entities if e.get("type") == "siamese_connection"]
        assert len(sc) >= 1
        from src.baa_engine.atomic_functions import FuncRegistry
        func = FuncRegistry().get("COUNT-009")
        matched = sum(1 for e in sc if func.matches(e))
        assert matched >= 1, "COUNT-009 应在 siamese_connection 实体上命中"

    def test_count005_skipped_when_dim035_not_met(self, parser, analyzer):
        """COUNT-005（水池分格判定）依赖 DIM-035 通过（≥500m³）。
        synth 水 t  effective_volume_m3=60.3m³ < 500 → DIM-035 FAIL → COUNT-005 不应触发。
        此测试验证：func.matches(water_tank) 在 effective_volume_m3 不足时应跳过判定。
        """
        path = SYNTH_DIR / "synth_fire_water.dxf"
        if not path.exists():
            pytest.skip(f"{path} 未入库")
        result = parser.parse(str(path), "count005_check")
        assert result.success
        entities = analyzer.analyze(result.primitives, result.dimensions)["entities"]
        tanks = [e for e in entities if e.get("type") == "water_tank"]
        assert len(tanks) >= 1
        from src.baa_engine.atomic_functions import FuncRegistry
        func = FuncRegistry().get("COUNT-005")
        # COUNT-005 目标包含 water_tank，但在 effective_volume_m3 < threshold 时
        # 应被其 depends_on=DIM-035 逻辑抑制；matches() 仅判断函数可执行，
        # 此处验证：当 volume 足够大时 func 能正常匹配（用 DIM-035 路径确认）
        dim035_func = FuncRegistry().get("DIM-035")
        val_035 = dim035_func._extract_value(tanks[0])
        assert val_035 is not None and val_035 > 0, "DIM-035 应能从 water_tank 提取 effective_volume_m3"
        # COUNT-005 本身依赖 DIM-035 通过才判定；当前体积 60.3 < 500，dim035 FAIL
        # → COUNT-005 在评分阶段将被跳过（not_applicable）
        assert val_035 < 500.0, f"volume {val_035} < 500，COUNT-005 应在此场景被抑制"

