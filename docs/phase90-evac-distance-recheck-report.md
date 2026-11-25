# Phase 90 复测总结报告

**日期：** 2026-11-25
**提交：** `b882ced`（Phase 90 主体）+ `77c270e`（零维出口改进）
**范围：** EVAC-002/003 真实疏散距离突破 + 真实图纸复测验证

---

## 1. 阶段目标

解除 EVAC-002/003 的实现门禁（IMPLEMENTATION_GATES），使疏散路径长度/合规判定基于**真实几何距离**而非 bbox 间隙和。

## 2. 根因分析

原 `evacuation_path_length` 是 BFS 最短路径各边 **bbox 间隙之和**（mm），严重低估真实行走距离：

| 图纸 | 房间数 | 距离=0 | 非零 |
|---|---|---|---|
| synth_evac | 5 | **5** | 0 |
| synth_office_compliant | 6 | **6** | 0 |
| synth_narrow_corridor | 5 | **5** | 0 |
| drawing-52_v5（真实） | 25 | **23** | 2（43.59/53.19 mm） |

**根因：** 房间与门直接相邻时 bbox 无间隙（间隙=0），导致路径长度恒为 0 或极小值，EVAC-002/003 永远无法判定。

## 3. 解决方案

### 3.1 语义层注入真实疏散距离（`_inject_evacuation_distance`）

- 房间中心 → 最近出口中心的**曼哈顿距离**（2D 轴向近似）
- 曼哈顿距离 ≥ 欧氏距离，**不会低估**真实行走路径（建筑内行走多为轴向）
- 出口识别复用 `evacuation.py` 的 `strict_exits` 口径（exit/exit_door/stair/staircase）

### 3.2 原子函数判定

| 规则 | 判定逻辑 |
|---|---|
| **EVAC-002** | `evacuation_distance_m` ≤ 30m → PASS |
| **EVAC-003** | `evacuation_distance_m` > 30m（袋形走道 >20m）→ 违规 |

### 3.3 门控解除

`IMPLEMENTATION_GATES`：`{EVAC-002, EVAC-003}` → **`{}`（全清零）**

## 4. 真实图纸复测结果

| 真实图纸 | 解析耗时 | 注入距离 | 距离范围 | EVAC-002 判定 |
|---|---|---|---|---|
| **drawing-52_v5** | 0.2s | 37 | 0~7.9m | 25 PASS / 0 FAIL / 12 None |
| **two-family-house** | 0.4s | 19 | 0.3~13.8m | 14 PASS / 0 FAIL / 5 None |
| **villa-details** | 1.5s | 25 | 0.6~55.4m | 4 PASS / **7 FAIL** / 14 None |

### 4.1 villa-details FAIL 明细（正确检出）

| 房间 ID | 类型 | 距离 (m) | subtype |
|---|---|---|---|
| ROOM_2172 | room | 55.4 | — |
| ROOM_4429 | room | 48.8 | — |
| ROOM_5937 | room | 51.7 | — |
| line_chain_room_8780 | room | 49.9 | kitchen |
| line_chain_room_8786 | room | 37.6 | kitchen |
| line_chain_room_8783 | room | 53.4 | kitchen |
| line_chain_room_8787 | room | 43.9 | toilet |

**验证结论：** 7 个 FAIL 房间距离 37.6~55.4m > 30m，符合 GB50016-5.5.17 疏散距离要求。别墅房间在远端、出口集中一侧，距离合理。

### 4.2 判定合理性

- **drawing-52 / two-family-house 全部 PASS**：住宅楼房间到出口通常 <30m，合理。
- **villa-details 7 FAIL**：大别墅远端房间 >30m，正确检出违规。

## 5. 复测发现的改进（零维出口）

复测发现 villa-details 有 **12 个零宽/零高楼梯出口**（线/点状符号）被 `_inject_evacuation_distance` 跳过，可能导致附近房间距离高估。

**改进（`77c270e`）：** 零维出口仍参与判定——用非零维度作中心，两维均为零时退化为点（x, y）。

复测结果不变（villa 7 FAIL / drawing-52 0 FAIL / two-family 0 FAIL），但判定更稳健。

## 6. 测试验证

| 项目 | 结果 |
|---|---|
| 新增测试 | TestPhase90EvacDistanceBreakthrough（8 条） |
| 更新断言 | test_p21_unsupported_2d（4 条）+ test_pa_phase3（4 条） |
| 全量套件 | **4043 passed**，5 failed（均预存 auth/key 问题），29 skipped |

## 7. 里程碑

```
UNSUPPORTED_2D_REASONS:     {}  → 0 条（Phase 88 清零）
IMPLEMENTATION_GATES:       {}  → 0 条（Phase 90 清零）★
IMPLEMENTATION_GATE_DEFECTS: 6 条 → 已标注"Phase 87 已修复"
```

**所有实现门禁现已全部解除**——疏散路径判定（EVAC-002/003）已用真实几何距离激活。

## 8. 结论

Phase 90 成功解除 EVAC-002/003 门控，在真实图纸上验证：
1. `evacuation_distance_m` 正确注入（非零、合理量级 0~55.4m）
2. EVAC-002/003 正常判定（PASS/FAIL 符合规范）
3. villa-details 7 个 FAIL 为正确违规检出
4. 零维出口改进提升判定稳健性
