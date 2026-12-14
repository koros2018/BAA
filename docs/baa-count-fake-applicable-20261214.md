# COUNT 场景规则假适用分母修复（2026-12-14 · 10441b5）

> 本轮为「产品力提升」延续（其他方向）。聚焦分析 32 张含判据载体但规则
> 未判定的图纸，发现 COUNT-013/015/017 场景特定规则假适用分母缺口，
> 实施修复并验证。

---

## 1. 背景：聚焦分析

12-14 评估确认 DIST/THERM/COUNT 为样本覆盖限制。本轮转向 dim/attr/access/area，
取证未判定根因后，聚焦分析「含判据载体实体但规则未判定」的图纸（32 张），
发现未判定主因是**规则门槛**（scope 聚合、配对条件）与**样本覆盖限制**，
但进一步排查 COUNT 类规则发现**假适用分母缺口**。

## 2. 假适用分母缺口（已修复）

### 2.1 机制

COUNT-013/015/017 是**场景特定规则**（车库/楼梯/防火分区），但 `target_entities`
含泛化实体（door/exit/floor），导致无场景图纸被计入 applicable 分母但永不判定
（0 判定）——纯分母污染。

### 2.2 证据（审计 JSON，97 张有 coverage 图纸）

| 规则 | 场景实体 | 假适用图纸 | 其中判定 |
|---|---|---|---|
| COUNT-013（汽车库 GB50067-6.0.2） | garage | 80 | 0 |
| COUNT-015（疏散楼梯 GB50016-5.5.8） | staircase | 39 | 0 |
| COUNT-017（住宅安全出口 GB50016-5.5.29） | fire_zone/residential_unit | 25 | 0 |

假适用图纸全部 0 判定（场景实体缺失，无法判定），确认纯分母污染。

### 2.3 修复（10441b5）

- `count_functions.py`：COUNT-013 加 `prerequisite_types={"garage"}`、
  COUNT-015 加 `prerequisite_types={"staircase"}`、
  COUNT-017 加 `prerequisite_types={"fire_zone","residential_unit"}`。
- `review_routes.py::_is_prereq_missing`：扩展支持所有类别（原仅 EXIST 类，
  因 `if func.category.value != "exist": return False` 限制）。有 prerequisite
  的规则检查场景实体，无则跳过（无 prerequisite 规则不受影响）。

### 2.4 验证

- 无场景图纸（Demo - Hotel）：COUNT-013/015/017 均不再适用（False）、
  无 findings——假适用剔除且执行侧一致。
- 有场景图纸（11e4504ed29b，staircase=1/fire_zone=1）：COUNT-015/017 仍适用
  （True）——不误杀真实场景图纸；COUNT-013 不适用（无 garage，正确剔除）。
- 单测：新增 `test_count_prereq.py` 6 个（prerequisite 存在 + _is_prereq_missing
  扩展 + 无 prerequisite 不受影响）。
- 全量单测：**4233 passed, 28 skipped, 22 deselected**（test_mcp_server 因环境
  缺 mcp.server 隔离，既有环境问题），无回归。

## 3. 结论

1. COUNT-013/015/017 假适用分母已修复（剔除 80/39/25 张无场景图纸），
   COUNT 判定率分母减少，判定率提升。
2. `_is_prereq_missing` 扩展支持所有类别，有 prerequisite 的规则（ACCESS/DIST
   已有 ramp/step、fire_door 等）适用判定一致。
3. 剩余 COUNT 未判定（COUNT-002/005/008 等）为样本覆盖限制（判据载体缺失）。

## 4. 复现方式

```bash
# 单测
python -m pytest src/tests/test_count_prereq.py -q

# 全量（排除环境缺失的 mcp_server）
python -m pytest src/tests -q --ignore=src/tests/test_mcp_server.py
```
