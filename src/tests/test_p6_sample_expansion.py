"""P6 样本集扩充：synth_p6_missing_types.dxf 识别与规则激活验证。

产品评估报告 §7 P6：补齐缺失 target_entity 类型，激活 ~20+ 条规则。
验证 16 个缺失类型实体识别 + 对应规则 applicable。
"""
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.baa_engine.drawing_parser import DrawingParser  # noqa: E402
from src.baa_engine.semantic_analyzer import SemanticAnalyzer  # noqa: E402
from src.baa_engine.atomic_functions import FuncRegistry  # noqa: E402

SYNTH_DIR = ROOT / "data" / "drawings" / "real" / "synth"
P6_PATH = SYNTH_DIR / "synth_p6_missing_types.dxf"


@pytest.fixture(scope="module")
def parser():
    return DrawingParser()


@pytest.fixture(scope="module")
def analyzer():
    return SemanticAnalyzer()


@pytest.fixture(scope="module")
def parsed(parser, analyzer):
    if not P6_PATH.exists():
        pytest.skip(f"{P6_PATH} 未入库")
    result = parser.parse(str(P6_PATH), "p6_missing_types")
    assert result.success, f"synth_p6_missing_types 解析失败: {result.error}"
    semantic = analyzer.analyze(result.primitives, result.dimensions)
    return semantic["entities"]


class TestP6MissingTypeRecognition:
    """16 个缺失类型实体识别验证。"""

    @pytest.mark.parametrize("etype", [
        "fire_zone", "elevator", "fire_water_tank", "insulation", "garage",
        "smoke_vent", "refuge_area", "alarm_button", "facade", "manual_call_point",
        "slab", "opening", "boiler_room", "oil_room", "fire_pool",
        "fire_department_connection",
    ])
    def test_missing_type_recognized(self, parsed, etype):
        entities = [e for e in parsed if e.get("type") == etype]
        assert len(entities) >= 1, f"缺少 {etype} 实体，当前 types={set(e.get('type') for e in parsed)}"


class TestP6RuleActivation:
    """P6 合成图纸上对应规则应 applicable。"""

    @pytest.fixture(scope="class")
    def registry(self):
        return FuncRegistry()

    @pytest.mark.parametrize("func_id,etype", [
        # fire_zone 相关
        ("DIM-002", "fire_zone"),
        # elevator 相关
        ("EXIST-007", "elevator"),
        ("EXIST-017", "elevator"),
        # fire_water_tank 相关（DIM-035 target fire_water_tank/water_tank）
        ("DIM-035", "water_tank"),
        ("DIM-036", "water_tank"),
        # insulation 相关（THERM-003 target ground_floor/floor，需 floor 实体）
        ("THERM-003", "floor"),
        # garage 相关
        ("COUNT-013", "garage"),
        # smoke_vent 相关
        ("AREA-011", "smoke_vent"),
        # refuge_area 相关
        ("AREA-020", "refuge_area"),
        # alarm_button 相关
        ("DIM-117", "alarm_button"),
        # facade 相关
        ("THERM-007", "facade"),
        # manual_call_point 相关
        ("DIM-122", "manual_call_point"),
        # slab 相关（STR-011 target shear_wall/wall）
        ("STR-011", "wall"),
        # opening 相关（DIST-015 target door/fire_department_connection/siamese_connection/window）
        ("DIST-015", "siamese_connection"),
        # boiler_room 相关
        ("DIM-028", "boiler_room"),
        # oil_room 相关
        ("DIM-028", "oil_room"),
        # fire_pool 相关（DIM-035 target fire_water_tank/water_tank）
        ("DIM-035", "water_tank"),
        # fire_department_connection 相关
        ("COUNT-006", "fire_department_connection"),
    ])
    def test_rule_applicable(self, parsed, registry, func_id, etype):
        func = registry.get(func_id)
        assert func is not None, f"规则 {func_id} 不存在"
        entities = [e for e in parsed if e.get("type") == etype]
        assert len(entities) >= 1, f"缺少 {etype} 实体"
        matched = sum(1 for e in entities if func.matches(e))
        assert matched >= 1, f"{func_id} 应在 {etype} 实体上命中"


class TestP6ElevatorNoRegression:
    """P6 修复：普通 ELEVATOR 图层识别为 elevator（非 accessible_elevator）。"""

    def test_elevator_not_accessible(self, parsed):
        elevators = [e for e in parsed if e.get("type") == "elevator"]
        assert len(elevators) >= 1, "应有普通 elevator 实体"
        accessible = [e for e in parsed if e.get("type") == "accessible_elevator"]
        # P6 合成图无 WHEEL 层，不应有 accessible_elevator
        assert not accessible, f"不应有 accessible_elevator（ELEVATOR 图层已改回普通电梯）"
