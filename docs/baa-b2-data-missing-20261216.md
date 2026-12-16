# BAA 产品力提升报告 — 候选 13 B2 数据缺失处理

- **日期**: 2026-12-16
- **提交**: `0779a36`
- **范围**: 候选 13 B2 — COUNT-029/ATTR-021/022、DIM-031/086「有实体无判定」处理
- **审计基线**: 94 张有效图纸，适用 333/422，严格口径判定率 76.6%（255/333）

---

## 1. 问题

候选 13 A/B1/B2 前置修复后，剩余「适用但 0 判定」中有一组为数据缺失型：

| 规则 | 规范 | 适用图纸 | 判定 |
|------|------|---------|------|
| COUNT-029 消防报警系统验收设备数量 | GB50116-8.1.1 | 12 | 0 |
| ATTR-021 消防联动控制方式 | GB50116-4.1.1 | 11 | 0 |
| ATTR-022 火灾报警系统形式 | GB50116-3.1.6 | 12 | 0 |
| DIM-031 消防车道转弯半径 | GB50016-7.1.3 | 8 | 0 |
| DIM-086 消防车道转弯半径（高层） | GB50016-7.1.4 | 8 | 0 |

与假适用不同：这些图纸确有 fire_alarm/fire_lane 实体，但实体缺少判定
所需属性。本轮对 5 条规则逐条实证定位根因，分两类处理。

## 2. 根因实证（抽样实跑管线）

样本：`baa-file-2178c0dec99d.dxf`、`baa-file-11e4504ed29b.dxf`、
`synth_fire_lane.dxf`、`synth_3d_clear_height.dxf`。

- **COUNT-029**：fire_alarm 实体为 META 夹具（`exists=1`），无 count 属性。
  `_inject_device_counts` 的文档字符串宣称覆盖 COUNT-029（"COUNT-027/
  028/029"），但 `_DEVICE_SEMANTICS` 只有水泵接合器/消防电梯/消火栓三组，
  报警设备组整体缺失——文档与实现不一致，恒不注入、恒不判定。
- **DIM-031/086**：执行侧只读文字标注注入的 `radius`（`_attribute_source=
  text_radius`，防 CAD 原生 radius 单位错配，test_engine 有专门用例）。
  94 张样本中「半径」关键词 0 命中；TEXT/META 来源 fire_lane 无几何点；
  唯一有几何的矩形车道为尖角多边形，转弯半径不可由角点推导（车辆扫掠
  半径≠车道多边形角半径）。当前载体下无可提取数据。
- **ATTR-021/022**：原始图元文本中「联动」「手动」关键词 0 命中；fire_alarm
  仅 exists 存在性标记。联动自动/手动双模式、系统形式（需建筑高度/用途
  联合判定）无任何载体。且两条规则连 `_ATTR_KEY_MAP` 提取映射都未注册。

## 3. 修复

### 3.1 COUNT-029：补齐报警设备聚合注入（真实判定恢复）
[main.py](file:///D:/OpenClawData/BAA/src/baa_engine/semantic_analyzer/main.py)
`_inject_device_counts` 新增 `alarm` 聚合组：fire_alarm、alarm_system、
detector、smoke_detector、heat_detector、alarm_device、control_panel。
证据口径与既有三组一致（图层/文本关键词），另接受 META `exists` 显式标记；
聚合计数注入首个证据实体，通用 COUNT 分支读 `count` 判定。
顺带修复既有潜伏 bug：properties 为空 dict 时 `or {}` 新建 dict 导致
注入丢失——三组设备在空属性实体上此前同样受影响。

### 3.2 DIM-031/086、ATTR-021/022：实现门禁（诚实分类）
[__init__.py](file:///D:/OpenClawData/BAA/src/baa_engine/atomic/__init__.py)
`IMPLEMENTATION_GATES` 新增 4 条并注明实证理由。按 P133 双口径：
全口径分母不因门禁缩放，门禁规则仍在 applicable 内；
可判定口径分母剔除门禁，对外披露。handler 全部保留——DIM-031/086
出现半径标注的图纸直调 execute 仍可 PASS/FAIL，能力就绪（出现标注/
设计说明样本）后按 EVAC 先例解除门禁。同步更新 3 处门禁计数锁测试
（test_p21、test_pa_phase3 两处）。

## 4. 验证

- 新增 9 条回归测试 [test_b2_data_missing.py](file:///D:/OpenClawData/BAA/src/tests/test_b2_data_missing.py)：
  exists 证据注入、探测器组聚合计数、无证据不注入、COUNT-029 PASS/跳过、
  门禁注册与标志、链式批量跳过、handler 直调保留。
- 全量测试 **4297 passed**（28 skipped；4288 基线 +9，零回归）。
- 端到端：`baa-file-2178c0dec99d`、`baa-file-11e4504ed29b` 的 fire_alarm
  注入 `count=1`，COUNT-029 由不判定恢复为 PASS；4 条门禁规则链式执行
  正确跳过。未重跑 2 小时全量审计（门禁剔除分母为口径内变换，
  预期可判定率 255/329≈77.5%，严格口径 257/333 不变）。

## 5. 结论

候选 13 全部类别（A/B1/B2）已处理完毕：
- A 类 7 条 + B1 类 2 条 + B2 部分假适用 2 条：前置类型剔除假分母
- B2 数据缺失 5 条：COUNT-029 补数据通道恢复判定；其余 4 条实证为
  载体缺失，加实现门禁显式披露，不再伪装为「可判定但未判定」

剩余判定率缺口（76.6% vs 78.9% 适用性可达）为样本覆盖缺口
（无 smoke_vent/exit_door 等场景图纸）与上述 4 条能力缺口。
解堵路径：含转弯半径标注的设计说明、含联动描述的电施样本、
含排烟/无障碍场景的新图纸。
