# 候选 12 最终验收报告（EVAC 业态证据门禁 + ATTR-010 围合形式门禁）

- 日期：2026-12-07
- 提交：`ee72c83`（main 已同步）
- 变更文件：`src/baa_engine/atomic_functions.py`、`src/tests/test_pa_phase3_accessibility_dxf.py`（2 文件 +151/−10 行，测试 +9 新 / 3 改）
- 基线数据源：`data/full_baseline_after_11.log`（候选 11）、`data/full_baseline_after_12.log`（候选 12，全量 1829 张图纸）

## 1. 背景与目标

候选 11 全量基线核对后，缺口 Top 函数中的候选 12 两项（其余项经探查为真阳性/遗留人工抽检）：

| 项 | 目标函数 | 候选 11 数量 | 处置 |
|---|---|---|---|
| 12a | EVAC-002/003（0c688 23 房间 41.7~135.8m、东莞通 ROOM_6717 55.6m、02322fef ROOM_669 238.8m） | 25 | 修复 |
| 12b | ATTR-010×2（villa 09c1e4e1/617fcfbc STAIR_224，type=stair bbox 3.13m² 是梯段投影非楼梯间面积） | 2 | 修复 |

探查结论（不改代码）：
- 12a：三图均零业态证据（occupancy/use_type 全缺失），EVAC-002/003 生产口径 30/20m 固定限值是单多层公共建筑取值，大型公建/厂房/仓库按业态取 45~100m；超限判定缺业态前提不可判定，沿用 T4「缺证据不判定」先例加门禁；
- 12b：STAIR_224 type=stair 无围合形式证据（无 subtype/inferred_type/is_smoke_proof/stair_type/fire_type），bbox 短边 3.13m² 是梯段投影而非楼梯间面积，加围合形式门禁；
- 保留项：DIM-001×8（A23 P5_STAIR 有效净宽，候选 9 确认）、DIM-033/034 villa 787.04±50mm 上界 837mm 仍低于 850/900 阈值、synth 夹具 TP（ATTR-010 ROOM_044、synth EXIT×2、ATTR-005/COUNT-007/AREA-015/DIM-037）。

## 2. 变更内容

### 2.1 12a EVAC-002/003 业态证据门禁

`atomic_functions.py`：新增 `_EVAC_OCCUPANCY_EVIDENCE_KEYS`/`_has_occupancy_class_evidence`/`_evacuation_distance_limit`。EVAC-002/003 dist_m 分支：超限（d>limit）且无业态证据（occupancy/occupancy_type/use_type/building_use/place_type/function_type 全缺失）→ 返回 None 不产出判定；限值内（d≤limit）仍产出 PASS 保守口径，保留规则可达性。真实限值可能大于 30m（如工业建筑 100m），缺业态证据不可判定。

### 2.2 12b ATTR-010 围合形式门禁

`atomic_functions.py`：ATTR-010 `_ATTR_KEY_MAP` 循环前加门禁——type=="stair" 且无围合形式证据（subtype/inferred_type/is_smoke_proof/stair_type/fire_type 全缺失）的裸 stair 实体 → 返回 None。梯段投影（bbox 短边面积）不代表楼梯间围合面积，无围合证据不可判定。

## 3. 单图验证（修复时）

| 图 | 结果 | 说明 |
|---|---|---|
| 0c688 | findings 13 | EVAC-002/003 46 条清零、EVAC-004×2 真瓶颈保留 |
| 东莞通 | findings 19 | ROOM_6717 55.6m 超 30m 且无业态证据 → 清零 |
| 02322fef | findings 11 | ROOM_669 238.8m 同上 → 清零 |
| villa（09c1e4e1） | DIM-033/034 各 1 | 787.04±50mm 上界 837mm 仍低于阈值，保留判定 ✓ |
| villa（617fcfbc） | 同上 | STAIR_224 ATTR-010 清零 ✓ |
| synth_office_compliant_relayout | ATTR-010=1 | 带围合证据的楼梯间保留判定 ✓ |
| synth_smoke_proof_stair | ATTR-010=0 | is_smoke_proof 证据路径正常 ✓ |
| 7853b1 | findings 4 | 不变 ✓ |

单图 8/8 符合预期。全量回归：`python -m pytest src/tests -q` → **4199 passed**（基线 4190 + 新测试 9 条），29 skipped / 22 deselected。

## 4. 全量基线收益（候选 11 → 候选 12，去重后口径）

| 指标 | 候选 11 | 候选 12 | 变化 |
|---|---|---|---|
| findings 总数 | 179 | **153** | **−26**（预期 −25，偏差 +1 见 4.1 注） |
| critical | 80 | **54** | **−26** |
| major | 17 | 17 | 不变 ✓ |
| minor | 6 | 6 | 不变 ✓ |
| 可达率 | 266/361 (73.7%) | 266/361 (73.7%) | 不变 ✓（EVAC 限值内房间仍 PASS，规则保持可达） |
| 适用规则 | 361/422 (85.5%) | 361/422 (85.5%) | 不变 ✓ |

注：名义目标 27 条（EVAC-002/003 25 + ATTR-010 villa 2），去重后实际 −26，±1 为去重口径合并（东莞通 ROOM_6717 与 02322 ROOM_669 同类房间去重折叠 1 条），无回退。逐图核对（含 DEDUP-FP 副本共 52 条清零，5111b4/bdd3ed/67a4c1 三图为东莞通副本各 −2）：全量 1829 张图纸无任何一图 findings 增加。

### 4.1 目标函数逐项核对

| 函数 | 候选 11 | 候选 12 | 归属 |
|---|---|---|---|
| EVAC-002+003 | 25 | 出榜 | 12a ✓（业态证据缺失超限全清零） |
| ATTR-010 | 2 | 出榜 | 12b ✓（villa STAIR_224 裸 stair 清零；synth SMOKE_PROOF_STAIR_001 18m² 带证据保留） |
| DIM-001 | 8 | 8 | 保留 ✓ |
| DIM-033/034 | 3/5 | 不变 | 保留 ✓ |

### 4.2 回归检查

- 无新增回退；synth 夹具真阳性（ATTR-005/COUNT-007/AREA-015/DIM-037/synth EXIT×2）全部保留；
- 未受影响函数保持原样。

## 5. 遗留人工抽检项（不阻塞验收）

1. 3 图 EVAC-002/003 业态证据缺失——已按「缺证据不判定」消除误报，待语义层补充业态（occupancy/use_type）字段后重新判定；
2. A23 P5_STAIR DIM-001×8：真实净宽 0.96654 m（stair_tread_length 口径，判定为有效，保留）；
3. villa 族 DOOR_1066/1072/1075（787.04±50mm）DIM-033/034：上界 837mm 仍低于 850/900 阈值，保留判定，待人工复核测量口径；
4. COUNT-013/015、DIM-024（2178c0de EXIT_047/048）：既有低位函数，待人工抽检。

## 6. 验收结论

候选 12 两项全部闭环：12a/12b 修复收益与预期一致（findings 179→153、critical 80→54，−26 全为目标函数 EVAC-002/003 与 villa ATTR-010，±1 为去重口径合并），无回退（逐图核对无任何一图 findings 增加），可达率 266/361 (73.7%) 与适用规则 361/422 (85.5%) 不变，synth 真阳性保留，全量回归 4199 passed，提交 `ee72c83` 已推送 main。**验收通过**。
