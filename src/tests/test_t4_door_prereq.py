"""
T4: DIM-021/022 前置条件（首层楼层证据 / 人员密集场所证据）。

验证点：
1. 无 floor=F1 证据 → DIM-021 不判定（返回 None，静默，不产出 finding）。
2. 无 occupancy=人员密集场所证据 → DIM-022 不判定。
3. 两条条款按建筑业态互斥：人员密集 → 只判 DIM-022；否则只判 DIM-021。
4. 首层外门合成样本（1.0m）仍报 1 条（DIM-021 FAIL）。
5. 非疏散门（无 is_evacuation_door）仍被既有门类防误报守卫拦截。
"""

import pytest

from src.baa_engine.atomic_functions import FuncRegistry, _is_ground_floor, _is_assembly_occupancy


@pytest.fixture
def registry():
    return FuncRegistry()


def _door(**props):
    base = {"is_evacuation_door": True, "clear_width": 0.516}
    base.update(props)
    return {"type": "door", "properties": base}


class TestGroundFloorLabel:
    def test_accepts_ground_floor_labels(self):
        for value in ("F1", "1F", "一层", "首层", "地上一层", 1, 1.0, "F1-消防"):
            assert _is_ground_floor(value) is True, value

    def test_rejects_other_floors_and_missing(self):
        for value in (None, "", "F2", "F11", "11F", "2", 2, "二层", "B1"):
            assert _is_ground_floor(value) is False, value

    def test_assembly_occupancy_evidence(self):
        assert _is_assembly_occupancy({"occupancy": "人员密集场所"}) is True
        assert _is_assembly_occupancy({"occupancy_type": "assembly"}) is True
        assert _is_assembly_occupancy({"is_assembly_occupancy": True}) is True
        assert _is_assembly_occupancy({"occupancy": "office"}) is False
        assert _is_assembly_occupancy({}) is False


class TestDIM021GroundFloorPrereq:
    def test_no_floor_evidence_is_silent(self, registry):
        """villa 13 扇门（floor=None）→ 25 条无证据误报归零。"""
        ent = _door()
        assert registry.get("DIM-021").execute(ent) is None
        assert registry.get("DIM-022").execute(ent) is None

    def test_synthetic_ground_floor_door_1000mm_fails(self, registry):
        """首层外门合成样本 1.0m → DIM-021 仍报 1 条。"""
        ent = {
            "type": "exit_door",
            "properties": {
                "is_evacuation_door": True,
                "floor": "F1",
                "clear_width": 1.0,
            },
        }
        r = registry.get("DIM-021").execute(ent)
        assert r is not None and r.result == "FAIL"
        assert r.actual == pytest.approx(1000.0)
        assert r.delta == pytest.approx(-100.0)
        # 互斥：人员密集场所条款不得同时报出
        assert registry.get("DIM-022").execute(ent) is None

    def test_ground_floor_door_1200mm_passes(self, registry):
        """首层疏散外门（exit_door 类型，有外门证据）1.2m → DIM-021 PASS。"""
        ent = {"type": "exit_door", "properties": {"is_evacuation_door": True, "floor": "F1", "clear_width": 1.2}}
        r = registry.get("DIM-021").execute(ent)
        assert r is not None and r.result == "PASS"

    def test_plain_door_no_external_evidence_skipped(self, registry):
        """候选 13 B3：普通 door 无外门证据（楼梯间内门）不按首层疏散外门判。

        楼梯间内门（与 stair/exit 相邻、is_evacuation_door=True）被误判为
        首层疏散外门（0.53~0.88m<1.1m → major FAIL）。DIM-021 现要求外门
        证据（exit/exit_door/external_door 类型或 is_external 属性）。
        """
        ent = {"type": "door", "properties": {"is_evacuation_door": True, "floor": "F1", "clear_width": 0.8}}
        assert registry.get("DIM-021").execute(ent) is None

    def test_is_external_door_judged(self, registry):
        """带 is_external 属性的门按首层疏散外门判定。"""
        ent = {"type": "door", "properties": {"is_evacuation_door": True, "floor": "F1", "is_external": True, "clear_width": 1.0}}
        r = registry.get("DIM-021").execute(ent)
        assert r is not None and r.result == "FAIL"

    def test_non_evac_door_still_skipped(self, registry):
        ent = {"type": "door", "properties": {"floor": "F1", "clear_width": 1.0}}
        assert registry.get("DIM-021").execute(ent) is None


class TestDIM022AssemblyPrereq:
    def test_no_occupancy_evidence_is_silent(self, registry):
        ent = _door(floor="F1")
        assert registry.get("DIM-022").execute(ent) is None

    def test_assembly_door_1000mm_fails_only_dim022(self, registry):
        ent = {
            "type": "exit_door",
            "properties": {
                "is_evacuation_door": True,
                "floor": "F1",
                "occupancy": "人员密集场所",
                "clear_width": 1.0,
            },
        }
        r = registry.get("DIM-022").execute(ent)
        assert r is not None and r.result == "FAIL"
        assert r.actual == pytest.approx(1000.0)
        # 互斥：首层外门条款（1.1m）不再对同一实体报出
        assert registry.get("DIM-021").execute(ent) is None

    def test_assembly_door_1500mm_passes(self, registry):
        ent = {
            "type": "door",
            "properties": {
                "is_evacuation_door": True,
                "floor": "F1",
                "occupancy_type": "assembly",
                "clear_width": 1.5,
            },
        }
        r = registry.get("DIM-022").execute(ent)
        assert r is not None and r.result == "PASS"

    def test_assembly_door_without_floor_still_judged(self, registry):
        """人员密集场所条款只依赖 occupancy，不要求楼层证据。"""
        ent = {
            "type": "door",
            "properties": {
                "is_evacuation_door": True,
                "occupancy": "人员密集场所",
                "clear_width": 1.0,
            },
        }
        r = registry.get("DIM-022").execute(ent)
        assert r is not None and r.result == "FAIL"
        assert registry.get("DIM-021").execute(ent) is None


class TestPrereqTypesPresent:
    """候选 12（2026-12-16）: 疏散门前置识别（is_evacuation_door 属性证据）。

    真实图纸中 exit_door/evacuation_door 类型从不产出（分类器把疏散门
    归类为普通 door），前置守卫若只做裸类型匹配会让 DIM-006/021/034/096、
    EXIST-021 恒为不可达。此测试验证 _prereq_types_present 把带
    is_evacuation_door=True 的门视为满足疏散门前置。
    """

    def _helper(self):
        from src.api.review._shared import _prereq_types_present
        return _prereq_types_present

    def test_bare_type_match(self):
        h = self._helper()
        assert h({"exit_door"}, {"exit_door"}) is True
        assert h({"exit_door"}, {"door"}) is False

    def test_is_evacuation_door_door_satisfies(self):
        h = self._helper()
        ents = [
            {"type": "door", "properties": {"is_evacuation_door": True}},
            {"type": "door", "properties": {}},
        ]
        assert h({"exit_door"}, {"door"}, ents) is True
        assert h({"evacuation_door"}, {"door"}, ents) is True

    def test_non_evac_door_does_not_satisfy(self):
        h = self._helper()
        ents = [{"type": "door", "properties": {}}]
        assert h({"exit_door"}, {"door"}, ents) is False

    def test_empty_prereq_always_present(self):
        h = self._helper()
        assert h(set(), {"door"}) is True
        assert h(None, {"door"}) is True

    def test_no_entities_default(self):
        h = self._helper()
        # entities 缺省 None：无属性证据可查，仅裸类型匹配
        assert h({"exit_door"}, {"door"}) is False
        assert h({"exit_door"}, {"exit_door"}) is True
