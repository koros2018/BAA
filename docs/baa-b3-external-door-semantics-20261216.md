# BAA 产品力提升报告 — 候选 13 B3 首层疏散外门语义区分

- **日期**: 2026-12-16
- **范围**: DIM-021 首层疏散外门净宽判定的「外门」语义区分
- **背景**: 候选 13 B3 误报评估发现 DIM-021 把楼梯间内门误判为首层疏散外门

---

## 1. 问题

候选 13 B3 误报评估（2026-12-16）发现：`is_evacuation_door` 标注（Step 5.7）
把「与 stair/exit 相邻的门」都标为疏散门，但 **DIM-021 需要「首层疏散外门」
（直通室外）**，不是楼梯间内门。

### 1.1 误报实证
Phase 3 door-stair connects_to 模拟后，03d1f1d48d50 / 09c1e4e1c232 /
617fcfbc803c / ae4b47150de1 四张图纸引入 **56 条 critical/major 新增**
（DIM-021/033/034）。典型门（DOOR_512/666/667/677/779）：
- `fire_rating=2.0`（防火门）、`basis=leaf`（真实门扇）、`is_evac=True`
- 宿主墙均为 layer=0 普通墙（**无外墙/立面类型**）
- 与 stair/exit 相邻（Phase 1 adjacent 50mm），但**无 Phase 3 connects_to**

这些是**楼梯间防火门（内门）**，被 DIM-021（首层疏散外门 ≥1.1m）误判
（0.53~0.88m < 1.1m → major FAIL）。

### 1.2 外门判据缺失
库中 `external_door`/`exit_door`/`exit` 类型产出均为 **0**（聚焦检查 7 张图纸
确认）。门无 `is_external`/`external` 属性。几何判据（edge_dist/法线）均不可靠：
- is_evac 门普遍在建筑内部（楼梯间），edge_dist ≥2426mm
- 法线两侧实体计数不稳定（bbox 尺寸干扰）

## 2. 修复

### 2.1 DIM-021 外门证据判据（atomic_functions.py）
`_extract_value` 的 DIM-021 分支增加守卫：门必须是 `exit`/`exit_door`/
`external_door` 类型或带 `is_external` 属性，才按「首层疏散外门」判定。
普通 `door`/`fire_door` 无外门证据 → 拦截（宁可漏判不误报）。

### 2.2 DIM-021 定义（dim_functions.py）
- `target_entities` 加 `external_door`
- `prerequisite_types` 加 `external_door`

### 2.3 测试更新
- test_t4_door_prereq.py：`test_ground_floor_door_1200mm_passes` 改用
  `exit_door` 类型；新增 `test_plain_door_no_external_evidence_skipped`、
  `test_is_external_door_judged`
- test_atomic_functions_full.py：`test_dim021_evac_door`、
  `test_dim021_fire_door_symbol_skipped` 更新为外门证据语义

## 3. 验证

### 3.1 误报消除
DIM-021 findings 全库为 0（外门判据拦截）。03d1f1d48d50 等图纸 DIM-021=0。

### 3.2 真阳性保留
DIM-033/034 保留（楼梯间防火门确实偏窄，真阳性）：
- 03d1f1d48d50：DIM-033=1、DIM-034=1
- 09c1e4e1c232 / 617fcfbc803c / ae4b47150de1：各 DIM-033=1、DIM-034=1

### 3.3 测试
- 新增/更新 4 条测试
- 全量相关测试 **2240+ passed**（唯一失败
  `test_review_insufficient_evidence_no_fake_full_score` 为**基线既有失败**，
  与本修复无关）

### 3.4 保守口径
DIM-021 在库中不可达（无外门证据 → 0 判定），符合「宁可漏判不误报」。
待图纸提供外门图层（EXTERNAL_DOOR/外门）或 TEXT 标注（出口门/安全出口门）
证据后，DIM-021 自动恢复判定。

## 4. 结论

DIM-021 首层疏散外门语义区分已实现：楼梯间内门不再被误判为首层疏散外门，
误报消除，真阳性（DIM-033/034）保留。修复 2 的 Phase 3 door-stair / layer0
放宽仍**不实施**（误报风险高，见误报评估报告）。

剩余缺口：
- **DIM-084**（target 不含 door）：target 为 exit_door/external_door，Group 4
  别名不含 door，需独立处理
- **外门证据**：库中无 external_door/exit_door 产出，DIM-021 暂不可达（保守）
