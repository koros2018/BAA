# 候选 14 最终验收报告（AREA-020 避难层面积比排除普通 room）

- 日期：2026-12-08
- 提交：`fb79011`（main 已同步，推送 origin main）
- 变更文件：`src/baa_engine/atomic/fire_general/area_functions.py`、`src/tests/test_atomic_functions_full.py`（2 文件 +14/−1 行，测试 +3 条）
- 基线数据源：`data/full_baseline_after_13.log`（候选 13）、`data/full_baseline_after_14.log`（候选 14，全量 1829 张图纸）

## 1. 背景与目标

候选 13 全量基线核对后，缺口中 AREA-020（避难层人均面积 ≥5 人/m²）异常突出：

| 项 | 目标函数 | 候选 13 数量 | 处置 |
|---|---|---|---|
| 14a | AREA-020×38（东莞通 12 + 5840029dbcb8 26）| 38 | 修复 |

根因：`AREA-020.target_entities` 包含 `"room"`，导致普通房间（无避难层业态证据）也被判定；且 `people` 为字符串时触发 `str / float` 异常，产出 38 条 `error` 级 finding，均非真阳性。

## 2. 变更内容

### 2.1 14a AREA-020 移除 `"room"` 目标实体

`area_functions.py`：AREA-020 `target_entities` 从 `{"refuge_floor", "refuge_area", "room", "shelter"}` 改为 `{"refuge_floor", "refuge_area", "shelter"}`

普通房间不再匹配 AREA-020，消除 actual=0.0 与字符串除法导致的 38 条误报/error；避难层/避难场所（refuge_floor / refuge_area / shelter）保持原有判定，真阳性不受影响。

## 3. 单图验证（修复时）

| 图 | 修复前 | 修复后 | 说明 |
|---|---|---|---|
| 东莞通 | AREA-020×12 | AREA-020×0 | 普通房间不再误判 |
| 5840029dbcb8 | AREA-020×26 | AREA-020×0 | 同上 |
| refuge_floor 夹具 | AREA-020 正常 | AREA-020 正常 | 真阳性保留 ✓ |

## 4. 全量基线收益（候选 13 → 候选 14，去重后口径）

| 指标 | 候选 13 | 候选 14 | 变化 |
|---|---|---|---|
| findings 总数 | 191 | **153** | **−38**（全部为 AREA-020 error，非 critical） |
| critical | 54 | 54 | 不变 ✓（真阳性保留） |
| major | 17 | 17 | 不变 ✓ |
| minor | 6 | 6 | 不变 ✓ |
| error | 38 | **0** | **−38**（AREA-020 字符串除法异常消除） |
| 可达率 | 74.0% | 74.0% | 不变 ✓ |
| 适用规则 | 85.5% | 85.5% | 不变 ✓ |

### 4.1 目标函数逐项核对

| 函数 | 候选 13 | 候选 14 | 归属 |
|---|---|---|---|
| AREA-020 | 38 | 0 | 14a ✓ |

## 5. 回归检查

- 全量回归：`python -m pytest src/tests -q` → **4199 passed**，29 skipped / 22 deselected，无新增回退
- 未受影响函数保持原样：EVAC-002/003、ATTR-010、DIM-001×8、ATTR-005×6 等
- 唯一变更为 AREA-020 清零，其余函数计数与候选 13 完全一致

## 6. 遗留人工抽检项（不阻塞验收）

与候选 12/13 一致，均为真阳性保留：
1. A23 P5_STAIR DIM-001×8（候选 9 已确认有效测量）；
2. villa DIM-033/034（787.04±50mm，上界仍低于阈值）；
3. COUNT-013/015/019、DIM-024（2178c0de EXIT_047/048，door_count=1 < 2，合法 finding）。

## 7. 验收结论

候选 14 唯一闭环：14a 修复消除 AREA-020 38 条 error 误报，findings −38，critical/major/minor 与可达率/适用规则均不变，无回退，提交 `fb79011` 已推送 main。**验收通过**。
