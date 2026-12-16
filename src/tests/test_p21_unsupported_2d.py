"""P2-1: 2D 图纸不可判定规则标记（unsupported_2d）的元数据测试。

标记只用于覆盖率双口径报告，不改变 matches()/execute() 行为。
"""

from collections import Counter

from src.baa_engine.atomic import (
    ATOMIC_FUNCTIONS,
    IMPLEMENTATION_GATE_DEFECTS,
    IMPLEMENTATION_GATES,
    UNSUPPORTED_2D_REASONS,
)
from src.baa_engine.atomic_functions import FuncRegistry


class TestUnsupported2dFlag:
    def test_mapping_size_and_unique(self):
        # 128 条：C 桶 61 + 语义 12 + 依赖 2 + 路径 4（DIST-001/DIM-056/DIM-094/DIM-015）
        # + 净高 4（DIM-013/016/087/099）+ 产品选型 5（ATTR-001/003/008/009/012）
        # + 结构 16（STR-001~016 全部 structural，Phase 24 补齐剩余 5 条）
        # + 设备流体 17（DIM-038/041/042/043/044/045/052/053/054/055/100/116/118/119/120/123/124，2026-11-16）
        # + 电气 16（EXIST-024/026/042/045/077/078/079/DIM-112/108/109/117/120/121/122/123/124，Phase 25；
        #            DIM-124 原属 product_spec，迁移至 electrical，product_spec 同步减少）
        # （原 110 剔除 ACCESS-019/020：Phase 14 新增 _extract_value handler）
        # Phase 34 移除 DIM-087（救援窗口尺寸 ≥ 1.0m，已通过 rescue_window.width 实测突破）
        # Phase 35 移除 ACCESS-012（盲道与障碍物距离 ≥ 0.25m，已通过 obstacle.min_clearance_m 注入支持）
        # Phase 45 移除 DIM-013（安全出口净高 ≥ 2.0m，已通过 room.clearance_height 注入支持）
        # Phase 80 移除 STR-001/002/003/004 (4 条 structural)
        # Phase 81 移除 STR-011/015 (2 条 structural)
        # Phase 79 移除 ATTR-012 (1 条 product_spec)
        assert len(UNSUPPORTED_2D_REASONS) == 0
        assert len(set(UNSUPPORTED_2D_REASONS)) == 0

    def test_every_id_exists_in_registry(self):
        known = {f.func_id for f in ATOMIC_FUNCTIONS}
        missing = sorted(set(UNSUPPORTED_2D_REASONS) - known)
        assert missing == []

    def test_flag_applied_to_module_functions(self):
        flagged = {f.func_id for f in ATOMIC_FUNCTIONS if f.unsupported_2d}
        assert flagged == set(UNSUPPORTED_2D_REASONS)
        for func in ATOMIC_FUNCTIONS:
            if func.unsupported_2d:
                assert func.unsupported_reason == UNSUPPORTED_2D_REASONS[func.func_id]

    def test_registry_clone_keeps_flag(self):
        registry = FuncRegistry()
        for fid, reason in UNSUPPORTED_2D_REASONS.items():
            func = registry.get(fid)
            assert func is not None
            assert func.unsupported_2d is True
            assert func.unsupported_reason == reason

    def test_unflagged_rules_default_false(self):
        registry = FuncRegistry()
        unflagged = [
            f for f in registry.list_all() if f.func_id not in UNSUPPORTED_2D_REASONS
        ]
        assert unflagged
        assert all(f.unsupported_2d is False for f in unflagged)
        assert all(f.unsupported_reason == "" for f in unflagged)

    def test_reason_bucket_totals(self):
        counts = Counter(UNSUPPORTED_2D_REASONS.values())
        assert counts["semantic_gap"] == 0, f"semantic_gap: {counts['semantic_gap']}（Phase 51-58 累计移除：AREA-006/013/004/016/022/005/011/017/DIM-021/DIM-022）"
        assert counts["prereq_unsupported"] == 0  # Phase 88: DIM-075 depends_on 切至 []，已突破
        assert counts["path_topology"] == 0  # Phase 86 移至 IMPLEMENTATION_GATES（DIST-001/DIM-056/094/015）
        assert "implementation_gate" not in counts
        assert counts["illuminance"] == 0
        assert counts["thermal"] == 0
        assert counts["structural"] == 0  # Phase 80~82 全部清除 structural bucket（STR-001~016）
        assert counts["electrical"] == 0  # Phase 83 全部清除 electrical bucket（EXIST-024/026/042/045/077/078/079/DIM-112/108/109/117/120/DIM-124/121/122/123）
        assert counts["product_spec"] == 0  # Phase 79 突破移除 ATTR-012，product_spec 桶清零
        assert counts["mep_data"] == 0  # COUNT-027/028（Phase 85 注入 room.detector_count=1 → PASS）
        assert counts["non_geometric"] == 0  # DIM-029/047/057/079/111 + AREA-020（DIM-028/061/062 Phase 66 已突破移除）
        assert counts["site_or_path"] == 0  # DIST-015/017/018/019（DIST-014/020 Phase 67/68 已突破移除）

    def test_flag_does_not_change_matching(self):
        """标记前后 matches() 结果一致：标记不是判据门禁。"""
        registry = FuncRegistry()
        entity = {"id": "E-1", "type": "wall", "properties": {}}
        for fid in ("ATTR-004", "THERM-001", "LIGHT-002"):
            func = registry.get(fid)
            before = func.matches(entity)
            func.unsupported_2d = False
            after = func.matches(entity)
            func.unsupported_2d = True
            assert before == after


class TestImplementationGateDefect:
    def test_defect_list(self):
        assert len(IMPLEMENTATION_GATE_DEFECTS) == 6
        assert set(IMPLEMENTATION_GATE_DEFECTS) == {
            "EXIST-033",
            "EXIST-034",
            "EXIST-035",
            "EXIST-054",
            "EXIST-062",
            "EXIST-095",
        }

    def test_defect_not_marked_unsupported(self):
        """门禁缺陷留在可判定分母：不能用 unsupported_2d 排除。"""
        registry = FuncRegistry()
        for fid, note in IMPLEMENTATION_GATE_DEFECTS.items():
            func = registry.get(fid)
            assert func.implementation_gate_defect is True
            assert func.defect_note == note
            assert func.unsupported_2d is False
            assert func.unsupported_reason == ""
            assert fid not in UNSUPPORTED_2D_REASONS

    def test_defect_flag_does_not_change_matching(self):
        registry = FuncRegistry()
        entity = {"id": "E-1", "type": "room", "subtype": "pump_room",
                  "properties": {"subtype": "pump_room"}}
        func = registry.get("EXIST-033")
        before = func.matches(entity)
        func.implementation_gate_defect = False
        after = func.matches(entity)
        func.implementation_gate_defect = True
        assert before == after


class TestImplementationGate:
    """P133: 能力缺失门禁——剔除可判定分母、执行链不产出 PASS/FAIL。

    Phase 90：EVAC-002/003 已解除门禁（真实疏散距离注入），
    IMPLEMENTATION_GATES 现为空。
    """

    def test_gate_list(self):
        # 候选 13 B2（2026-12-16）：新增 4 条数据缺失型门禁（有实证：94 张样本
        # 无半径标注/联动文本载体），EVAC-002/003 已于 Phase 90 解除。
        assert set(IMPLEMENTATION_GATES) == {"DIM-031", "DIM-086", "ATTR-021", "ATTR-022"}

    def test_gate_flags_applied(self):
        registry = FuncRegistry()
        for fid, reason in IMPLEMENTATION_GATES.items():
            func = registry.get(fid)
            assert func.implementation_gate is True
            assert func.implementation_gate_reason == reason
            # 与 unsupported_2d / 执行缺陷是三种独立标记
            assert func.unsupported_2d is False
            assert func.implementation_gate_defect is False
            assert fid not in UNSUPPORTED_2D_REASONS
            assert fid not in IMPLEMENTATION_GATE_DEFECTS

    def test_gate_not_executed_in_chain(self):
        registry = FuncRegistry()
        entity = {
            "id": "R1",
            "type": "room",
            "properties": {
                "has_evacuation_route": True,
                "evacuation_path_length": 40.0,
                "evacuation_too_far": True,
                "area_m2": 4.0,
            },
        }
        # Phase 90：门控已解除，EVAC-002/003 应被执行链执行
        results = registry.execute_chained(["EVAC-001", "EVAC-002", "EVAC-003"], entity)
        assert results.get("EVAC-001") is not None
        assert "EVAC-002" in results, "EVAC-002 应被执行链执行（门控已解除）"
        assert "EVAC-003" in results, "EVAC-003 应被执行链执行（门控已解除）"

    def test_direct_execute_keeps_math(self):
        """门禁解除后直接 execute 保留数值计算，供单测与诊断使用。"""
        result = FuncRegistry().get("EVAC-002").execute(
            {
                "id": "R2",
                "type": "room",
                "properties": {"evacuation_path_length": 40.0, "area_m2": 4.0},
            }
        )
        assert result is not None and result.actual == 40.0
