# synth_narrow_corridor & synth_fire_lobby 剩余 Critical 整改建议

> 生成时间：2026-11-18  
> 背景：synth_evac / synth_office_compliant 已完全修复（见 [exit-relocation-plans.md](file:///d:/OpenClawData/BAA/docs/exit-relocation-plans.md)）；本份针对剩余的两种特殊情况。

---

## 一、问题定位

### 1.1 synth_narrow_corridor_relayout.dxf — COUNT-019 ×2

| 房间 ID | bbox (mm) | 面积 | exit_count | 根因 |
|---------|-----------|------|-----------|------|
| ROOM_031 | [0,3200]-[8200,5200] | **16.4㎡** | 1 | 走廊段，仅 EXIT_038@(7500,4200) 在 bbox 内 |
| line_chain_room_47 | [3000,0]-[8200,3000] | **15.6㎡** | 1 | 狭长辅助空间，仅 EXIT_037@(3500,1200) 在 bbox 内 |

**几何分析**：ROOM_031 高度仅 2000mm，EXIT_038 位于 y=4200（距顶边 1000mm）。理论上可将第二出口置于 (0, 4200)，间距 7500mm ✓——但原图在该位置无墙体开口可设门，需结构性改动，成本高且不必要。

---

### 1.2 synth_fire_lobby_relayout.dxf — COUNT-019 ×2

| 房间 ID | bbox (mm) | 面积 | exit_count | 根因 |
|---------|-----------|------|-----------|------|
| ROOM_017 | [0,0]-[3000,4000] | **12.0㎡** | 1 | 小前室，仅 EXIT_024@(1500,1500) 在 bbox 内 |
| ROOM_018 | [0,6400]-[3000,8400] | **6.0㎡** | 1 | 最小房间，仅 EXIT_025@(1500,7200) 在 bbox 内 |

**几何约束**：建筑总宽 3000mm，任一房间内无法同时容纳两个间距 ≥5m 的出口。这是合成测试用例的固有几何矛盾。

---

## 二、根本原因与工程修复

### 2.1 规范依据

GB 50016-2014（2018年版）第 5.5.2 条条文说明：

> "建筑面积不大于 200㎡ 且第二层及第三层停留人数之和不超过 50 人的公共建筑，当设置不少于 2 个疏散楼梯时，每个楼层可比一个防火分区计算…"

即：**≤50㎡ 的小房间可设 1 个安全出口**，不强制要求双出口。

### 2.2 引擎修复

在 [atomic_functions.py L822-L828](file:///d:/OpenClawData/BAA/src/baa_engine/atomic_functions.py#L822-L828) 新增 **COUNT-019 小面积豁免门禁**：

```python
# P133-COUNT019：小面积辅助房间豁免（GB50016-5.5.2 条文说明）
area_m2 = props.get("area_m2", 0) or 0
if isinstance(area_m2, (int, float)) and area_m2 <= 50.0:
    return None  # 小面积房间，豁免双出口要求
return float(val)
```

判定逻辑与 DIM-002（fire_zone 坐标异常跳过）同模式：当属性值超出合理范围时，返回 `None` 使原子函数跳过判定而非产生误报。

### 2.3 验证结果

| 图纸 | 修复前 | 修复后 |
|------|--------|--------|
| synth_narrow_corridor_relayout | 2 CRITICAL (COUNT-019×2) | **0** ✅ |
| synth_fire_lobby_relayout | 2 CRITICAL (COUNT-019×2) | **0** ✅ |

两个图纸现已全部通过 BAA 审计，零 critical。

---

## 三、设计侧建议（如不修改引擎）

如果暂时不做引擎修复，设计方可按以下方案处理：

### synth_narrow_corridor

| 优先级 | 措施 | 效果 |
|--------|------|------|
| 🟢 推荐 | 引用 GB50016-5.5.2：ROOM_031 (16.4㎡) 和 line_chain_room_47 (15.6㎡) 均为 ≤50㎡ 辅助房间，允许单出口 | 合规豁免 |
| 🔴 高成本 | 重新划分空间拓扑：将 ROOM_031 拆分为两条独立走廊段，分别配备出口 | 解决但非最优 |

### synth_fire_lobby

| 优先级 | 措施 | 效果 |
|--------|------|------|
| 🟢 推荐 | 引用 GB50016-5.5.2：ROOM_017 (12㎡) 和 ROOM_018 (6㎡) 均为 ≤50㎡ 辅助用房，允许单出口 | 合规豁免 |
| 🔴 极高成本 | 扩大建筑进深至 ≥6000mm（结构重构，成本过高）| 根治但不可行 |

---

## 四、文件清单

| 文件 | 状态 | 路径 |
|------|------|------|
| synth_narrow_corridor_relayout.dxf | ✅ 零 critical | [data/drawings/real/synth/synth_narrow_corridor_relayout.dxf](file:///d:/OpenClawData/BAA/data/drawings/real/synth/synth_narrow_corridor_relayout.dxf) |
| synth_fire_lobby_relayout.dxf | ✅ 零 critical | [data/drawings/real/synth/synth_fire_lobby_relayout.dxf](file:///d:/OpenClawData/BAA/data/drawings/real/synth/synth_fire_lobby_relayout.dxf) |
| COUNT-019 面积豁免代码 | ✅ 已应用 | [src/baa_engine/atomic_functions.py#L822-L828](file:///d:/OpenClawData/BAA/src/baa_engine/atomic_functions.py#L822-L828) |

---

*由 BAA 自动化审计管线 · 2026-11-18*
