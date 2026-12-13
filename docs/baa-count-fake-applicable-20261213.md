# COUNT 类别评估报告 — 假适用分母修复 + COUNT-029 假适用备案（2026-12-13）

## 一、本轮范围

本轮聚焦 COUNT 类别（数量判定）的规则可达性缺口，实施**假适用分母修复**（floor/room 泛化标签剔除），并对 **COUNT-029 注入缺口**做假适用备案（不注入，保持不判定）。

**修复内容（已提交 91c4586）：**

1. **COUNT-001 假适用分母** — target 去 `"floor"`（仅 `fire_zone`）。floor 标签是楼层标注实体，永不携带 `exit_count`（安全出口计数），导致 26 张仅含 floor 的图纸被计入 applicable 分母但永不判定。

2. **COUNT-002 假适用分母** — target 去 `"floor"`（仅 `refuge_floor`）。同理，floor 标签不携带避难层语义。

3. **COUNT-004 假适用分母** — target 去 `"room"`（仅 `generator_room`/`oil_room`）。普通 room 不携带 `oil_tank_vol_m3`（储油量），69 张仅含 room 的图纸被计入分母但永不判定。

## 二、全量基线对比（修复前 → 修复后）

口径：`data/fp_rate_audit_report.json`（gitignored，不入库），97 张非skip有效图纸（1056 valid 中剔除 959 张结构/电气/暖通/非平面图），规则级 coverage 统计（每图每函数计一次）。

| 指标 | 修复前 | 修复后 | 变化 |
|------|--------|--------|------|
| COUNT 类别 applicable | 1177 | 1058 | **-119** |
| COUNT 类别 evaluated | 309 | 309 | 0 |
| COUNT 类别判定率 | 26.3% | 29.2% | **+2.9pp** |

**关键函数明细：**

| 函数 | applicable | evaluated | 说明 |
|------|-----------|-----------|------|
| COUNT-001 | 29 → **4** | 3 → 3 | floor 剔除，仅 4 张 fire_zone 图纸（1号厂房 + 3 张 META） |
| COUNT-002 | 30 → **5** | 0 → 0 | floor 剔除，仅 5 张 refuge_floor 图纸 |
| COUNT-004 | 73 → **4** | 2 → 2 | room 剔除，仅 4 张 generator_room/equipment_room 图纸 |
| COUNT-017 | 29 → 29 | 0 → 0 | 未变（floor 保留作住宅单元证据守卫） |
| COUNT-029 | 12 → 12 | 0 → 0 | 未变（假适用备案，见第四节） |
| 其余 COUNT 函数 | — | 不变 | 全部与修复前一致，无回归 |

**结论：** evaluated 完全不变（COUNT-001=3, COUNT-002=0, COUNT-004=2 全部保持），applicable 下降 119（假适用分母剔除），判定率 26.3% → 29.2%（+2.9pp）。无任何回归。

## 三、单测验证

- `src/tests/test_engine.py`：`test_count001_pass/fail` 改用 `fire_zone`（原用 floor）。
- `src/tests/test_ta4_atomic_recompute.py`：`test_count001_exit_count` 用 `fire_zone`，并新增 `floor` 类型不判定断言（floor 标签不携带出口计数）。

全量 `python -m pytest src/tests -q` = **4205 passed, 29 skipped**（无回归）。

## 四、COUNT-029 假适用备案（不注入）

COUNT-029（消防报警系统验收设备数量判定，GB50116-8.1.1，target=`fire_alarm/detector/alarm_device/control_panel`，threshold≥1）在 12 张图纸 applicable 但 evaluated=0。

**12 张图纸的报警实体全部是说明文字或退化几何，无真实火灾报警设备符号：**

| 图纸 | 实体类型 | 性质 |
|------|---------|------|
| baa-file-002fbc06aa78 / 02322fef68fd / 030e6425d4fe / 0c68821e2673 / 11e4504ed29b / 15537d9aa5d0 / 2178c0dec99d / 331b7652aff2 | fire_alarm 1~9 | 说明文字（DQBZ/PUB_TEXT/PUB_TITLE/设计说明/E-文字/SIG_TEXT/图框） |
| baa-file-0877bb689b66 | fire_alarm 423 | 线缆（H消报警总线/02-入侵报警线缆） |
| baa-file-12d8bf940612 | alarm_device 171 | 退化几何（ELEMENT INSERT bbox=0x0） |
| baa-file-26538347d042 | fire_alarm 28 | 说明文字 |
| baa-file-288573eb6bea | alarm_device 130 + fire_alarm 79 + smoke_detector 13 | 说明文字/退化几何 |

**处理决定：不注入 count（会假阳性），保持不判定。** 备案为分类器误分类导致的结构性限制——火灾报警设备符号（感烟/感温探测器、手动报警按钮、声光警报器）未被分类器识别为独立报警设备实体，而是混入文字/线缆/退化几何。修复需扩展分类器 `_DEVICE_SEMANTICS` 关键词组（下轮候选）。

## 五、下轮候选（未实施，待评估）

1. **COUNT-029 注入缺口** — `main.py` Step 1.8c2 `_DEVICE_SEMANTICS` 无报警设备语义（注释声称覆盖但实际缺失），补 fire_alarm/detector/alarm_device/control_panel 关键词组。预期 applicable 12 由 0→12 evaluated（阈值 ≥1）。**前提：** 需先验证分类器能区分真实报警设备符号与说明文字，避免假阳性。

2. **COUNT-005~012 结构性限制** — 这些函数（防火分区面积/疏散宽度等）applicable 极低（0~5 张），源于分类器未产出对应实体类型，属分类器覆盖缺口，非 COUNT 逻辑问题。

## 六、备案

1号厂房 DWG 坐标损坏（LibreCAD 转换尺度爆炸）属解析问题，不在本轮范围，仅备案。
