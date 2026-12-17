# BAA 产品力提升报告 — 候选 13 D 汽车库规则车库前置假适用修复

- **日期**: 2026-12-17
- **提交**: `24a9467`（已推送 origin main）
- **范围**: 5 条汽车库专属规则的车库前置假适用修复（误报治理方向）
- **审计**: `data/fp_rate_audit_report.json`（94 张有效图纸）

---

## 1. 问题

5 条汽车库专属规则（GB50067）的 `target_entities` 含**通用实体**（stair/
fire_curtain/corridor/fire_zone），不含车库专属实体。无车库图纸（库中 94 张
全部无 garage 场景）也匹配 target → 假适用：

| 规则 | 语义 | target | 适用但0判定 | findings |
|------|------|--------|------------|----------|
| EXIST-063 | 汽车库防火卷帘（GB50067-5.1.2） | fire_curtain/fire_shutter/fire_partition | 1 | 1（low partial） |
| EXIST-064 | 汽车库封闭楼梯间（GB50067-6.0.6） | staircase/stair/fire_stair | 41 | 16（low partial） |
| DIM-068 | 汽车通道宽度（GB50067-4.1.6） | driveway/aisle/corridor | 24 | 0（分母污染） |
| DIM-069 | 汽车库防火分区（GB50067-5.1.1） | fire_zone/parking_zone | 3 | 0（分母污染） |
| DIM-071 | 汽车库疏散楼梯宽度（GB50067-6.0.3） | staircase/stair | 41 | 0（分母污染） |

### 1.1 根因

- target 含通用实体（stair/fire_curtain/corridor/fire_zone），这些实体在
  非车库图纸也产出 → 无车库图纸匹配 target
- 规则语义是汽车库专属（GB50067），需车库场景，但无 `prerequisite_types`
- 与 EXIST-046/049（target 含 garage，库中无 garage → 未适用）不同，这 5 条
  target 不含 garage → 无车库图纸也适用

## 2. 修复

### 2.1 前置类型添加

5 条规则加 `prerequisite_types={"garage", "parking_lot", "underground_garage"}`，
与 DIM-072（候选 12 已加）同口径：

- EXIST-063/064（exist_functions.py）
- DIM-068/069/071（dim_functions.py）

执行侧 `_is_prereq_missing`（review_routes.py）与审计脚本 `_prereq_present`
（fp_rate_audit.py）均校验前置：图纸无车库实体 → 规则不适用。

### 2.2 测试（test_dim_area_prereq.py）

- `test_dim068/069/071_garage_prereq`、`test_exist063/064_garage_prereq`：
  前置类型存在
- `test_exist064_prereq_missing/present`：`_is_prereq_missing` 行为
  （无 garage → 不适用；有 → 适用）

## 3. 验证

### 3.1 聚焦审计（生产等价判定）

villa-details（有 stair 无 garage）：5 条规则全部**不适用**（此前适用）。
假适用分母与 low partial 提示消除。

### 3.2 全量回归

`python -m pytest src/tests -q --ignore=src/tests/test_mcp_server.py`
→ **4322 passed**（原 4315 + 新增 7 条前置测试），无回退。

## 4. 结论

5 条汽车库专属规则的车库前置假适用已修复，与 DIM-072 同源对齐。无车库图纸
不再计入 applicable 分母（DIM-068/069/071）或产生 low partial 提示
（EXIST-063/064）。库中无 garage 场景（样本覆盖缺口），这些规则当前适用=0，
待含车库场景的新样本到达时自动恢复判定。无回退、无新增误报。
