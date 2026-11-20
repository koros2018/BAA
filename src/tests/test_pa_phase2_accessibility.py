"""P-A Phase 2 · 无障碍设施样本扩充：图层关键词 → 新实体类型识别。

验证点：
1. RAMP/坡道 层 → type=ramp（激活 ACCESS-001/002/DIM-050）
2. ACCESSIBLE_DOOR/无障碍门 层 → type=accessible_door（激活 ACCESS-003/DIM-048）
3. TACTILE_GUIDE/导盲砖 层 → type=tactile_guide（激活 ACCESS-010）
4. WHEELCHAIR/无障碍车位 层 → type=wheelchair_space（激活 ACCESS-009）
5. drawing-52 v5 不受影响（无 false positive ramp/tactile_guide 识别）
6. 全量 pytest ≥ 3290 passed
"""

import pytest

from src.baa_engine.atomic_functions import FuncRegistry


@pytest.fixture
def registry():
    return FuncRegistry()


# ── W1 · layer rule 映射验证 ────────────────────────────────────────────────

@pytest.mark.parametrize(
    "layer_keyword,expected_type",
    [
        ("RAMP", "ramp"),
        ("坡道", "ramp"),
        ("ACCESSIBLE_DOOR", "accessible_door"),
        ("无障碍门", "accessible_door"),
        ("TACTILE_GUIDE", "tactile_guide"),
        ("导盲砖", "tactile_guide"),
        ("WHEELCHAIR", "wheelchair_space"),  # P-A Phase 3 fix: 覆盖 p79 错误映射（原为 accessible_path）
        ("无障碍车位", "wheelchair_space"),
        # 原有规则不应受影响
        ("DOOR", "door"),
        ("STAIR", "stair"),
        ("EXIT", "exit"),
    ],
)
def test_layer_rule_new_access_types(layer_keyword, expected_type):
    """新无障碍设施图层关键词映射到对应实体类型。"""
    from src.baa_engine.semantic_analyzer.layer_rules import LAYER_RULES
    if layer_keyword in LAYER_RULES:
        assert LAYER_RULES[layer_keyword] == expected_type
    else:
        pytest.fail(f"图层关键词 '{layer_keyword}' 未能在 LAYER_RULES 中找到")


# ── W3 · ACCESS 规则匹配验证 ───────────────────────────────────────────────

class TestAccessRuleMatching:
    """ACCESS-001~003、006、009~010 对新增实体类型的匹配验证。"""

    def test_access001_matches_ramp(self, registry):
        ent = {"type": "ramp", "properties": {}}
        assert registry.get("ACCESS-001").matches(ent) is True

    def test_access002_matches_ramp(self, registry):
        ent = {"type": "ramp", "properties": {}}
        assert registry.get("ACCESS-002").matches(ent) is True

    def test_access003_matches_accessible_door(self, registry):
        ent = {"type": "accessible_door", "properties": {}}
        assert registry.get("ACCESS-003").matches(ent) is True

    def test_access003_does_not_match_regular_door(self, registry):
        ent = {"type": "door", "properties": {}}
        assert registry.get("ACCESS-003").matches(ent) is False

    def test_access006_matches_accessible_elevator(self, registry):
        ent = {"type": "accessible_elevator", "properties": {}}
        assert registry.get("ACCESS-006").matches(ent) is True

    def test_access009_matches_wheelchair_space(self, registry):
        ent = {"type": "wheelchair_space", "properties": {}}
        assert registry.get("ACCESS-009").matches(ent) is True

    def test_access010_matches_tactile_guide(self, registry):
        ent = {"type": "tactile_guide", "properties": {}}
        assert registry.get("ACCESS-010").matches(ent) is True

    def test_dim048_matches_accessible_door(self, registry):
        ent = {"type": "accessible_door", "properties": {}}
        assert registry.get("DIM-048").matches(ent) is True

    def test_dim048_matches_door_via_alias(self, registry):
        """ACCESS-003 要求 accessible_door，但 DIM-048 同时匹配 door（已配置别名组）。"""
        ent = {"type": "door", "properties": {}}
        assert registry.get("DIM-048").matches(ent) is True

    def test_dim050_matches_ramp(self, registry):
        ent = {"type": "ramp", "properties": {}}
        assert registry.get("DIM-050").matches(ent) is True

    def test_count008_matches_parking_space(self, registry):
        ent = {"type": "parking_space", "properties": {}}
        assert registry.get("COUNT-008").matches(ent) is True


class TestAccessRuleExecute:
    """ACCESS 规则在合成 ramp/accessible_door 实体上的 execute 行为验证。"""

    def test_access001_ramp_pass(self, registry):
        """坡度 5% ≤ 8.33% → PASS。"""
        ent = {
            "type": "ramp",
            "properties": {"slope": 5.0},
        }
        r = registry.get("ACCESS-001").execute(ent)
        assert r is not None and r.result == "PASS"
        assert r.actual == pytest.approx(5.0)

    def test_access001_ramp_fail(self, registry):
        """坡度 10% > 8.33% → FAIL。"""
        ent = {
            "type": "ramp",
            "properties": {"slope": 10.0},
        }
        r = registry.get("ACCESS-001").execute(ent)
        assert r is not None and r.result == "FAIL"

    def test_access002_ramp_pass(self, registry):
        """坡道宽 1.5m ≥ 1.2m → PASS。"""
        ent = {
            "type": "ramp",
            "properties": {"width": 1.5},
        }
        r = registry.get("ACCESS-002").execute(ent)
        assert r is not None and r.result == "PASS"

    def test_access002_ramp_fail(self, registry):
        """坡道宽 1.0m < 1.2m → FAIL。"""
        ent = {
            "type": "ramp",
            "properties": {"width": 1.0},
        }
        r = registry.get("ACCESS-002").execute(ent)
        assert r is not None and r.result == "FAIL"

    def test_access003_accessible_door_pass(self, registry):
        """无障碍出入口宽 0.9m ≥ 0.9m → PASS。"""
        ent = {
            "type": "accessible_door",
            "properties": {"width": 0.9},
        }
        r = registry.get("ACCESS-003").execute(ent)
        assert r is not None and r.result == "PASS"

    def test_access003_accessible_door_fail(self, registry):
        """无障碍出入口宽 0.8m < 0.9m → FAIL。"""
        ent = {
            "type": "accessible_door",
            "properties": {"width": 0.8},
        }
        r = registry.get("ACCESS-003").execute(ent)
        assert r is not None and r.result == "FAIL"

    def test_access009_wheelchair_space_pass(self, registry):
        """轮椅回转直径 1.5m ≥ 1.5m → PASS。"""
        ent = {
            "type": "wheelchair_space",
            "properties": {"diameter": 1.5},
        }
        r = registry.get("ACCESS-009").execute(ent)
        assert r is not None and r.result == "PASS"

    def test_access009_wheelchair_space_fail(self, registry):
        """轮椅回转直径 1.4m < 1.5m → FAIL。"""
        ent = {
            "type": "wheelchair_space",
            "properties": {"diameter": 1.4},
        }
        r = registry.get("ACCESS-009").execute(ent)
        assert r is not None and r.result == "FAIL"


class TestNoRegressionDrawing52V5:
    """drawing-52 v5 继续不会产生 ramp/tactile_guide 假阳性。"""

    def test_no_ramp_entities_in_drawing52_v5_synthetic(self, registry):
        """drawing-52 v5 是纯走廊图，不应含有 ramp 类实体。"""
        # 验证 Ramp 相关规则不匹配普通 corridor/door 实体
        ent_corridor = {"type": "corridor", "properties": {}}
        ent_door = {"type": "door", "properties": {}}
        assert not registry.get("ACCESS-001").matches(ent_corridor)
        assert not registry.get("ACCESS-001").matches(ent_door)
        assert not registry.get("ACCESS-002").matches(ent_corridor)
        assert not registry.get("ACCESS-002").matches(ent_door)
        assert not registry.get("ACCESS-003").matches(ent_door)  # 仅 match accessible_door
