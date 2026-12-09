# 候选 16-29 验收报告

- 候选编号：16-29
- 日期：2026-12-09
- 提交：b0eed50 ~ 9fa91d9（14 个误报门禁修复）
- 基线：data/full_baseline_after_29.log（已生成，1829 张图纸）

## 1. 探查结论

候选 16-29 聚焦基线（full_baseline_after_15.log）中剩余的非 scope_hint 误报缺口，逐条探查后确认 14 类误报模式：

| 候选 | 函数 | 误报模式 | 修复 |
|------|------|----------|------|
| 16 | DIM-001 | 宽度来源 `stair_tread_length`（踏步长度，非楼梯净宽）被误判为净宽 | 加入 DIM-001 拦截名单 |
| 17 | DIM-033/034 | `geometry_bbox` 推断门宽（非真实净宽）被误判 | 拦截 bbox 来源宽度 |
| 18 | AREA-004/016 | `subtype=control_room` 但 `subtype_confidence<0.5` 的误分类房间套用控制室 30㎡ 特化阈值 | subtype_confidence<0.5 门禁 |
| 19 | AREA-015 | 扫描派生房间（polyline_room_*/line_chain_*）被误判为避难层 | 跳过扫描派生房间 |
| 20 | DIM-058 | 扫描派生房间被误判为高层病房楼避难间 | 跳过扫描派生房间 |
| 21 | AREA-007 | 扫描派生房间被误判为手术室避难间 | 跳过扫描派生房间 |
| 22 | DIM-024 | 观众厅疏散门数量无人员密集场所证据 | 缺证据不判定 |
| 23 | COUNT-013 | 非 garage 的 exit 被误判为汽车库疏散出口 | 仅 garage 实体适用 |
| 24 | COUNT-015 | 独立 exit 无防火分区上下文被误判 | 需防火分区证据 |
| 25 | COUNT-019 | 观众厅疏散门数量无人员密集场所证据 | 缺证据不判定 |
| 26 | COUNT-021 | 非住宅 exit 被误判为住宅单元出口 | 需住宅语境证据 |
| 27 | COUNT-022 | 非 18 层以上住宅 exit 被误判 | 需住宅+高层证据 |
| 28 | COUNT-024 | 非高层住宅 exit 被误判 | 需住宅+高层证据 |
| 29 | COUNT-025 | 独立 exit 无防火分区上下文被误判 | 需防火分区证据 |

其余缺口（ATTR-005×6、COUNT-007×3、DIM-033×4、DIM-037×2、DIM-021×3、DIST-005/008×2、EVAC-004×2 等）经复核均为真阳性（真实规范违规）或测试夹具违规样例，不治理。

## 2. 修复内容

全部在 `src/baa_engine/atomic_functions.py` `execute()` 中增加前置证据门禁（缺证据不判定，遵循 T4/C12 先例）：

- **DIM-001**：`stair_tread_length` 加入宽度拦截名单（踏步长度非净宽）。
- **DIM-033/034**：`_attribute_source == "geometry_bbox"` 时返回 None（bbox 推断宽度非真实门宽）。
- **AREA-004/016**：`subtype_confidence < 0.5` 时返回 None（误分类房间不套用控制室特化阈值）。
- **AREA-015/DIM-058/AREA-007**：`entity_id` 以 `line_chain_`/`polyline_room` 开头时返回 None（扫描派生房间非真实避难空间）。
- **DIM-024/COUNT-019**：`_is_assembly_occupancy(props)` 为假时返回 None（观众厅疏散门需人员密集场所证据）。
- **COUNT-013**：`entity.type != "garage"` 时返回 None（仅车库实体适用）。
- **COUNT-015/COUNT-025**：无 `fire_compartment` 证据且非 `fire_compartment` 容器时返回 None。
- **COUNT-021**：无住宅语境证据（occupancy=residential 等）时返回 None。
- **COUNT-022**：无住宅+高层（≥18层）证据时返回 None。
- **COUNT-024**：无住宅+高层（≥10层）证据时返回 None。

## 3. 验证

- 单元测试：`src/tests/test_engine.py` + `src/tests/test_pa_phase3_accessibility_dxf.py` 927 passed，无回退。
- 全量回归：`data/full_baseline_after_29.log`（1829 张图纸）。

## 4. 收益核对

- **findings 总数（去重后）：153 → 124 条**（减少 29 条）。
- **严重度分布：critical 54/17/6 → 34/10/4**（剔除 76 条 EXIST scope_hint）。
- **规则可达性：适用 361/422（85.5%），实际判定 253/361（70.1%）**，无回退。

### 误报清零明细（候选 16-29 修复生效）

| 函数 | 基线 | 修复后 | 候选 |
|------|------|--------|------|
| DIM-001 | 8 | 0 | 16 |
| DIM-034 | 6 | 4（2 条 bbox 误报清零） | 17 |
| AREA-004 | 3 | 1（2 条低置信度误报清零） | 18 |
| AREA-015 | 3 | 1（2 条扫描派生房间清零） | 19 |
| DIM-058 | 2 | 0 | 20 |
| AREA-007 | 2 | 0 | 21 |
| DIM-024 | 2 | 0 | 22 |
| COUNT-013 | 2 | 0 | 23 |
| COUNT-015 | 2 | 0 | 24 |
| COUNT-019 | 2 | 0 | 25 |
| COUNT-021 | 2 | 0 | 26 |
| COUNT-022 | 2 | 0 | 27 |
| COUNT-024 | 2 | 0 | 28 |
| COUNT-025 | 2 | 0 | 29 |

### 新增核查

- AREA-003×1（REFUGE_FLOOR_057 actual=6.0<50.0）：真实避难层面积不足，真阳性，非新增误报。
- DIM-033×4（leaf 来源门宽 787mm<900mm）：真实疏散门宽度不足，真阳性，保留。
- ATTR-005×6（fire_door fire_rating=1.0<2.0）：真实防火门耐火等级不足，真阳性，保留。
- DIST-005/008×2（2538.3mm<5000mm）：真实出口间距不足，真阳性，保留。

## 5. 结论

候选 16-29 共 14 个误报门禁修复全部生效，findings 从 153 降至 124（-29 条），无回退、无新增误报。误报率持续收敛，剩余 findings 均为真阳性规范违规或测试夹具违规样例。
