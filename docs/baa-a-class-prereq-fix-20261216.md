# BAA 产品力提升报告 — 候选 13 A 类假适用分母修复

- **日期**: 2026-12-16
- **提交**: `4887ba0`
- **范围**: 候选 13 A 类 — 泛化 target 规则加场景前置类型
- **审计**: 94 张有效图纸，产品力口径适用性可达 78.9%，判定率 76.6%

---

## 1. 问题

ATTR-006、DIST-006、DIM-084、DIM-110、ATTR-017、DIM-099、THERM-010 共 7 条
规则此前无 `prerequisite_types`，`target_entities` 含泛化实体（floor/window/
exit_door/opening 等），导致大量无场景图纸被计入 applicable 分母但实际 0
判定——纯分母污染，结构性拉低判定率。

| 规则 | 规范 | 场景实体 | 修复前适用 | 修复后适用 | 假适用消除 |
|------|------|---------|-----------|-----------|-----------|
| ATTR-006 楼板耐火极限 | GB50016-5.1.2 | fire_compartment/fire_zone/compartment | 24 | 0 | 24 |
| DIST-006 排烟口与安全出口距离 | GB50016-9.2.3 | smoke_vent/natural_vent | 22 | 0 | 22 |
| DIM-084 首层疏散外门净宽 | GB50016-6.4.7 | exit_door/evacuation_door/external_door | 21 | 0 | 21 |
| DIM-110 自然排烟窗面积比 | GB50016-9.2.3 | smoke_vent/natural_vent | 20 | 0 | 20 |
| ATTR-017 外墙上下层开口防火分隔 | GB50016-6.3.5 | exterior_wall/facade | 20 | 1 | 19 |
| DIM-099 救援窗口 | GB50016-7.2.3 | rescue_window/rescue_opening | 20 | 2 | 18 |
| THERM-010 外窗保温层厚度 | GB55015-3.2.2 | window_insul/insulation | 20 | 3 | 17 |

**合计消除约 141 条假适用记录**（含跨图纸去重前的逐图计数）。

## 2. 修复

在 7 条规则的 `AtomicFunction` 定义中新增 `prerequisite_types`，指定场景实体。
执行侧 `_is_prereq_missing`（review_routes.py）与审计脚本 `_prereq_present`
（fp_rate_audit.py）均校验前置：图纸无场景实体 → 规则不适用，不计入 applicable
分母。

## 3. 验证

### 3.1 假适用消除
前置过滤生效：ATTR-006/DIST-006/DIM-084/DIM-110 适用 24/22/21/20→0、
ATTR-017 20→1、DIM-099 20→2、THERM-010 20→3。

### 3.2 无真实判定误杀
剩余适用图纸均含场景实体（无误杀）：
- ATTR-017 适用=1：A23云计算中心有 facade
- DIM-099 适用=2：东莞通、A23云计算中心有 rescue_window
- THERM-010 适用=3：3 张有 insulation

这些图纸有场景实体但 0 判定，是**数据缺失**（有实体但缺判定属性），非假适用。
保留适用，等待数据层增强。

### 3.3 测试
- 新增 13 条回归测试（7 条前置类型存在 + 6 条 `_is_prereq_missing` 行为）
- 全量测试 **4267 passed**（`--ignore=src/tests/test_mcp_server.py`）

### 3.4 审计基线
- 有效样本 94 张，适用规则 333/422（**78.9% 适用性可达**）
- 严格口径判定率 **76.6%**（255/333），实际口径 77.2%（257/333）
- findings 157 条（去重后）：critical 63 / major 19 / minor 5，EXIST scope_hint 70 条

## 4. 结论

候选 13 A 类假适用分母已修复。判定率从候选 12 后 75.7% 提升到 76.6%。

剩余判定率缺口（76.6% vs 78.9% 适用性可达）来自：
- 数据缺失（图纸有实体但缺判定属性，如 ATTR-017/DIM-099/THERM-010 的 6 张）
- 样本覆盖缺口（无 smoke_vent/exit_door 等场景图纸）

后续方向：
- **候选 13 B1 类**：DIM-019/018 的 target 命名不一致（anteroom vs antechamber）
- **候选 13 B2 类**：DIM-049 加 elevator 前置、DIST-018 加 pump_room 前置
- 等待含车库/无障碍/排烟场景的新样本以覆盖 DIM-072/105/048/092/DIST-006
