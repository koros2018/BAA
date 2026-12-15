# COUNT 场景规则假适用分母修复（二）（2026-12-15 · 9004615）

> 本轮为「产品力提升」延续。系统排查所有规则「适用但 0 判定」，发现
> COUNT-019/021/022/024/025/026 场景特定规则假适用分母缺口，实施修复并验证。

---

## 1. 背景：系统排查

系统排查审计 JSON（97 张有 coverage 图纸）所有规则「适用但 0 判定」，
发现 COUNT 类大量场景特定规则假适用（target 含泛化实体导致无场景图纸适用）。

## 2. 假适用分母缺口（已修复）

### 2.1 机制与证据

| 规则 | 场景实体 | 假适用图纸 | 其中判定 |
|---|---|---|---|
| COUNT-019（防火分区安全出口 GB50016-5.5.8） | fire_compartment/fire_zone | 68 | 0 |
| COUNT-021（住宅单元每层 GB50016-5.5.25） | staircase/residential_unit | 39 | 0 |
| COUNT-022（18层以上住宅 GB50016-5.5.29） | staircase/residential_unit | 39 | 0 |
| COUNT-024（高层住宅 GB50016-5.5.26） | fire_zone/staircase/residential_unit | 72 | 0 |
| COUNT-025（公共建筑 GB50016-5.5.15） | fire_zone | 76 | 0 |
| COUNT-026（房间疏散门 GB50016-5.5.16） | room | 10 | 0 |

假适用图纸全部 0 判定（场景实体缺失，无法判定），确认纯分母污染。

**COUNT-019 特殊**：5 张图无 fire_compartment 但判定（11e4504ed29b/15537d9aa5d0/
2178c0dec99d 等有 fire_zone=1、exit=2）。场景实体取 fire_compartment ∪ fire_zone
（两种命名），保留这 5 张判定图，剔除 68 张无防火分区图。

### 2.2 修复（9004615）

`count_functions.py` 为 COUNT-019/021/022/024/025/026 加 `prerequisite_types`：
- COUNT-019：`{"fire_compartment","fire_zone"}`
- COUNT-021/022：`{"staircase","residential_unit"}`
- COUNT-024：`{"fire_zone","staircase","residential_unit"}`
- COUNT-025：`{"fire_zone"}`
- COUNT-026：`{"room"}`

### 2.3 验证

- 无场景图纸（Demo - Hotel）：COUNT-019/021/022/024/025/026 均不适用（False）——
  假适用剔除。
- 有场景图纸（11e4504ed29b，fire_zone=1/staircase=1/room=12）：均适用（True）——
  不误杀真实场景图纸。
- 全量单测：**4233 passed, 28 skipped, 22 deselected**（test_mcp_server 因环境
  缺 mcp.server 隔离，既有环境问题），无回归。

## 3. 结论

1. COUNT-019/021/022/024/025/026 假适用分母已修复（剔除 68/39/39/72/76/10 张
   无场景图纸），COUNT 判定率分母减少，判定率提升。
2. 上轮（10441b5）修复 COUNT-013/015/017，本轮修复 COUNT-019/021/022/024/025/026，
   COUNT 类场景特定规则假适用已全覆盖。
3. 剩余 COUNT 未判定为样本覆盖限制（判据载体缺失）。

## 4. 复现方式

```bash
python -m pytest src/tests -q --ignore=src/tests/test_mcp_server.py
```
