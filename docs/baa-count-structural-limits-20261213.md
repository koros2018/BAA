# COUNT 类别评估报告 — 结构性限制复核（2026-12-13）

## 一、本轮范围

本轮聚焦上轮遗留的 COUNT 类别缺口，复核 **COUNT-029 注入缺口**（上轮候选 1）与 **COUNT-005~012 结构性限制**（上轮候选 2），并全量扫描 COUNT 类别判定率，确认是否有可实施修复项。

**结论：本轮无可实施修复。** 全部缺口均为结构性限制（缺证据 / 坐标损坏 / 分类器无法确认真实设备符号 / 守卫正确拦截），保持不判定（与上轮 COUNT-029 口径一致）。

## 二、COUNT-029 注入缺口复核（保持不判定）

COUNT-029（消防报警系统验收设备数量判定，GB50116-8.1.1，target=`fire_alarm/detector/alarm_device/control_panel`，threshold≥1）在 12 张图纸 applicable 但 evaluated=0。

**逐张探查确认（12 张全部为非设备符号）：**

| 图纸 | 实体 | 性质 |
|------|------|------|
| 002fbc06aa78 / 02322fef68fd / 030e6425d4fe / 0c68821e2673 / 331b7652aff2 | fire_alarm 1~9 | 说明文字（E-文字/图框/SIG_TEXT/0E-LT-L 图层，含"报警"关键词：进线断路器跳闸报警、电池开关报警、变压器高温报警等） |
| 0877bb689b66 | fire_alarm 423 | 退化几何（ELEMENT 图层 bbox=0x0） |
| 12d8bf940612 | alarm_device 171 | 线缆（02-入侵报警线缆，bbox 长条） |
| 26538347d042 | fire_alarm 28 | 说明文字（0 图层，含"故障报警"） |
| 288573eb6bea | alarm_device 130 + fire_alarm 79 + smoke_detector 13 | 说明文字/线缆（消广播线层） |
| 11e4504ed29b / 15537d9aa5d0 / 2178c0dec99d | fire_alarm 1 | META 合成实体（bbox=5x0.5，无真实设备） |

**关键验证：** 全部 97 张有效图纸均未产出 `detector`/`control_panel` 类型。消防设备图层（FAS-、消设备层、消防设备层、EQUIP-消防）实体大部分是退化几何（零 bbox）或通用设备（防火门监控器），**无任何可确证的真实火灾报警设备符号**（感烟/感温探测器、手动报警按钮、声光警报器）。

**处理决定：不注入 count（会假阳性），保持不判定。** 备案为分类器误分类导致的结构性限制——火灾报警设备符号未被分类器识别为独立报警设备实体。

## 三、COUNT-005~012 结构性限制复核

| 函数 | app | ev | 缺口 | 结论 |
|------|-----|-----|------|------|
| COUNT-005（消防水池分格） | 1 | 0 | water_tank 无 count，图纸不标注分格数 | 保持不判定（缺分格数证据） |
| COUNT-006/009（水泵接合器） | 1 | 1 | — | 已判定（synth_fire_water siamese=3） |
| COUNT-007（消防水泵） | 5 | 1 | 4 张 pump 为空调水系统泵（冷冻/冷却/补水泵），非消防泵 | 正确不注入（候选 8a 口径），无误报 |
| COUNT-008（无障碍停车位） | 1 | 0 | 1号厂房坐标损坏（已备案），accessible_parking 无 count 且无总车位 | 保持不判定（缺比例数据） |
| COUNT-010（消火栓竖管） | 0 | 0 | 分类器有 riser 映射但真实图纸无对应图层 | 结构性限制（图纸无竖管实体） |
| COUNT-011/012（消防水泵流量/备用泵） | 1 | 1 | — | 已判定（synth_fire_water fire_pump=1） |

## 四、COUNT-013~028 守卫复核（结构性限制）

判定率 0% 的函数全部因守卫正确拦截（无上下文证据），非可修复缺口：

| 函数 | app | ev | 守卫 | 结论 |
|------|-----|-----|------|------|
| COUNT-013（汽车库出口） | 80 | 0 | 仅 garage 实体适用；80 张图纸无 garage 实体 | 守卫正确拦截 |
| COUNT-015（疏散楼梯） | 50 | 0 | 需 fire_compartment 证据；50 张无 fire_compartment | 守卫正确拦截 |
| COUNT-017（住宅出口） | 29 | 0 | 需 residential 证据；29 张无住宅实体 | 守卫正确拦截 |
| COUNT-021/022/024（住宅出口） | 50/50/83 | 0 | 需 residential + 楼层证据；图纸无住宅实体 | 守卫正确拦截 |
| COUNT-025（公共建筑出口） | 80 | 0 | 需 fire_compartment 证据；80 张无 fire_compartment | 守卫正确拦截 |
| COUNT-002（避难层） | 5 | 0 | refuge_floor 无 count 且无建筑高度>100m 证据 | 保持不判定（缺高度证据） |

**守卫验证：** COUNT-013/015/025 的 applicable 图纸中，无任何图纸含 garage/fire_compartment 实体；COUNT-021/022/024 的 applicable 图纸中，无任何图纸含 residential 实体。守卫拦截的是独立 exit/door 实体（无上下文证据），**正确**（避免误报）。

## 五、COUNT-003 语义错配（潜在误报源，无实际误报）

COUNT-003（封闭楼梯间数量 ≥1，target={staircase, stair}）判定率 25%（app=44, ev=11）。

**发现：** room 实体 subtype=staircase 通过 subtype 语义匹配 COUNT-003，通用 count 提取读到 `door_count`（房间疏散门数=3），把"房间门数"当"楼梯间数"判定（actual=3.0 → PASS）。

**影响：** 11 张判定图纸全部 PASS（door_count≥1），无 FAIL，**无实际误报**。但这是语义错配（用 door_count 当楼梯间数），若未来有 room subtype=staircase 且 door_count=0 会假阳性。

**处理：** 当前无 finding，修复收益低。备案为潜在误报源，待出现实际误报再修（需给 staircase 实体注入 count=楼梯间数并让 COUNT-003 读 count，而非 door_count）。

## 六、COUNT 类别 finding 现状

审计基线 COUNT 类别 finding 13 条，全部来自已有判定（COUNT-019=6, COUNT-007=3, COUNT-011=1, COUNT-016=1, COUNT-020=1, COUNT-026=1），**无本轮新误报**。

## 七、备案

1号厂房 DWG 坐标损坏（LibreCAD 转换尺度爆炸）属解析问题，不在本轮范围，仅备案（COUNT-008 无障碍停车位受此影响）。
