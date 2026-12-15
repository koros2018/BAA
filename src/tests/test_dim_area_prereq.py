"""DIM/AREA 前置类型回归测试（候选 12）"""

import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.baa_engine.atomic_functions import FuncRegistry
from src.api.review.review_routes import _is_prereq_missing


class TestDimAreaPrereq:
    """验证 DIM/AREA 规则已添加 prerequisite_types"""

    def setup_method(self):
        self.reg = FuncRegistry()

    def _check(self, fid, expected):
        func = self.reg.get(fid)
        assert func is not None, f"{fid} 不存在"
        assert hasattr(func, "prerequisite_types"), f"{fid} 缺少 prerequisite_types"
        prereqs = func.prerequisite_types
        assert set(expected) & set(prereqs), \
            f"{fid} 缺少前置类型 {expected}，当前: {prereqs}"

    def test_dim006_exit_door_prereq(self):
        self._check("DIM-006", ["exit_door", "evacuation_door"])

    def test_dim021_exit_prereq(self):
        self._check("DIM-021", ["exit", "exit_door", "evacuation_door"])

    def test_dim022_assembly_prereq(self):
        self._check("DIM-022", ["assembly_hall", "auditorium", "dance_hall"])

    def test_dim024_assembly_prereq(self):
        self._check("DIM-024", ["assembly_hall", "auditorium", "dance_hall"])

    def test_dim033_staircase_prereq(self):
        self._check("DIM-033", ["staircase_door", "staircase", "stair"])

    def test_dim034_exit_door_prereq(self):
        self._check("DIM-034", ["exit_door", "evacuation_door"])

    def test_dim072_garage_prereq(self):
        self._check("DIM-072", ["garage", "parking_lot"])

    def test_dim096_exit_prereq(self):
        self._check("DIM-096", ["exit", "exit_door", "evacuation_door"])

    def test_dim113_room_prereq(self):
        self._check("DIM-113", ["room", "public_room"])

    def test_dim105_residential_prereq(self):
        self._check("DIM-105", ["residential_door", "residential_unit", "apartment"])

    def test_dim028_oil_room_prereq(self):
        self._check("DIM-028", ["oil_room", "boiler_room", "generator_room"])

    def test_dim057_entertainment_prereq(self):
        self._check("DIM-057", ["dance_hall", "entertainment_venue", "ktv"])

    def test_dim047_water_tank_room_prereq(self):
        self._check("DIM-047", ["water_tank_room", "pump_room", "water_tank"])

    def test_area005_generator_room_prereq(self):
        self._check("AREA-005", ["generator_room"])

    def test_area006_accessible_room_prereq(self):
        self._check("AREA-006", ["accessible_room", "apartment"])

    def test_area022_control_room_prereq(self):
        self._check("AREA-022", ["control_room", "fire_control_room", "alarm_center"])

    def test_dim048_accessible_door_prereq(self):
        self._check("DIM-048", ["accessible_door", "accessible_entrance"])

    def test_dim092_accessible_door_prereq(self):
        self._check("DIM-092", ["accessible_door", "accessible_entrance"])


class TestPrereqMissingDimArea:
    """_is_prereq_missing 对 DIM/AREA 规则的行为"""

    def test_dim022_prereq_missing(self):
        """DIM-022 有前置且图纸无 assembly → True (不适用)"""
        func = FuncRegistry().get("DIM-022")
        entity_types = {"door", "exit", "fire_door"}  # 无 assembly
        assert _is_prereq_missing(func, entity_types) is True

    def test_dim022_prereq_present(self):
        """DIM-022 有前置且图纸有 assembly → False (适用)"""
        func = FuncRegistry().get("DIM-022")
        entity_types = {"door", "exit", "fire_door", "auditorium"}
        assert _is_prereq_missing(func, entity_types) is False

    def test_area005_prereq_missing(self):
        """AREA-005 有前置且图纸无 generator_room → True (不适用)"""
        func = FuncRegistry().get("AREA-005")
        entity_types = {"room", "door", "wall"}  # 无 generator_room
        assert _is_prereq_missing(func, entity_types) is True

    def test_area005_prereq_present(self):
        """AREA-005 有前置且图纸有 generator_room → False (适用)"""
        func = FuncRegistry().get("AREA-005")
        entity_types = {"room", "door", "wall", "generator_room"}
        assert _is_prereq_missing(func, entity_types) is False

    def test_dim048_prereq_missing(self):
        """DIM-048 有前置且图纸无 accessible_door → True (不适用)"""
        func = FuncRegistry().get("DIM-048")
        entity_types = {"door", "entrance", "wall"}  # 无 accessible_door
        assert _is_prereq_missing(func, entity_types) is True

    def test_dim048_prereq_present(self):
        """DIM-048 有前置且图纸有 accessible_door → False (适用)"""
        func = FuncRegistry().get("DIM-048")
        entity_types = {"door", "entrance", "wall", "accessible_door"}
        assert _is_prereq_missing(func, entity_types) is False