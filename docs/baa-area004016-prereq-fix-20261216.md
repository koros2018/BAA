# BAA 产品力提升报告 — 候选 13 C AREA-004/016 控制室假适用分母修复

- **日期**: 2026-12-16
- **提交**: `5e33766`（已推送 origin main）
- **范围**: AREA-004/016 消防控制室面积规则的假适用分母
- **审计**: `data/fp_rate_audit_report.json`（944 张有效图纸）

---

## 1. 问题

AREA-004（消防控制室面积 ≥30㎡，GB50016-8.1.7）与 AREA-016（消防控制室
最小面积 ≥20㎡，GB50016-8.1.7）此前无 `prerequisite_types`，`target_entities`
含泛化 `room`，导致大量无 control_room 场景的图纸被计入 applicable 分母
但实际 0 判定——纯分母污染，结构性拉低判定率。

### 1.1 实证（审计报告）

| 规则 | 适用但 0 判定 | 有 control_room 实体 | 无 control_room 实体（假适用） |
|------|--------------|---------------------|-------------------------------|
| AREA-004 | 67 | 1 | **66** |
| AREA-016 | 67 | 3 | **64** |

典型假适用图纸：`Demo - Industrial building (Template F0).dxf`（仅
door/wall/window/room，无 control_room）。

### 1.2 根因

- `target_entities` 含 `room`（泛化），无 control_room 图纸也匹配 target
- 执行侧 `_specialty` 守卫（atomic_functions.py L2536/2538）已拦截普通 room
  → 返回 None（0 判定），但**规则定义无前置**，applicable 分母仍计入
- 与候选 12 已处理的 AREA-005（generator_room）、AREA-022（control_room）
  完全同源

## 2. 修复

### 2.1 前置类型添加（area_functions.py）

- AREA-004：`prerequisite_types={"control_room", "fire_control_room"}`
- AREA-016：`prerequisite_types={"control_room", "fire_control_room"}`

与 AREA-022（`{"control_room", "fire_control_room", "alarm_center"}`）同口径。
执行侧 `_is_prereq_missing`（review_routes.py）与审计脚本 `_prereq_present`
（fp_rate_audit.py）均校验前置：图纸无控制室实体 → 规则不适用，不计入
applicable 分母。

### 2.2 测试（test_dim_area_prereq.py）

- `test_area004_control_room_prereq` / `test_area016_control_room_prereq`：
  前置类型存在
- `test_area004_prereq_missing/present`、`test_area016_prereq_missing/present`：
  `_is_prereq_missing` 行为（无 control_room → 不适用；有 → 适用）

## 3. 验证

### 3.1 聚焦审计（生产等价判定）

| 图纸 | 场景 | AREA-004 | AREA-016 |
|------|------|----------|----------|
| synth_control_room.dxf | 有 control_room | 适用且判定 ✅ | 适用且判定 ✅ |
| Demo - Industrial building (Template F0).dxf | 无 control_room | **不适用** ✅ | **不适用** ✅ |

前置过滤生效：假适用图纸不再计入 applicable 分母，真适用图纸判定不受影响。

### 3.2 全量回归

`python -m pytest src/tests -q --ignore=src/tests/test_mcp_server.py`
→ **4315 passed**，28 skipped / 22 deselected，无回退。

## 4. 结论

AREA-004/016 控制室假适用分母已修复，与 AREA-005/022 同源对齐。假适用图纸
（无 control_room）不再计入 applicable 分母，判定率分母更干净。真适用图纸
（synth_control_room / baa-file-288573eb6bea 等含 control_room）判定不受影响。
无回退、无新增误报。
