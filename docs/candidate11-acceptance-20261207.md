# 候选 11 最终验收报告（设备间疏散门条款口径 + 叶宽不确定度边界守卫）

- 日期：2026-12-07
- 提交：`2c78f41`（main 已同步）
- 变更文件：`src/baa_engine/atomic_functions.py`、`src/baa_engine/semantic_analyzer/evacuation.py`、`src/tests/test_engine.py`、`src/tests/test_atomic_functions_full.py`、`src/tests/test_p107_doorway_evacuation.py`（5 文件 +158/−1 行，测试 +7 条）
- 基线数据源：`data/full_baseline_after_10.log`（候选 10）、`data/full_baseline_after_11.log`（候选 11，全量 1829 张图纸）

## 1. 背景与目标

候选 10 全量基线核对后，缺口 Top 函数中的候选 11 三项（其余项经探查为真阳性/遗留人工抽检）：

| 项 | 目标函数 | 候选 10 数量 | 处置 |
|---|---|---|---|
| 11a | COUNT-016/020/026×3 各（0c688 设备间 door_count=1 误判） | 9 | 修复 |
| 11b | EVAC-004×5（331b B10 小隔间 0.75m 门 ±0.05m 不确定度触 0.8m 阈值） | 5 | 修复 |
| 11c | DIM-033×5（villa 族 875.52±50mm 门 上界 925.5mm 越 900 阈值） | 5 | 修复 |

探查结论（不改代码）：
- DIM-001×8（A23 P5_STAIR，0.96654m 有效净宽）——候选 9 已确认保留；
- ATTR-005×6 / COUNT-007×3 / DIM-037×2 / AREA-015×2（synth 夹具）——真阳性保留；
- EVAC-002/003×25——30m 固定限值 vs 大型公建/工业建筑（45–100m 视业态），业态证据缺失不可判定，沿遗留人工抽检；
- villa DIM-034（787.04±50mm 上界 837mm 仍低于 850）与 ATTR-010（STAIR_224 3.13m²）——保留待人工复核。

## 2. 变更内容

### 2.1 11a COUNT-016/020/026 设备空间排除

`atomic_functions.py`：设备空间（equipment_room/pump_room/utility/elevator/shaft）不适用「房间疏散门 ≥2」条款（GB50016-5.5.15：设备、管道房间的门不计入疏散门）。0c688 设备层 ROOM_3110（93.6m²）/polyline_room_5907（132m²，inferred equipment_room conf 0.571/0.743）door_count=1 被三函数判 critical 属口径错配。与 EVAC 设备空间排除（2026-11-02 根因 2）同口径。

### 2.2 11b EVAC-004 叶宽不确定度守卫

`evacuation.py`：门宽近似测量（width_basis=leaf，±_width_uncertainty_m 0.05m）上界 width+unc ≥0.8m 时窄性不可确认，不判瓶颈。331b 图 B10 小隔间 DOOR_214/223/230（0.75±0.05m，上界 0.80m）误报消除；0.70±0.05m 上界 0.75m < 0.8m 仍判瓶颈（不漏报）。

### 2.3 11c DIM-033/034 叶宽不确定度边界守卫

`atomic_functions.py`：DIM-033/034 对 approximate+leaf 门宽，val+unc 越过阈值（900/850mm）→ 不可判定。villa 族 DOOR_670/681（875.52±50mm，上界 925.5mm）DIM-033 消除；DOOR_1066/1072/1075（787.04±50mm，上界 837mm 仍低于 850/900）保留判定。

## 3. 单图验证（修复时）

| 图 | 修复前 | 修复后 | 说明 |
|---|---|---|---|
| 0c688 | findings 65 | **59** | 11a 生效（COUNT×6 清零）；EVAC-004×2 真瓶颈保留 |
| 331b | findings 8 | **5** | 11b 生效（EVAC-004×3 清零） |
| villa（09c1e4e1） | DIM-033×2 | **1** | 11c 生效（875.52 不判，787.04 保留）；DIM-034×1 不变 |
| 02322fef | EVAC-002/003×1 各 | **不变** | 遗留人工抽检项，未受影响 |
| 7853b1 | findings 4 | **4** | 不变 ✓ |
| synth_generator_room_violation | COUNT×1 各 | **保留** | generator_room 不在排除集，TP 保护 ✓ |

全量回归：`python -m pytest src/tests -q` → **4190 passed**（基线 4183 + 新测试 7 条），29 skipped / 22 deselected。

## 4. 全量基线收益（候选 10 → 候选 11，去重后口径）

| 指标 | 候选 10 | 候选 11 | 变化 |
|---|---|---|---|
| findings 总数 | 190 | **179** | **−11**（预期 ~179，完全符合） |
| critical | 89 | **80** | **−9** |
| major | 17 | 17 | 不变 ✓ |
| minor | 8 | 6 | −2 |
| 可达率 | 266/361 (73.7%) | 266/361 (73.7%) | 不变 ✓ |
| 适用规则 | 361/422 (85.5%) | 361/422 (85.5%) | 不变 ✓ |

### 4.1 目标函数逐项核对

| 函数 | 候选 10 | 候选 11 | 归属 |
|---|---|---|---|
| COUNT-016 | 3 | 出榜（1） | 11a ✓ |
| COUNT-020 | 3 | 出榜（1） | 11a ✓ |
| COUNT-026 | 3 | 出榜（1） | 11a ✓ |
| EVAC-004 | 5 | 2 | 11b ✓（预期 2，0c688 真瓶颈保留） |
| DIM-033 | 5 | 3 | 11c ✓（预期 3，787.04mm 门保留） |
| DIM-034 | 5 | 5 | 不变 ✓（787.04 上界 837 仍低于 850） |
| DIM-021 | 2 | 2 | 不变 ✓ |
| EVAC-002+003 | 25 | 25 | 遗留人工抽检，不变 ✓ |

收益分解：−11 = COUNT −6（6 critical）+ EVAC-004 −3（3 critical）+ DIM-033 −2（2 minor）；critical −9 = 6+3，minor −2。

### 4.2 回归检查

- 无新增回退函数：候选 11 榜单低位项（DIM-024/COUNT-013/COUNT-015=2 各）为既有低位函数出榜后自然露出，候选 10 同口径计数未变；
- 未受影响函数保持原样：EVAC-002/003×25、DIM-001×8、ATTR-005×6、DIM-034×5、AREA-004×3、COUNT-007×3、DIM-037×2、ATTR-010×2、AREA-015×2；
- synth 夹具真阳性（COUNT-007/DIM-037/AREA-015/generator_room COUNT）全部保留。

## 5. 遗留人工抽检项（不阻塞验收）

1. `baa-file-0c68821e2673.dxf` 等 3 图 EVAC-002/003 共 25 房间疏散距离（30m 固定限值 vs 业态相关限值，业态证据缺失）；
2. A23 P5_STAIR：真实净宽 0.96654 m（stair_tread_length 口径，判定为有效，保留）；
3. villa 族 DOOR_1066/1072/1075（787.04±50mm）DIM-033/034 与 STAIR_224（3.13m²）ATTR-010 待人工复核。

## 6. 验收结论

候选 11 三项全部闭环：11a/11b/11c 修复收益与预期完全一致（findings −11、critical −9），无回退，可达率与真阳性保留不受影响，全量回归 4190 passed，提交 `2c78f41` 已推送 main。**验收通过**。
