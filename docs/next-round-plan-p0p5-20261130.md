# BAA 下一轮修复计划（P0'-P5'，基于 HEAD `3a0f60f` 审计基线）

> 生成时间：2026-11-30 ｜ 基于审计基线 findings 96 / critical 17
> 上一轮：[docs/change-summary-p0-p5-20261130.md](file:///d:/OpenClawData/BAA/docs/change-summary-p0-p5-20261130.md)
> 审计基线：[docs/audit-baseline-p0-p5-20261130.md](file:///d:/OpenClawData/BAA/docs/audit-baseline-p0-p5-20261130.md)

---

## 一、本轮探查结论（基于实际 findings 数据）

对当前 96 条 findings 逐文件探查后，**上一轮 §七 的三个待办方向已澄清**：

| 方向 | 探查结论 | 性质 |
|---|---|---|
| A23 DIM-001 8 条 | 全部 P5_STAIR（`stair_tread_length` 来源），净宽 0.96654m/0.7215m < 1.1m，**8 个不同楼梯**（bbox 位置各异，非重复识别） | **真实违规**，非误报 |
| 东莞通 EVAC-002/003 | ROOM_6717（46.5m² elevator_lobby）`evacuation_distance_m=55.625` > 30m，`evacuation_connected=True` | **真实超距**，非误报 |
| baa-file-e4a98405fd6c 32 条 | 全部 `source=exist_scope`（EXIST 作用域聚合 low 置信度提示） | **scope_hint 噪声**，非真实缺失构件 |

**新识别的问题**：
- A23 74 个 stair 中，宽度来源分布：`stair_out_of_range` 30 / `stair_bbox_long_edge` 21 / `stair_bbox_span` 14 / `stair_tread_length` 8 / `none` 1。其中 `stair_bbox_long_edge`（21 条）与 `stair_bbox_span`（14 条）是**不可靠来源**（楼梯间 bbox 长边 ≠ 梯段净宽），当前未产生 DIM-001 finding 但为**潜在误报源**。
- A23 8 个 P5 楼梯横跨 x∈[70224, 401442]（33 万 mm），无 floor 属性（P5 聚类未关联楼层）——**多楼层/多视图叠加**识别挑战。

---

## 二、下一轮修复计划（按优先级）

### P0' · EXIST scope_hint 降噪（价值最大，低风险）
- **问题**：baa-file-e4a98405fd6c 32 条 + A23 24 条 + 东莞通 18 条 + 1号厂房 13 条 = **87 条 low** 全部是 `source=exist_scope`（EXIST 作用域聚合 partial 低置信度提示）。这些是"目标类型部分存在但作用域聚合为 partial"的提示，**非真实缺失构件**，却占 findings 总数 96 的 90%。
- **方案**：`review_routes.py` EXIST 作用域聚合分支——当 `agg=partial` 且实体全局存在时，将 scope_hint 的 severity 从 low 进一步降为 **info/提示**（不计入 findings 严重度分布），或增加 `confidence` 字段标注低置信度，供前端过滤。
- **目标**：findings 96 → ~9（仅保留 DIM/EVAC/AREA/COUNT 等真实判定），low 48 → 0。
- **风险**：EXIST scope_hint 是 T1 修复（2026-11-19）的设计产物，降噪需确认不破坏 EXIST 规则可达性统计（适用性 69.7% 不变）。
- **涉及**：`src/api/review/review_routes.py`（L682-689 EXIST 作用域分支）。

### P1' · stair 宽度来源一致性（中等价值）
- **问题**：A23 74 个 stair 中 35 个（`stair_bbox_long_edge` 21 + `stair_bbox_span` 14）宽度来源不可靠（楼梯间 bbox 长边 ≠ 梯段净宽），为潜在 DIM-001 误报源。
- **方案**：`atomic_functions.py` DIM-001——当 `_width_source` 为 `stair_bbox_long_edge`/`stair_bbox_span`（不可靠来源）时，降低置信度（severity 降级）或跳过判定（需确凿净宽证据才判）。
- **目标**：消除潜在 DIM-001 误报（当前 0 条，预防性）。
- **风险**：可能漏掉真实违规（bbox 长边有时确实接近净宽）。需人工复核 A23 的 35 个不可靠来源 stair 的实际几何。
- **涉及**：`src/baa_engine/atomic_functions.py`（DIM-001 提取守卫）。

### P2' · A23 多楼层/多视图叠加识别（高难度，探索性）
- **问题**：A23 有效范围 x 跨度 50M mm（50km）、y 跨度 33M mm，含多个楼层/视图叠加。P5 坐标守卫已用"主体图元"缓解，但 8 个 P5 楼梯横跨 33 万 mm 无 floor 属性。
- **方案**：探索 P5 聚类关联楼层（`_detect_floor_levels` 已产出 FLOOR_2982/3533/5571/5663 等 B0 层），将 P5 楼梯按 floor 分组，避免跨楼层误聚。
- **目标**：提升 A23 楼梯识别精度（探索性，不承诺 findings 变化）。
- **风险**：高——A23 是 188723 图元超大数据中心图，多模态分布，P5 聚类跨楼层合并需谨慎。
- **涉及**：`src/baa_engine/semantic_analyzer/stair_cluster.py` + `main.py`（floor 关联）。

### P3' · 东莞通 EVAC-002/003 真实违规确认（低价值，验证性）
- **问题**：ROOM_6717 `evacuation_distance_m=55.625` > 30m 真实超距，非误报。
- **方案**：**不修复**（保留真实违规），仅补充人工复核记录，确认 55.6m 疏散距离是否与图纸实际一致。
- **目标**：验证 EVAC-002/003 判定正确性（不作为修复项）。
- **涉及**：无代码改动，仅文档记录。

---

## 三、预期效果

| 指标 | 当前 | P0' 后 | P1'+P2' 后 |
|---|---|---|---|
| findings 去重后 | 96 | ~9 | ~9（+预防性） |
| critical | 17 | 17 | 17 |
| major | 28 | 28 | 28 |
| low | 48 | ~0 | ~0 |
| pytest | 4166 passed | 4166+ | 4166+ |

**说明**：critical 17 全部为真实违规（synth_fire_water 8 + synth_fire_lobby_relayout 6 + 东莞通 2 + A23 1），**不修复**。major 28 为真实违规（A23 楼梯净宽 + synth 验证用例），**不修复**。P0' 仅降噪 EXIST scope_hint（87 条 low），P1' 预防性消除 stair 宽度不可靠来源误报。

---

## 四、验收标准

1. **P0'**：EXIST scope_hint 不再计入 findings 严重度分布（或标记 info 置信度），findings 96 → ~9，low 48 → ~0；EXIST 规则可达性（适用 69.7%）不变；pytest 无回归。
2. **P1'**：A23 35 个不可靠来源 stair 不再触发 DIM-001（或降级），无新增误报；pytest 无回归。
3. **P2'**：P5 楼梯按 floor 分组，A23 楼梯识别精度提升（探索性，不承诺 findings 变化）。
4. **P3'**：东莞通 EVAC-002/003 保留真实违规，文档记录确认。

---

## 五、风险与决策点

1. **P0' 风险**：EXIST scope_hint 降噪可能被误读为"EXIST 规则失效"。需在降噪时保留 `source=exist_scope` 标记，供前端区分"真实缺失"与"作用域提示"。
2. **P1' 风险**：stair 宽度不可靠来源降级可能漏掉真实违规。需先人工复核 A23 的 35 个 stair 实际几何，确认 bbox 长边与净宽的关系。
3. **P2' 风险**：A23 多模态分布，跨楼层误聚风险高。建议 P2' 作为探索性任务，不阻塞 P0'/P1'。
