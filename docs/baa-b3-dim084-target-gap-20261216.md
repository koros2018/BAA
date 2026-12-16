# BAA 产品力提升报告 — 候选 13 B3 DIM-084 target 覆盖缺口修复

- **日期**: 2026-12-16
- **范围**: DIM-084 首层疏散外门净宽判定的 target 覆盖缺口
- **背景**: 候选 13 B3 系列——疏散门前置/外门语义区分后的剩余缺口

---

## 1. 问题

DIM-084（首层疏散外门净宽 ≥1.2m，GB50016-6.4.7）的 target 是
`{"exit_door", "external_door"}`，**不含普通 `door`**。真实疏散门被分类器
归类为普通 `door`（图层名无 EXIT_DOOR/疏散门），不匹配 DIM-084 的 target
→ 规则不可达。

### 1.1 根因
- DIM-084 target 只认 `exit_door`/`external_door` 类型
- 库中 `exit_door`/`external_door` 产出均为 0（聚焦检查 7 张图纸确认）
- 普通 `door`（is_evacuation_door=True）不匹配 target → DIM-084 不可达

### 1.2 与 DIM-021 语义重叠
DIM-084（GB50016-6.4.7，≥1.2m）与 DIM-021（GB50016-5.5.19，≥1.1m）同为
「首层疏散外门」语义，阈值不同。两者都需外门证据 + floor=F1 前提。

## 2. 修复

### 2.1 DIM-084 定义（dim_functions.py）
- `target_entities` 加 `door`（匹配普通疏散门）
- `prerequisite_types` 不变（exit_door/evacuation_door/external_door）

### 2.2 执行侧守卫（atomic_functions.py）
- `_GENERIC_DIM_RULES` DIM-084 req_types 加 `door`
- 通用分支加 DIM-084 外门证据判据（同 DIM-021）：门须有外门证据
  （exit/exit_door/external_door 类型或 is_external 属性）+ floor=F1 首层前提，
  普通 door 无外门证据/非首层拦截

### 2.3 测试更新
- test_atomic_functions_full.py：`test_dim084_exit_door_m` 加 floor=F1；
  新增 `test_dim084_no_floor_evidence_skipped`、
  `test_dim084_plain_door_no_external_evidence_skipped`

## 3. 验证

### 3.1 target 覆盖恢复
DIM-084 applicable 恢复（target 加 door 后普通 door 匹配）：
- villa-details / 03d1f1d48d50 / synth_staircase_corridor：DIM-084
  applicable=True

### 3.2 保守口径（无误报）
DIM-084 evaluated=False（守卫拦截：无外门证据/非首层），findings=0。
库中无外门证据产出，DIM-084 保持不可达（宁可漏判不误报），待图纸提供
外门图层（EXTERNAL_DOOR/外门）或 TEXT 标注证据后自动恢复判定。

### 3.3 测试
- 新增/更新 3 条测试
- 全量相关测试 **2150 passed**（唯一失败
  `test_review_insufficient_evidence_no_fake_full_score` 为**基线既有失败**，
  与本修复无关）

## 4. 结论

DIM-084 target 覆盖缺口已修复：普通疏散门（door）现在可匹配 DIM-084，
执行侧守卫（外门证据 + floor=F1）拦截无证据门，无误报。与 DIM-021 语义
一致（首层疏散外门）。

剩余缺口：
- **外门证据**：库中无 external_door/exit_door 产出，DIM-021/084 暂不可达
  （保守口径），待图纸提供外门图层/标注证据
