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

    # ── 候选 13 D：汽车库规则车库前置 ──
    def test_dim068_garage_prereq(self):
        self._check("DIM-068", ["garage", "parking_lot", "underground_garage"])

    def test_dim069_garage_prereq(self):
        self._check("DIM-069", ["garage", "parking_lot", "underground_garage"])

    def test_dim071_garage_prereq(self):
        self._check("DIM-071", ["garage", "parking_lot", "underground_garage"])

    def test_exist063_garage_prereq(self):
        self._check("EXIST-063", ["garage", "parking_lot", "underground_garage"])

    def test_exist064_garage_prereq(self):
        self._check("EXIST-064", ["garage", "parking_lot", "underground_garage"])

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

    # ── 候选 13 C：AREA-004/016 控制室前置 ──
    def test_area004_control_room_prereq(self):
        self._check("AREA-004", ["control_room", "fire_control_room"])

    def test_area016_control_room_prereq(self):
        self._check("AREA-016", ["control_room", "fire_control_room"])

    def test_dim048_accessible_door_prereq(self):
        self._check("DIM-048", ["accessible_door", "accessible_entrance"])

    def test_dim092_accessible_door_prereq(self):
        self._check("DIM-092", ["accessible_door", "accessible_entrance"])

    # ── 候选 13 A 类：泛化 target 规则加场景前置 ──
    def test_attr006_fire_compartment_prereq(self):
        self._check("ATTR-006", ["fire_compartment", "fire_zone", "compartment"])

    def test_dist006_smoke_vent_prereq(self):
        self._check("DIST-006", ["smoke_vent", "natural_vent"])

    def test_dim084_exit_door_prereq(self):
        self._check("DIM-084", ["exit_door", "evacuation_door", "external_door"])

    def test_dim110_smoke_vent_prereq(self):
        self._check("DIM-110", ["smoke_vent", "natural_vent"])

    def test_attr017_exterior_wall_prereq(self):
        self._check("ATTR-017", ["exterior_wall", "facade"])

    def test_dim099_rescue_window_prereq(self):
        self._check("DIM-099", ["rescue_window", "rescue_opening"])

    def test_therm010_window_insul_prereq(self):
        self._check("THERM-010", ["window_insul", "insulation"])

    # ── 候选 13 B1/B2：前室命名 + 场景前置 ──
    def test_dim018_antechamber_prereq(self):
        self._check("DIM-018", ["antechamber", "staircase_lobby", "smoke_proof_lobby"])

    def test_dim019_antechamber_prereq(self):
        self._check("DIM-019", ["antechamber", "staircase_lobby", "smoke_proof_lobby"])

    def test_dim049_elevator_prereq(self):
        self._check("DIM-049", ["elevator", "accessible_elevator", "elevator_door"])

    def test_dist018_pump_room_prereq(self):
        self._check("DIST-018", ["pump_room"])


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

    def test_area004_prereq_missing(self):
        """AREA-004 有前置且图纸无 control_room → True (不适用)"""
        func = FuncRegistry().get("AREA-004")
        entity_types = {"room", "door", "wall"}  # 无 control_room
        assert _is_prereq_missing(func, entity_types) is True

    def test_area004_prereq_present(self):
        """AREA-004 有前置且图纸有 control_room → False (适用)"""
        func = FuncRegistry().get("AREA-004")
        entity_types = {"room", "door", "wall", "control_room"}
        assert _is_prereq_missing(func, entity_types) is False

    def test_area016_prereq_missing(self):
        """AREA-016 有前置且图纸无 control_room → True (不适用)"""
        func = FuncRegistry().get("AREA-016")
        entity_types = {"room", "door", "wall"}  # 无 control_room
        assert _is_prereq_missing(func, entity_types) is True

    def test_area016_prereq_present(self):
        """AREA-016 有前置且图纸有 fire_control_room → False (适用)"""
        func = FuncRegistry().get("AREA-016")
        entity_types = {"room", "door", "wall", "fire_control_room"}
        assert _is_prereq_missing(func, entity_types) is False

    def test_exist064_prereq_missing(self):
        """EXIST-064 有前置且图纸无 garage → True (不适用)"""
        func = FuncRegistry().get("EXIST-064")
        entity_types = {"stair", "staircase", "door"}  # 无 garage
        assert _is_prereq_missing(func, entity_types) is True

    def test_exist064_prereq_present(self):
        """EXIST-064 有前置且图纸有 garage → False (适用)"""
        func = FuncRegistry().get("EXIST-064")
        entity_types = {"stair", "staircase", "garage"}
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

    # ── 候选 13 A 类：泛化 target 规则前置行为 ──
    def test_dim084_prereq_missing(self):
        """DIM-084 有前置且图纸有 exit 但无 exit_door → True (不适用)"""
        func = FuncRegistry().get("DIM-084")
        entity_types = {"exit", "door", "wall"}  # 有 exit 无 exit_door
        assert _is_prereq_missing(func, entity_types) is True

    def test_dim084_prereq_present(self):
        """DIM-084 有前置且图纸有 exit_door → False (适用)"""
        func = FuncRegistry().get("DIM-084")
        entity_types = {"exit", "door", "wall", "exit_door"}
        assert _is_prereq_missing(func, entity_types) is False

    def test_dim099_prereq_missing(self):
        """DIM-099 有前置且图纸有 window 但无 rescue_window → True (不适用)"""
        func = FuncRegistry().get("DIM-099")
        entity_types = {"window", "wall", "room"}  # 有 window 无 rescue_window
        assert _is_prereq_missing(func, entity_types) is True

    def test_dim099_prereq_present(self):
        """DIM-099 有前置且图纸有 rescue_window → False (适用)"""
        func = FuncRegistry().get("DIM-099")
        entity_types = {"window", "wall", "room", "rescue_window"}
        assert _is_prereq_missing(func, entity_types) is False

    def test_attr017_prereq_missing(self):
        """ATTR-017 有前置且图纸有 window 但无 exterior_wall → True (不适用)"""
        func = FuncRegistry().get("ATTR-017")
        entity_types = {"window", "opening", "wall"}  # 无 exterior_wall
        assert _is_prereq_missing(func, entity_types) is True

    def test_attr017_prereq_present(self):
        """ATTR-017 有前置且图纸有 exterior_wall → False (适用)"""
        func = FuncRegistry().get("ATTR-017")
        entity_types = {"window", "opening", "wall", "exterior_wall"}
        assert _is_prereq_missing(func, entity_types) is False

    # ── 候选 13 B2：场景前置行为 ──
    def test_dim049_prereq_missing(self):
        """DIM-049 有前置且图纸无 elevator → True (不适用)"""
        func = FuncRegistry().get("DIM-049")
        entity_types = {"door", "room", "wall"}  # 无 elevator
        assert _is_prereq_missing(func, entity_types) is True

    def test_dim049_prereq_present(self):
        """DIM-049 有前置且图纸有 elevator → False (适用)"""
        func = FuncRegistry().get("DIM-049")
        entity_types = {"door", "room", "wall", "elevator"}
        assert _is_prereq_missing(func, entity_types) is False

    def test_dist018_prereq_missing(self):
        """DIST-018 有前置且图纸无 pump_room → True (不适用)"""
        func = FuncRegistry().get("DIST-018")
        entity_types = {"door", "room", "wall"}  # 无 pump_room
        assert _is_prereq_missing(func, entity_types) is True

    def test_dist018_prereq_present(self):
        """DIST-018 有前置且图纸有 pump_room → False (适用)"""
        func = FuncRegistry().get("DIST-018")
        entity_types = {"door", "room", "wall", "pump_room"}
        assert _is_prereq_missing(func, entity_types) is False