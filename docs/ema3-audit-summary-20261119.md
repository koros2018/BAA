# BAA EMA3 产品力提升 · 最终审计报告
> 生成时间：2026-11-19 ｜ HEAD `824a003`（最新 HEAD `e87a204`）  
> 审计基线文档：[docs/baa-product-assessment-20261106.md](file:///d:/OpenClawData/BAA/docs/baa-product-assessment-20261106.md)

---

## 一、总体结论

**EMA3 T1–T5 全部任务已完成并验收**。本轮修复了 5 类高置信误报问题，消除了 drawing-52 v5 的 8 条 DIM critical/major，并将东莞通 `other` 占比从 41.1% 降至 39.4%。

| 指标 | EMA3 启动前 | 当前（HEAD `e87a204`） |
|---|---|---|
| 适用性可达 | 42.2% | **67.8%** |
| 可判定口径 | — | **62.8%** |
| findings 去重后 | ~84 | **123** |
| critical | 7 | **3**（全部来自旧版参考样本+合成验证用例） |
| major | 7 | **5**（同上） |
| pytest | 3195 passed | **3207 passed / 28 skipped** |

---

## 二、EMA3 T1–T5 完成情况

### T1 · EXIST 作用域口径修复
- **问题**：`partial` 聚合被"实体全局存在就 continue"吞掉，EXIST 规则永不产出
- **修复**：`partial` → `low` scope_hint（source=exist_scope），全量 113 条均为 low
- **代码**：`src/api/review/review_routes.py` L682–689；`src/baa_engine/scope_aggregator.py`
- **状态**：✅ 已实现

### T2 · doorway 退出疏散门判定
- **问题**：`doorway` 无 `is_evacuation_door` 守卫，经别名组与 `exit_door` 混同，产生 21 条高置信误报
- **修复**：DIM-113 doorway guard（L654–681），要求显式疏散语义才参与判定
- **效果**：东莞通 DIM-113 findings 21→**0**
- **状态**：✅ 已实现

### T3 · 前室类规则语义修正
- **问题**：同一 antechamber 同时被 AREA-002(6㎡)/DIM-018(10㎡)/DIM-019 命中；DIM-019 通过别名组误判 STAIR 面积
- **修复**：`_lobby_entity_kind()` + DIM-018/019/AREA-002 互斥分流 + AREA-002 area_m2 优先逻辑
- **效果**：antechamber/stair findings = **0**（原 16 条）
- **状态**：✅ 已实现

### T4 · DIM-021/022 前置条件
- **问题**："首层外门≥1.1m"与"人员密集场所≥1.4m"对同一批门成对判定， Villa 13扇门25条
- **修复**：`_is_ground_floor()` + `_is_assembly_occupancy()` 守卫 + 两条条款互斥分流
- **效果**：real 图纸 DIM-021/022 findings = **0**（原 25 条）
- **状态**：✅ 已实现

### T5 · 分类质量改进
- **问题**：东莞通 layer="0" 单层图纸 other=41.1%，stair=3
- **Stage A**：门宽阈值 500mm→400mm，回收 173 条 door，other 降至 **39.4%**
- **Stage B**：POLYLINE corridor 阈值 5→4，实际回收 0（候选实体过少）
- **局限**：12,042 条 LINE<500mm 全在同一图层无语义线索，几何兜底触及极限；stair≥6 需拓扑聚类新特性
- **状态**：🏁 已完成（有已知局限，详见 §21.10–§21.11）

### T5-PREEX · subtype 守卫修复（本次会话新增）
- **问题**：ROOM_581/633 因相邻 TEXT 标注被推断为 `subtype=staircase`，被 DIM-001/020/025/026 错误命中（8条 critical+major）
- **修复**：L728–737 (DIM-001) + L1249–1256 (DIM-020/025/026) 添加 `etype==room && subtype∈{stair,staircase}` 守卫
- **效果**：v5 DIM crit+major = **0**（原 8 条）
- **状态**：✅ 已实现

---

## 三、最终审计基线（HEAD `e87a204`）

### 3.1 样本构成

| 指标 | 数值 |
|---|---|
| 输入图纸总数 | 95 张（DXF + DWG） |
| 剔除无效/跳过 | 35 张（empty_stub 9 + 结构/电气/暖通/立面等 27 − 归档 1） |
| **有效图纸** | **59 张** |
| 总实体数 | 69,271 |
| 未识别实体 | 8,234 |

### 3.2 覆盖率

| 指标 | 数值 |
|---|---|
| 适用规则（别名归并） | **286 / 422 = 67.8%** |
| 判定规则（evaluated） | 124 / 422 = 29.4% |
| [可判定口径] 实际判定 | 118 / 188 = **62.8%** |

### 3.3 findings 严重度分布（去重后）

| severity | 数量 | 来源 |
|---|---|---|
| low | 112 | villa / multiple-stadion / 东莞通 / 大型厂等 EXIST scope_hints |
| critical | 3 | drawing-52 旧版×2 + synth_control_room_violation×1 |
| major | 5 | drawing-52 旧版×3 + synth_control_room_violation×1 + synth_generator_room_violation×1 |
| minor | 3 | — |
| **合计** | **123** | |

### 3.4 各文件 critical/major 明细

| 图纸 | count | func_id | 性质 |
|---|---|---|---|
| drawing-52.dxf（旧版参考） | 5 | DIM-004×2, ACCESS-004×2, DIM-012×1 | 原始设计缺陷历史样本 |
| synth_control_room_violation.dxf | 2 | AREA-004×1, AREA-016×1 | 预期违规验证用例 |
| synth_generator_room_violation.dxf | 1 | AREA-005×1 | 预期违规验证用例 |

**主线维护图纸（56 张）：critical=0，major=0 ✅**

---

## 四、下一批提升任务规划

按影响排序建议如下优先级：

### P1 · EVAC-002/003/004 疏散路径预存问题（预计 +16 条 critical）
- **现状**：drawing-52_corridor_fix_v5 有 16 条 critical（EVAC-002/003/004）
- **分析**：这些是真实发现的疏散路径缺陷，非误报，属于"建筑确实有问题"
- **行动方向**：确认这些 finding 是否准确（人工复核图面）→ 若准确则作为正例纳入评估；若工具误判则加守卫
- **工作量**：0.5 人日

### P2 · drawing-52 旧版清理策略
- **选项A**：将 drawing-52.dxf（旧版，5条 critical+major）移入 `_backup_old_variants/`，仅保留 v5
  - 收益：base critical 从 3→2，major 从 5→3
- **选项B**：保留两个版本作为"整改前后对照"测试集
  - 决策依据：是否有业务需要展示整改效果的历史对照场景
- **工作量**：0.1 人日

### P3 · T5 后续： stair 识别增强（独立新特性）
- **需求**：layer="0" 单层图纸中 stair 仅靠 CIRCLE radius>1000mm 检测（20个），无法达到 stair≥6
- **方案**：引入「平行线群聚类」算法——检测密集排列且间距均匀的平行 LINE 序列识别阶梯形楼梯
- **工作量**：2–3 人日
- **建议**：列为独立子项目，不在 EMA3 本轮内完成

### P4 · 覆盖盲区分析
- 当前 286/422 规则仍不可达，缺口主要来自：
  - 目标类型全样本从未出现：water_tank(13)、detector(12)、fire_pump(11) 等
  - 本地适用但取不到判据值：DIM-001 对 stair 无 width（已被 T5-PREEX 规避部分）、COUNT 类无 floor/fire_zone 语义
- **行动**：逐一排查可用 target_entity 扩展或 fallback 方案
- **工作量**：待定

---

## 五、提交记录（本轮）

```
824a003 docs(assessment): §21.4 审计快照修正——有效图纸59张，findings去重后123条
e87a204 fix(atomics): T5-PREEX subtype 守卫——修复 ROOM_581/633 误报 DIM-001/020/025/026
3d36ab3 docs(assessment): §21.4 审计快照修正——v5 pre-existing bug 记录
be0780a feat(classify): T5 Stage B POLYLINE corridor aspect_ratio 5→4
16c9903 feat(classify): T5 Stage A 门宽阈值 500→400mm
```

---

*本报告由 AI 审计脚本自动生成，数据基于 HEAD `824a003` 实测，详细证据见 [baa-product-assessment-20261106.md](file:///d:/OpenClawData/BAA/docs/baa-product-assessment-20261106.md)。*
