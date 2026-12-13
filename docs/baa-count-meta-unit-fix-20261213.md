# COUNT 类别评估报告 — META 分区单位门禁修正（2026-12-13）

## 一、本轮范围

本轮聚焦 COUNT 类别（数量判定）的规则可达性缺口，先行收口上轮 META 分区单位修复，并完成全量基线验证与提交。

**修复内容（已提交 e0183b1）：**

1. **META 分区单位门禁修正** — `_inject_zone_exit_counts` 的作用域门禁（25㎡）原按单一 mm² 口径判断，而 META 合成实体的 bbox 为米制（`meta.py` 按文本 `w:32.70` 建模），导致数百 m² 的真实分区被误杀，COUNT-001 在 META 图纸上恒不判定。改为单位感知：mm² ≥ 25e6 **或** META 层且面积 ≥ 25㎡ 且边长 < 1000 时通过门禁。

2. **META 面积归一修正** — `_normalize_area_units` 对 META 层直接以 `area_m2 = round(area, 2)` 落盘，避免比值法 `area/(bw*bh)≈1` 与 mm 口径不可区分时误走 `/1e6` 把 area_m2 写成 0。

3. **COUNT-017 住宅证据守卫** — 与 COUNT-021 同口径，无住宅语境证据（occupancy=residential 等）的 fire_zone/floor 不判定，避免非住宅建筑的安全出口数被误判为住宅单元出口不足。

## 二、全量基线对比（修复前 → 修复后）

口径：`data/fp_rate_audit_report.json`（gitignored，不入库），1056 张 valid 图纸，规则级 coverage 统计（每图每函数计一次）。

| 指标 | 修复前 | 修复后 | 变化 |
|------|--------|--------|------|
| COUNT 类别 applicable | 1177 | 1177 | 0 |
| COUNT 类别 evaluated | 306 | 309 | **+3** |
| COUNT 类别判定率 | 26.0% | 26.3% | +0.3pp |

**关键函数明细：**

| 函数 | applicable | evaluated | 说明 |
|------|-----------|-----------|------|
| COUNT-001 | 29 | 0 → **3** | META 修复生效，3 张 META 图纸恢复判定 |
| COUNT-017 | 29 | 0 | 守卫生效，无住宅证据不判定（无回归） |
| 其余 COUNT 函数 | — | 不变 | 全部与修复前一致，无回归 |

**结论：** evaluated 增加 3 全部来自 COUNT-001（META 分区），其余 28 个 COUNT 函数 evaluated 完全不变，无回归。判定率 26.0% → 26.3%。

## 三、单测验证

`src/tests/test_a_bucket_attributes.py` 新增 4 项：

- `test_meta_zone_exit_count_meters` — META 米制分区（32.7×20.3m，663.81㎡）通过作用域门禁
- `test_meta_small_zone_not_a_scope` — META 小分区（4㎡）不作为作用域
- `test_normalize_meta_area_units` — META 层 area_m2 直接落盘
- `test_count017_requires_residential_evidence` — 无住宅证据不判定

单测文件 19 passed；全量 `python -m pytest src/tests -q` = **4205 passed, 29 skipped**（基线 4201 + 4）。

目标图纸验证（`data/files/baa-file-11e4504ed29b/15537d9aa5d0/2178c0dec99d.dxf`）：fire_zone exit_count=2、COUNT-001=PASS、COUNT-017=None。

## 四、下轮候选（未实施，待评估）

1. **COUNT-029 注入缺口** — `main.py` Step 1.8c2 `_DEVICE_SEMANTICS` 无报警设备语义（注释声称覆盖但实际缺失），补 fire_alarm/detector/alarm_device/control_panel 关键词组。预期 applicable 12 由 0→12 evaluated（阈值 ≥1）。

2. **假适用分母** — `count_functions.py` COUNT-004 target 去 "room"（仅 generator_room/oil_room）；COUNT-001/002 target 去 "floor"（floor 标签永不携带出口计数）。改后重跑单测+基线对比，evaluated 不得下降。

## 五、备案

1号厂房 DWG 坐标损坏（LibreCAD 转换尺度爆炸）属解析问题，不在本轮范围，仅备案。
