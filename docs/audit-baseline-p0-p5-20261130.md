# BAA 审计基线报告 — P0–P5 落地后（2026-11-30）

> 生成时间：2026-11-30 ｜ HEAD `d860bb8`（P5 stair 图层+坐标守卫落地）
> 数据来源：`data/fp_rate_audit_report.json`（`scripts/fp_rate_audit.py` 全量）
> 审计基线文档：[docs/baa-product-assessment-20261106.md](file:///d:/OpenClawData/BAA/docs/baa-product-assessment-20261106.md)

---

## 一、总体结论

**本轮 P0–P5 全部落地**，审计基线从 findings 100 / critical 22 降至 **findings 96 / critical 17**。核心是消除两类高置信误报：A23 假楼梯（P0 bbox 紧凑性 + P5 图层/坐标守卫）和 EVAC 无出口房间（P1 贴边出口推断 + P3 小房间降级），并统一明细报告口径（P2 去重）。

| 指标 | P0–P5 启动前 | 当前（HEAD `d860bb8`） | 变化 |
|---|---|---|---|
| findings 去重后 | 100 | **96** | -4 |
| critical | 22 | **17** | -5 |
| major | 28 | **28** | 0 |
| minor | 2 | **3** | +1 |
| low | 48 | **48** | 0 |
| DIM-001 | 13 | **12** | -1 |
| pytest | 4153 passed | **4166 passed** | +13 |

---

## 二、样本构成（55 张有效图纸）

| 类别 | 数量 | 说明 |
|---|---|---|
| 输入图纸总数 | 96 | DXF + DWG |
| 剔除无效/跳过 | 41 | empty_stub、结构/电气/暖通/立面等 |
| **有效图纸** | **55** | 含 Demo 模板、synth 合成、真实建筑图 |
| 总实体数 | 59,882 | — |

**有效图纸明细（findings>0）**：

| 图纸 | 实体 | findings | severity |
|---|---|---|---|
| A23云计算中心平面图20170321x.dwg | 8,573 | 32 | major 7 / critical 1 / low 24 |
| baa-file-e4a98405fd6c.dwg | 9,939 | 32 | low 32 |
| 东莞通-建筑-外部参照（不打印）.dxf | 10,138 | 20 | critical 2 / low 18 |
| 1号厂房平面图（替换：回复预算意见）.dwg | 9,360 | 13 | low 13 |
| villa-details.dxf | 8,420 | 12 | minor 2 / major 4 / low 6 |
| synth_fire_water.dxf | 12 | 10 | critical 8 / major 2 |
| synth_anteroom.dxf | 11 | 6 | major 6 |
| synth_fire_lobby_relayout.dxf | 19 | 6 | critical 6 |
| synth_staircase_corridor.dxf | 11 | 6 | major 6 |
| baa-file-5840029dbcb8.dwg | 8,952 | 4 | minor 1 / low 3 |
| plans-of-a-two-family-house.dxf | 353 | 3 | low 3 |
| multiple-stadion.dxf | 2,635 | 2 | low 2 |
| synth_control_room_violation.dxf | 4 | 2 | critical 1 / major 1 |
| synth_generator_room_violation.dxf | 4 | 1 | major 1 |
| synth_office_compliant_relayout.dxf | 37 | 1 | major 1 |

---

## 三、规则可达性

| 指标 | 数值 |
|---|---|
| 适用规则（别名归并） | 294 / 422 = 69.7% |
| 实际判定可达 | 216 / 294 = 73.5%（含全局上下文规则 3 条） |
| [严格口径] 实际判定 | 213 / 294 = 72.4% |
| [可判定口径] 实际判定 | 213 / 294 = 72.4% |
| [产品力口径] 适用性可达 | 69.7% |

---

## 四、findings 严重度分布（去重后）

| severity | 数量 | 主要来源 |
|---|---|---|
| low | 48 | A23 / baa-file-e4a98405fd6c / 东莞通 / 1号厂房 EXIST scope_hints |
| minor | 3 | villa-details DIM-033/034 阈值附近；baa-file-5840029dbcb8 ROOM_060 EVAC-001（P3 降级） |
| major | 28 | villa-details DIM-033/034；synth_anteroom / synth_staircase_corridor |
| critical | 17 | synth_fire_water 8 / synth_fire_lobby_relayout 6 / 东莞通 2 / A23 1 |
| **合计** | **96** | 去重后 |

**函数 FAIL 排行（去重后）**：

| func_id | 数量 |
|---|---|
| DIM-001 | 12 |
| DIM-034 | 4 |
| DIM-020 | 4 |
| DIM-025 | 4 |
| COUNT-007 | 3 |
| ACCESS-014 | 2 |
| DIM-033 | 2 |
| DIM-037 | 2 |
| EXIST-001/064/081/028/036/066 | 各 1 |
| AREA-004 | 1 |

---

## 五、P0–P5 落地明细

### P0 · stair bbox 紧凑性守卫（commit `d084229`）
- **问题**：A23 P5_STAIR_007348 的 12 条踏步中点横跨 22m，被误判为单跑楼梯
- **修复**：`stair_cluster.py` `MAX_FLIGHT_BBOX_MM=10000` 紧凑性守卫（bbox 最大边超限拒簇）
- **效果**：A23 P5_STAIR 10→9；findings 100→97、critical 22→19

### P1 · corridor/door 贴边出口推断（commit `7a2e2df`）
- **问题**：纯 2D CAD 无 BIM 出口标识时，EVAC BFS 只能靠 stair 当 implicit exit，stair 与 room 无空间关系时走不到
- **修复**：`main.py` `_inject_implicit_exits`（Step 3.9）——door/doorway/corridor 贴图纸有效边界（<1000mm）且 door 连接空间实体 → 标 `_implicit_exit`
- **效果**：47 张图纸标记 92 个 implicit_exit（东莞通 11、baa-file-0d13db2f5098 等 3）；findings 97 不变（保守增强）

### P2 · 明细报告剔除同指纹重复样本（commit `7bd6328`）
- **问题**：`baa-file-5840029dbcb8` 与 `b042e240337a` 内容相同（`content_fingerprint=d5ec4d919da67fc9`），明细报告 JSON 仍计两份
- **修复**：`fp_rate_audit.py` P2-8——明细报告写入剔除 `_dedup_fingerprint` 样本
- **效果**：明细报告 100→96 条；findings 97 不变（汇总本已去重）

### P3 · EVAC-001 sealed_no_opening 小房间降级（commit `af1278d`）
- **问题**：设备间/管井/风井类封闭小房间（<5m²）被误报疏散严重违规
- **修复**：`atomic_functions.py` L666-693——EVAC-001 + sealed_no_opening + 0<area<5m² → severity CRITICAL→MINOR
- **效果**：critical 19→18、minor 2→3（ROOM_060 4.74m² 降级）；findings 97 不变

### P5 · stair 图层 + 坐标合理性双守卫（commit `d860bb8`）
- **问题**：A23 P5_STAIR_007349（x=37, y=-2595）L=1442 未超 10m 阈值，但 5 条线全在 `layer=PUB_DIM`（尺寸标注层）
- **修复**：`stair_cluster.py`——图层守卫（拒绝 DIM/ANNO/SYMBOL 等非建筑层）+ 坐标守卫（簇中心落在主体图元有效范围外则拒）
- **效果**：A23 9→8 簇；findings 97→96、critical 18→17、DIM-001 13→12

---

## 六、验证

| 验证项 | 结果 |
|---|---|
| 全量 pytest | **4166 passed**（基线 4153 + 13 新增），无回归 |
| fp_rate_audit 去重后 | **96 findings**（critical 17 / major 28 / minor 3 / low 48） |
| 明细报告 JSON | 96 条（剔除 4 个 `_dedup_fingerprint` 重复样本） |
| 仓库状态 | clean，与 origin/main 同步 |

---

## 七、后续待办

§21.36.3 规划的 P0–P3 + 007349 守卫**已全部落地**。剩余为**新识别**的改进方向（非本轮规划）：

1. **A23 多楼层/多视图叠加**：A23 有效范围 x 跨度 50M mm（50km）、y 跨度 33M mm，含多个楼层/视图叠加。P5 坐标守卫已用"主体图元"缓解，但多模态分布仍是识别挑战。
2. **baa-file-e4a98405fd6c.dwg 32 条 low**：全部为 EXIST scope_hints（low 置信度），需人工复核是否真为缺失构件。
3. **东莞通 2 条 critical**：EVAC-002+003 ROOM_6717（合并详情），需确认疏散距离判定口径。
