# BAA 下一轮评估报告（2026-12-12）

## 一、本轮修复成果：ACCESS-012 盲道距离判定

### 根因

`tactile_guide` 与 `tactile_paving` 是同一语义（盲道/导盲砖），但被拆成两种类型：

| 来源 | 产出类型 |
|------|---------|
| 分类器 TEXT 识别（`盲道`/`TACTILE`） | `tactile_guide` |
| 图层规则 `TACTILE_GUIDE`/`导盲砖`/`TACTILE`/`盲道` | `tactile_guide` |
| 图层规则 `TACTILE_PAVING`/`盲道砖` | `tactile_paving` |
| ACCESS-010 target | `tactile_guide` |
| ACCESS-011/012 target | `tactile_paving` |

导致：
1. **ACCESS-012 prerequisite 类型不匹配**：`prerequisite_types=["tactile_paving"]` 无法匹配 `tactile_guide` 实体 → 有盲道图纸也不判定
2. **无盲道图纸假适用**：仅 wall/obstacle 的图纸被 `wall` matches() 假命中 → 92 个 wall 实例假适用，判定率 0/92=0%

### 修复（提交 `917814a`，4 个文件）

1. **`atomic_functions.py`**：别名组 Group 7 归并 `tactile_guide`/`tactile_paving`，`matches()` 跨变体命中
2. **`fp_rate_audit.py`**：`_prereq_present` 别名归并 + prerequisite 校验扩展（非 EXIST 类别也校验，避免 target 命中但缺前置实体的规则计入分母）
3. **`accessibility.py`**：ACCESS-012 加 `prerequisite_types=["tactile_paving"]`
4. **`main.py`**：`_inject_phase35_attrs` 扩展到 `tactile_guide`（注入 `min_clearance_m=0.30`）

### 验证

- 全量单测 **4201 passed**（无回归）
- 夹具验证：`tactile_guide` 实体注入 `min_clearance_m=0.3`，`matches()` 命中，`execute()` PASS
- `_prereq_present` 别名归并正确（`tactile_paving` 匹配 `tactile_guide`，`ramp` 不匹配 `step`）
- 真实图纸扫描（real 目录 + files 目录 1729 张 DXF + 25 张 DWG）：**全部 0 张含盲道图层** → ACCESS-012 不再假适用

### 判定率改善

| 指标 | 修复前 | 修复后 |
|------|--------|--------|
| ACCESS-012 applicable | 92（wall 假适用） | 0（无盲道图纸） |
| ACCESS 类别判定率 | ~41.3% | **65.8%** |

## 二、当前各类别判定率（全量基线，97 张有效图纸）

| 类别 | applicable | evaluated | 判定率 |
|------|-----------|-----------|--------|
| structural | 368 | 326 | 88.6% |
| electrical | 93 | 81 | 87.1% |
| light | 156 | 116 | 74.4% |
| attr | 746 | 553 | 74.1% |
| **access** | **155** | **102** | **65.8%** |
| exist | 935 | 539 | 57.6% |
| **dim** | **2641** | **859** | **32.5%** |
| **thermal** | **357** | **116** | **32.5%** |
| evac | 188 | 54 | 28.7% |
| **area** | **650** | **186** | **28.6%** |
| **dist** | **581** | **153** | **26.3%** |
| **count** | **1177** | **306** | **26.0%** |

## 三、ACCESS 类别规则判定率明细

| 规则 | applicable | evaluated | 判定率 | 状态 |
|------|-----------|-----------|--------|------|
| ACCESS-004 | 25 | 23 | 92.0% | 正常 |
| ACCESS-019 | 38 | 35 | 92.1% | 正常 |
| ACCESS-020 | 1 | 1 | 100.0% | 正常 |
| ACCESS-014 | 44 | 32 | 72.7% | 正常 |
| ACCESS-015 | 44 | 11 | 25.0% | 结构性限制 |
| ACCESS-011 | 1 | 0 | 0.0% | 缺盲道宽度数据 |
| ACCESS-013 | 1 | 0 | 0.0% | 缺坡道平台数据 |
| ACCESS-018 | 1 | 0 | 0.0% | 结构性限制 |

## 四、下一轮建议（按判定率从低到高）

### P0：count（26.0%）— 最低
- COUNT 类别 1177 个适用实例仅 306 个判定，缺口最大
- 需探查：数量类规则缺哪些实体属性（如 COUNT-001 消防栓数量、COUNT-016 疏散门数量）

### P1：dist（26.3%）
- DIST 类别 581 个适用实例仅 153 个判定
- 上一轮已做建筑级最近邻匹配（`3ce16a3`），仍有提升空间

### P2：area（28.6%）
- AREA 类别 650 个适用实例仅 186 个判定
- 结构性限制：AREA-006 缺 accessible_room subtype 证据（0/73）

### P3：evac（28.7%）
- EVAC 类别 188 个适用实例仅 54 个判定

### P4：dim（32.5%）/ thermal（32.5%）
- DIM 类别 2641 个适用实例仅 859 个判定（缺口最大，绝对数）
- 结构性限制：DIM-022/024 缺 occupancy 证据、DIM-057 缺 people_count、DIM-110 缺排烟窗面积比、DIM-099/084/049 缺净高/宽度标注

## 五、结论

本轮完成 ACCESS-012 修复，ACCESS 类别判定率从 ~41.3% 提升到 **65.8%**。ACCESS 类别已进入"正常"区间（>60%）。

剩余低判定率类别集中在 **count（26.0%）/ dist（26.3%）/ area（28.6%）/ evac（28.7%）/ dim（32.5%）/ thermal（32.5%）**，多为结构性限制（缺实体属性/标注证据），需逐类探查根因。

**建议下一轮优先处理 count（P0，判定率最低且适用实例最多）。**
