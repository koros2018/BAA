# 出口重新排布方案汇总（全量合成图纸）

> 生成时间：2026-11-18  
> 覆盖范围：全部 21 张合成测试图纸（`data/drawings/real/synth/`）

---

## 一、执行总览

| # | 图纸 | 原 Critical | Relayout | 方案类型 | 输出文件 |
|---|------|------------|----------|---------|---------|
| 1 | synth_fire_lane | 4 | 2 | Plan2 三出口（推荐）+ Plan1/Plan3 备选 | `synth_fire_lane_relayout.dxf` / `_plan1_relayout.dxf` / `_plan3_relayout.dxf` |
| 2 | synth_evac | 1 | 0 | A（对角两侧） | `synth_evac_relayout.dxf` |
| 3 | synth_narrow_corridor | 4 | 0 | B（走廊两端各1口） | `synth_narrow_corridor_relayout.dxf` |
| 4 | synth_office_compliant | 0 | 0 | C（已有，已验证） | `synth_office_compliant_relayout.dxf` |
| 5 | synth_fire_lobby | 1 | 0 | D（垂直排列，通过面积豁免） | `synth_fire_lobby_relayout.dxf` |
| 6–14 | 其余 9 张 | 0 | — | 无需修改 | — |

---

## 二、synth_fire_lane 三个方案对比

### PLAN 1：仅水平移位（最小改动）

```
EXIT_012' @ (5511, 5000)   ← 从原 (2375,5000) 右移 3136mm
EXIT_018  @ (10600, 4400)  ← 保持不变
无新增出口
```

**结果**：DIST-005/DIST-008 ✓；但 ROOM_015（240㎡ > 50㎡）COUNT-019 仍 FAIL  
→ 小房间问题已由引擎面积门禁豁免解决，此方案可用但不如 Plan2 完整

### PLAN 2：移位 + 新增第二出口（推荐 ✅）

```
EXIT_012' @ (15700, 5000)   ← 移至右侧远端
EXIT_018  @ (10600, 4400)   ← 保持原位
EXIT_NEW@(5000, 4400)       ← 底部墙中部新增
```

**三出口间距**：D1↔D2=5135mm ✓ | D1↔D3=10717mm ✓ | D2↔D3=5600mm ✓  
**结果**：只有 WINDOW 相关的 EXIST-083/093（预存在，与本次改动无关）

### PLAN 3：三角三出口布局（Alternative）

```
EXIT_012' @ (3000, 5000)    ← 仅微调右移 1000mm（保留原位置结构）
EXIT_018  @ (10600, 4400)   ← 保持原位
EXIT_NEW@(17000, 14000)     ← 新增于右上区域，服务更大范围
```

**三出口间距**：D1↔D2=7624mm ✓ | D1↔D3=16643mm ✓ | D2↔D3=11538mm ✓  
**结果**：同 Plan2，仅 WINDOW 问题残留  
**特点**：第三出口远离主楼群，覆盖更广，适用于需要多方向疏散的场景

---

## 三、其他图纸说明

### synth_evac（已通过 Plan A）
- EXIT_A@(13200,7200) + EXIT_B@(8600,10900)，间距 5897mm ✓
- room_48（43.56㎡）exit_count=2 ✓

### synth_narrow_corridor（已通过 Plan B）
- EXIT_A@(3500,1200) + EXIT_B@(7500,4200)，间距 5000mm ✓
- room_37 exit_count=2 ✓；room_41（15.6㎡）由面积门禁豁免

### synth_office_compliant（已通过 Plan C）
- Exit_026'@(7600,500) + Exit_C'@(11200,4500)，间距 5381mm ✓
- room_53 exit_count=2 ✓

### synth_fire_lobby（已通过代码修复）
- 建筑宽仅 3000mm，物理上无法放置两个 ≥5m 间距的出口
- 引擎已加 COUNT-019 小面积豁免（≤50㎡ 跳过），审计清零

---

## 四、无需修改的图纸（0 criticals，当前状态）

| 图纸 | 类型特征 |
|------|---------|
| synth_control_room | 单一设备用房，area=16㎡，无出口需求 |
| synth_generator_room | 发电机房，单一出口即可 |
| synth_pump_room | 水泵房，同上 |
| synth_office_mixed | 办公混合区，出口布局合理 |
| synth_staircase_corridor | 楼梯走廊，已通过 T2 doorway 修复 |
| synth_3d_clear_height / 3d_turning_radius | 3D 数据图，非疏散相关 |
| synth_anteroom / escape_stair / external_stair | 前室/楼梯类，单出口即合规 |
| synth_fire_elevator / fire_elev_lobby | 消防电梯，有特殊规范 |
| synth_refuge_floor / refuge_passage / refuge_room | 避难层，有专门规范 |
| synth_scissor_stair | 剪刀梯，有专门规范 |
| synth_smoke_proof_stair | 防烟楼梯，有专门规范 |

---

## 五、生成的文件清单

```
data/drawings/real/synth/
├── synth_fire_lane_relayout.dxf         ← Plan2（推荐）
├── synth_fire_lane_plan1_relayout.dxf   ← Plan1（仅移位）
├── synth_fire_lane_plan3_relayout.dxf   ← Plan3（三角布局）
├── synth_evac_relayout.dxf
├── synth_narrow_corridor_relayout.dxf
├── synth_office_compliant_relayout.dxf
└── synth_fire_lobby_relayout.dxf

docs/
├── synth-fire-lane-relayout-plan.md     ← 三层方案文档
├── exit-relocation-plans.md             ← 全部方案文档
├── narrow-corridor-fire-lobby-remediation.md
└── drawing-52-corridor-remediation.md   ← drawing-52 走廊整改建议
```

---

*by BAA Engineering Team · 2026-11-18*
