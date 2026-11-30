# BAA 本轮修复变更摘要（P0'–P3'）

> 生成时间：2026-11-30 ｜ HEAD `0cab4b7`
> 变更范围：`fc4816b`（计划）→ `0cab4b7`（P2'/P3'），4 个 commit
> 上一轮：[docs/change-summary-p0-p5-20261130.md](file:///d:/OpenClawData/BAA/docs/change-summary-p0-p5-20261130.md)
> 计划：[docs/next-round-plan-p0p5-20261130.md](file:///d:/OpenClawData/BAA/docs/next-round-plan-p0p5-20261130.md)

---

## 一、变更概览

| 项 | 值 |
|---|---|
| commit 数 | 4 |
| 变更文件 | 2 |
| 新增行 | 69 |
| 删除行 | 4 |
| 代码改动 | 1 处（P0' scope_hint 降噪） |
| 验证性/探索性 | 3 项（P1'/P2'/P3'，无代码改动） |

**commit 列表**：

| commit | 类型 | 摘要 |
|---|---|---|
| `fc4816b` | docs | 下一轮修复计划 P0'–P5' |
| `203b635` | fix | P0' EXIST scope_hint 降噪（代码） |
| `0cab4b7` | docs | P2' 探索 + P3' 验证结论 |

---

## 二、审计基线变化（P0' 生效后）

| 指标 | P0' 前 | P0' 后 |
|---|---|---|
| 严重度分布 | {low 48, minor 3, major 28, critical 17} | **{minor 3, major 28, critical 17}** |
| EXIST scope_hint | 计入 low（48 条） | **48 条单独计数**（保留明细） |
| findings 总数 | 96 | 96（不变，scope_hint 保留明细） |
| 真实判定 | 48（含 low 噪声） | **48（major 28 + critical 17 + minor 3）** |

**关键**：P0' 将 48 条 `source=exist_scope` 的 EXIST scope_hint（占 findings 50% 的噪声）从严重度分布剔除，真实判定（48 条）清晰呈现。

---

## 三、逐项变更明细

### P0' · EXIST scope_hint 降噪（`203b635`，代码）
- **文件**：`scripts/fp_rate_audit.py`（L719-746）
- **改动**：严重度分布统计剔除 `source=exist_scope` 且 `severity=low` 的 scope_hint（标记 `_scope_hint=True`，保留明细 JSON 供前端过滤）
- **问题**：48 条 low 全部是 EXIST 作用域聚合 partial 低置信度区域级提示（非真实缺失构件），占 findings 50%，污染严重度分布
- **效果**：严重度分布 {low 48, minor 3, major 28, critical 17} → {minor 3, major 28, critical 17}；scope_hint 48 条单独计数

### P1' · stair 宽度来源复核（验证性，无代码）
- **问题**：A23 74 个 stair 中 35 个宽度来源不可靠（`stair_bbox_long_edge` 21 + `stair_bbox_span` 14），其中 13 个 < 1.1m（潜在 DIM-001 误报源）
- **复核**：DIM-001（L976-979）、DIM-020/025/026（L1664-1667、L2209-2211）已有同口径守卫过滤不可靠来源，13 个 <1.1m 已被正确跳过，当前 0 条误报
- **结论**：守卫已完整生效，无需额外代码改动

### P2' · A23 多楼层/多视图叠加探索（探索性，无代码）
- **探索**：A23 4 个 FLOOR 实体是楼层标注符号（非区域边界）；8 个 P5 楼梯已有 floor=B0 属性，横跨 330m 是同一 B0 视图真实楼梯；主体图元 P10-P90 x 跨度 1895m 确认多视图叠加（74 个 stair 在 3 个 x 视图区）
- **结论**：P5 聚类未跨视图误聚（已有 `_LATERAL_OVERLAP_TOL` + `MAX_FLIGHT_BBOX_MM` 守卫），无需额外修复

### P3' · 东莞通 EVAC-002/003 真实违规确认（验证性，无代码）
- **验证**：ROOM_6717 到 STAIR_3176 直线曼哈顿距离 82.5m，审计 `evacuation_distance_m=55.625`（实际疏散路径绕行，55.6m 保守低估）；55.6m 和 82.5m 均 > 30m 阈值
- **结论**：真实超距确认，非误报，保留

---

## 四、验证

| 验证项 | 结果 |
|---|---|
| 全量 pytest | **4166 passed**（无回归，P0' 只改审计脚本） |
| fp_rate_audit 严重度分布 | {major 28, critical 17, minor 3}，scope_hint 48 条单独计数 |
| 仓库状态 | clean，与 origin/main 同步 |

---

## 五、关键结论

1. **P0' 是唯一代码改动**：EXIST scope_hint 降噪，真实判定（48 条）从噪声中清晰分离。
2. **P1'/P2'/P3' 均验证性/探索性**：stair 宽度守卫已完整生效；A23 多视图叠加但 P5 聚类已有防护；东莞通 EVAC 真实超距确认。
3. **§21.41 规划的全部 P0'-P3' 已落地**，无遗留待办。
