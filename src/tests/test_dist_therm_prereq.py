"""DIST/THERM 前置类型回归测试（候选 11）"""

import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.baa_engine.atomic_functions import FuncRegistry
from src.api.review.review_routes import _is_prereq_missing


class TestDistThermPrereq:
    """验证 DIST/THERM 规则已添加 prerequisite_types"""

    def setup_method(self):
        self.reg = FuncRegistry()

    def test_dist015_has_siamese_connection_prereq(self):
        func = self.reg.get("DIST-015")
        assert func is not None, "DIST-015 不存在"
        assert hasattr(func, "prerequisite_types"), "DIST-015 缺少 prerequisite_types"
        prereqs = func.prerequisite_types
        assert "siamese_connection" in prereqs or "fire_department_connection" in prereqs, \
            f"DIST-015 缺少水泵接合器前置类型，当前: {prereqs}"

    def test_dist017_has_water_tank_prereq(self):
        func = self.reg.get("DIST-017")
        assert func is not None, "DIST-017 不存在"
        assert hasattr(func, "prerequisite_types"), "DIST-017 缺少 prerequisite_types"
        prereqs = func.prerequisite_types
        assert "water_tank" in prereqs or "fire_water_tank" in prereqs, \
            f"DIST-017 缺少消防水箱前置类型，当前: {prereqs}"

    def test_dist020_has_garage_prereq(self):
        func = self.reg.get("DIST-020")
        assert func is not None, "DIST-020 不存在"
        assert hasattr(func, "prerequisite_types"), "DIST-020 缺少 prerequisite_types"
        prereqs = func.prerequisite_types
        assert "garage" in prereqs or "parking_lot" in prereqs, \
            f"DIST-020 缺少汽车库前置类型，当前: {prereqs}"

    def test_therm001_has_exterior_wall_prereq(self):
        func = self.reg.get("THERM-001")
        assert func is not None, "THERM-001 不存在"
        assert hasattr(func, "prerequisite_types"), "THERM-001 缺少 prerequisite_types"
        prereqs = func.prerequisite_types
        assert "exterior_wall" in prereqs, \
            f"THERM-001 缺少外墙前置类型，当前: {prereqs}"

    def test_therm007_has_exterior_wall_facade_prereq(self):
        func = self.reg.get("THERM-007")
        assert func is not None, "THERM-007 不存在"
        assert hasattr(func, "prerequisite_types"), "THERM-007 缺少 prerequisite_types"
        prereqs = func.prerequisite_types
        assert "exterior_wall" in prereqs or "facade" in prereqs, \
            f"THERM-007 缺少外墙/幕墙前置类型，当前: {prereqs}"


class TestPrereqMissingExtendedDistTherm:
    """_is_prereq_missing 扩展到 DIST/THERM 类别的行为"""

    def test_dist_prereq_missing_returns_true(self):
        """DIST 规则有前置类型且图纸无该类型 → True (不适用)"""
        func = FuncRegistry().get("DIST-015")
        entity_types = {"wall", "door", "window", "room"}  # 无 siamese_connection
        assert _is_prereq_missing(func, entity_types) is True

    def test_dist_prereq_present_returns_false(self):
        """DIST 规则有前置类型且图纸有该类型 → False (适用)"""
        func = FuncRegistry().get("DIST-015")
        entity_types = {"wall", "door", "window", "room", "siamese_connection"}
        assert _is_prereq_missing(func, entity_types) is False

    def test_therm_prereq_missing_returns_true(self):
        """THERM 规则有前置类型且图纸无该类型 → True (不适用)"""
        func = FuncRegistry().get("THERM-001")
        entity_types = {"wall", "door", "window", "room"}  # 无 exterior_wall
        assert _is_prereq_missing(func, entity_types) is True

    def test_therm_prereq_present_returns_false(self):
        """THERM 规则有前置类型且图纸有该类型 → False (适用)"""
        func = FuncRegistry().get("THERM-001")
        entity_types = {"wall", "door", "window", "room", "exterior_wall"}
        assert _is_prereq_missing(func, entity_types) is False

    def test_no_prereq_returns_false(self):
        """无前置类型的规则 → False (不因前置拦截)"""
        func = FuncRegistry().get("DIST-001")  # 无 prerequisite_types
        entity_types = {"wall", "door", "room"}
        assert _is_prereq_missing(func, entity_types) is False