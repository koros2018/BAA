# BAA 本轮修复变更摘要（P0–P5 + 基线报告）

> 生成时间：2026-11-30 ｜ HEAD `3a0f60f`
> 变更范围：`d084229`（P0）→ `3a0f60f`（基线报告），6 个 commit
> 审计基线：[docs/audit-baseline-p0-p5-20261130.md](file:///d:/OpenClawData/BAA/docs/audit-baseline-p0-p5-20261130.md)

---

## 一、变更概览

| 项 | 值 |
|---|---|
| commit 数 | 6 |
| 变更文件 | 9 |
| 新增行 | 703 |
| 删除行 | 6 |
| 新增测试 | 13（pytest 4153 → 4166 passed） |

**commit 列表**：

| commit | 类型 | 摘要 |
|---|---|---|
| `d084229` | fix | P5 stair bbox 紧凑性守卫（P0） |
| `7a2e2df` | feat | P1 corridor/door 贴边出口推断 |
| `7bd6328` | fix | P2 明细报告剔除同指纹重复样本 |
| `af1278d` | fix | P3 EVAC-001 sealed 小房间降级 |
| `d860bb8` | fix | P5 stair 图层+坐标双守卫 |
| `3a0f60f` | docs | P0–P5 落地后审计基线报告 |

---

## 二、审计基线变化

| 指标 | 启动前 | 当前 | 变化 |
|---|---|---|---|
| findings 去重后 | 100 | **96** | -4 |
| critical | 22 | **17** | -5 |
| major | 28 | **28** | 0 |
| minor | 2 | **3** | +1 |
| low | 48 | **48** | 0 |
| DIM-001 | 13 | **12** | -1 |
| pytest | 4153 passed | **4166 passed** | +13 |

---

## 三、逐项变更明细

### P0 · stair bbox 紧凑性守卫（`d084229`）
- **文件**：`src/baa_engine/semantic_analyzer/stair_cluster.py`
- **改动**：`MAX_FLIGHT_BBOX_MM=10000` 紧凑性守卫（bbox 最大边超限拒簇）
- **问题**：A23 P5_STAIR_007348 的 12 条踏步中点横跨 22m，被误判为单跑楼梯
- **效果**：A23 P5_STAIR 10→9；findings 100→97、critical 22→19
- **测试**：`test_over_wide_cluster_bbox_guarded`

### P1 · corridor/door 贴边出口推断（`7a2e2df`）
- **文件**：`src/baa_engine/semantic_analyzer/main.py`（`_inject_implicit_exits`，Step 3.9）
- **改动**：door/doorway/corridor 贴图纸有效边界（<1000mm）且 door 连接空间实体 → 标 `_implicit_exit`
- **问题**：纯 2D CAD 无 BIM 出口标识时，EVAC BFS 只能靠 stair 当 implicit exit，stair 与 room 无空间关系时走不到
- **效果**：47 张图纸标记 92 个 implicit_exit（东莞通 11、baa-file-0d13db2f5098 等 3）；findings 97 不变（保守增强）
- **测试**：`test_p1_implicit_exit.py`（7 用例）

### P2 · 明细报告剔除同指纹重复样本（`7bd6328`）
- **文件**：`scripts/fp_rate_audit.py`（P2-8）
- **改动**：明细报告写入剔除 `_dedup_fingerprint` 样本
- **问题**：`baa-file-5840029dbcb8` 与 `b042e240337a` 内容相同（`content_fingerprint=d5ec4d919da67fc9`），明细报告 JSON 仍计两份
- **效果**：明细报告 100→96 条；findings 97 不变（汇总本已去重）

### P3 · EVAC-001 sealed_no_opening 小房间降级（`af1278d`）
- **文件**：`src/baa_engine/atomic_functions.py`（L666-693）
- **改动**：EVAC-001 + sealed_no_opening + 0<area<5m² → severity CRITICAL→MINOR
- **问题**：设备间/管井/风井类封闭小房间（<5m²）被误报疏散严重违规
- **效果**：critical 19→18、minor 2→3（ROOM_060 4.74m² 降级）；findings 97 不变
- **测试**：`test_evacuation_connectivity.py`（3 用例）

### P5 · stair 图层 + 坐标合理性双守卫（`d860bb8`）
- **文件**：`src/baa_engine/semantic_analyzer/stair_cluster.py`
- **改动**：图层守卫（拒绝 DIM/ANNO/SYMBOL 等非建筑层）+ 坐标守卫（簇中心落在主体图元有效范围外则拒）
- **问题**：A23 P5_STAIR_007349（x=37, y=-2595）L=1442 未超 10m 阈值，但 5 条线全在 `layer=PUB_DIM`（尺寸标注层）
- **效果**：A23 9→8 簇；findings 97→96、critical 18→17、DIM-001 13→12
- **测试**：`test_p5_stair_cluster.py`（2 用例）

### 基线报告（`3a0f60f`）
- **文件**：`docs/audit-baseline-p0-p5-20261130.md`
- **内容**：样本构成（55 张有效图纸）、规则可达性（适用 294/422=69.7%）、findings 严重度分布、P0–P5 落地明细、验证、后续待办

---

## 四、验证

| 验证项 | 结果 |
|---|---|
| 全量 pytest | **4166 passed**（基线 4153 + 13），无回归 |
| fp_rate_audit 去重后 | **96 findings**（critical 17 / major 28 / minor 3 / low 48） |
| 明细报告 JSON | 96 条（剔除 4 个 `_dedup_fingerprint` 重复样本） |
| 仓库状态 | clean，与 origin/main 同步 |

---

## 五、关键修复点

1. **A23 假楼梯消除**（P0 + P5）：两处假楼梯（007348 超宽、007349 标注层）被拒，DIM-001 13→12。
2. **EVAC 无出口房间缓解**（P1 + P3）：贴边出口推断 + 小房间降级，455/1246 张无 exit 图纸的 room 获得出口证据。
3. **明细报告口径统一**（P2）：同指纹重复样本不再放大 finding 计数。
