"""
候选 9（2026-12-14）: COUNT 场景规则 prerequisite 修复

COUNT-013/015/017 是场景特定规则（车库/楼梯/防火分区），但 target 含泛化
实体（door/exit/floor）导致无场景图纸假适用（适用但 0 判定，纯分母污染）。
加 prerequisite_types 剔除；_is_prereq_missing 扩展支持所有类别。
"""

import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.baa_engine.atomic_functions import FuncRegistry
from src.api.review.review_routes import _is_prereq_missing


class TestCountPrereq:
    def setup_method(self):
        self.reg = FuncRegistry()

    def test_count013_has_garage_prereq(self):
        """COUNT-013 需 garage 前置（汽车库规则）。"""
        f = self.reg.get("COUNT-013")
        assert f is not None
        assert "garage" in (f.prerequisite_types or [])

    def test_count015_has_staircase_prereq(self):
        """COUNT-015 需 staircase 前置（疏散楼梯规则）。"""
        f = self.reg.get("COUNT-015")
        assert f is not None
        assert "staircase" in (f.prerequisite_types or [])

    def test_count017_has_fire_zone_prereq(self):
        """COUNT-017 需 fire_zone/residential_unit 前置（住宅规则）。"""
        f = self.reg.get("COUNT-017")
        assert f is not None
        assert "fire_zone" in (f.prerequisite_types or [])


class TestCountFireZoneJudgment:
    """候选 13 D2（2026-12-17）: COUNT-015/025 的 fire_compartment vs fire_zone
    不一致缺陷修复——语义层产出 fire_zone（fire_compartment 在 94 张样本中
    0 产出），COUNT-001/019 均接受 fire_zone，COUNT-015/025 此前仅认
    fire_compartment → 适用但 0 判定（6 条记录）。修复后同口径接受 fire_zone。
    """

    def setup_method(self):
        self.reg = FuncRegistry()

    def test_count015_judges_fire_zone(self):
        """COUNT-015 在 fire_zone 容器上判定（此前仅认 fire_compartment）。"""
        f = self.reg.get("COUNT-015")
        assert f is not None
        r = f.execute(
            {"id": "FZ1", "type": "fire_zone", "properties": {"exit_count": 2}}
        )
        assert r is not None
        assert r.result == "PASS"

    def test_count015_fire_zone_fail(self):
        """COUNT-015 fire_zone 出口数 <2 → FAIL（真实反映分区出口不足）。"""
        f = self.reg.get("COUNT-015")
        r = f.execute(
            {"id": "FZ2", "type": "fire_zone", "properties": {"exit_count": 1}}
        )
        assert r is not None
        assert r.result == "FAIL"

    def test_count025_judges_fire_zone(self):
        """COUNT-025 在 fire_zone 容器上判定（此前仅认 fire_compartment）。"""
        f = self.reg.get("COUNT-025")
        assert f is not None
        r = f.execute(
            {"id": "FZ3", "type": "fire_zone", "properties": {"exit_count": 2}}
        )
        assert r is not None
        assert r.result == "PASS"

    def test_count015_plain_exit_no_context_skipped(self):
        """COUNT-015 独立 exit 实体无分区上下文 → 不判定（保持原守卫）。"""
        f = self.reg.get("COUNT-015")
        r = f.execute(
            {"id": "EXIT_1", "type": "exit", "properties": {"exit_count": 2}}
        )
        assert r is None


class TestPrereqMissingExtended:
    def test_count_prereq_missing(self):
        """COUNT-013 无 garage → 前置缺失（假适用剔除）。"""
        f = FuncRegistry().get("COUNT-013")
        assert _is_prereq_missing(f, {"door", "exit"}) is True

    def test_count_prereq_present(self):
        """COUNT-013 有 garage → 前置满足（适用）。"""
        f = FuncRegistry().get("COUNT-013")
        assert _is_prereq_missing(f, {"garage", "door"}) is False

    def test_no_prereq_returns_false(self):
        """无 prerequisite 的规则 → 不缺失（不受影响）。"""
        f = FuncRegistry().get("COUNT-001")
        assert _is_prereq_missing(f, {"fire_zone"}) is False
