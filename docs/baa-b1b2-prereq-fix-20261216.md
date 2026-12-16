# BAA 产品力提升报告 — 候选 13 B1/B2 假适用分母修复

- **日期**: 2026-12-16
- **提交**: `c9f6a83`
- **范围**: 候选 13 B1/B2 — 前室命名统一 + 场景前置剔除假适用分母
- **审计**: 94 张有效图纸，产品力口径适用性可达 78.9%，判定率 76.6%

---

## 1. 问题

候选 13 A 类修复后，审计发现剩余「适用但 0 判定」规则中仍有假适用分母：

### B1 类：target 命名不一致（DIM-018/019）
DIM-018/019 的 `target_entities` 用 `{"lobby", "anteroom"}`，但分类器产出
`antechamber`（非 `anteroom`）。`matches()` 依赖别名组 Group 5 归并
（antechamber→lobby）才命中，`anteroom` 是无效 target。导致 7 张无前室实体
图纸（有 lobby 无 antechamber）被计入 applicable 分母但 0 判定。

### B2 类：部分假适用（DIM-049/DIST-018）
- DIM-049（无障碍电梯门洞）：target 含 `elevator`，18/19 张图纸无 elevator
  实体（假适用），仅 1 张有。
- DIST-018（消防水泵房防火分隔）：target 含 `pump_room`，14/15 张图纸无
  pump_room 实体（假适用），仅 1 张有。

| 规则 | 规范 | 修复前适用 | 修复后适用 | 假适用消除 |
|------|------|-----------|-----------|-----------|
| DIM-018 防烟楼梯间前室面积 | GB50016-6.4.3 | 13 | 6 | 7 |
| DIM-019 合用前室面积 | GB50016-6.4.3 | 13 | 6 | 7 |
| DIM-049 无障碍电梯门洞宽度 | GB50763-3.7.2 | 19 | 1 | 18 |
| DIST-018 消防水泵房防火分隔 | GB50974-5.5.4 | 15 | 1 | 14 |

**合计消除约 46 条假适用记录**。

## 2. 修复

### B1 类
DIM-018/019 的 `target_entities` 改为 `{"lobby", "antechamber"}`（用分类器
产出的类型），并新增 `prerequisite_types={"antechamber", "staircase_lobby",
"smoke_proof_lobby"}`，避免依赖别名组归并的无效 target。

### B2 类
- DIM-049 新增 `prerequisite_types={"elevator", "accessible_elevator",
  "elevator_door"}`
- DIST-018 新增 `prerequisite_types={"pump_room"}`

执行侧 `_is_prereq_missing`（review_routes.py）与审计脚本 `_prereq_present`
（fp_rate_audit.py）均校验前置：图纸无场景实体 → 规则不适用，不计入
applicable 分母。

## 3. 验证

### 3.1 假适用消除
前置过滤生效：DIM-049 19→1、DIST-018 15→1、DIM-018/019 13→6。

### 3.2 无真实判定误杀
剩余适用图纸均含场景实体（无误杀）：
- DIM-018/019 适用=6：synth_anteroom/东莞通/A23 有 antechamber，
  synth_evac/fire_lobby/office 有 smoke_proof_lobby
- DIM-049 适用=1：baa-file-12d8bf940612 有 elevator
- DIST-018 适用=1：synth_pump_room 有 pump_room

这些图纸有场景实体但 0 判定，是**数据缺失**（有实体但缺判定属性），非假适用。
保留适用，等待数据层增强。

### 3.3 测试
- 新增 8 条回归测试（4 条前置类型存在 + 4 条 `_is_prereq_missing` 行为）
- 全量测试 **4288 passed**（`--ignore=src/tests/test_mcp_server.py`）

### 3.4 审计基线
- 有效样本 94 张，适用规则 333/422（**78.9% 适用性可达**）
- 严格口径判定率 **76.6%**（255/333），实际口径 77.2%（257/333）
- findings 157 条（去重后）：critical 63 / major 19 / minor 5，EXIST scope_hint 70 条
- 虚增仅剩 EXIST-083/093（全局上下文规则，非本轮范围）

## 4. 结论

候选 13 B1/B2 假适用分母已修复。判定率维持 76.6%（A 类后），适用性可达
78.9% 不变，但分母更纯净（消除 46 条假适用记录）。

剩余判定率缺口（76.6% vs 78.9% 适用性可达）来自：
- 数据缺失（图纸有实体但缺判定属性，如 DIM-018/019/049/DIST-018 的 14 张）
- 样本覆盖缺口（无 smoke_vent/exit_door 等场景图纸）

后续方向：
- **候选 13 B2 数据缺失**：COUNT-029、ATTR-021/022（fire_alarm 缺判定属性）、
  DIM-031/086（fire_lane 缺判定属性）——等待数据层增强
- 等待含车库/无障碍/排烟场景的新样本以覆盖 DIM-072/105/048/092/DIST-006
