# BAA EMA3 · 剩余不可达规则专项扩充方案

> 生成时间：2026-11-19 ｜ HEAD `f8c6f34`  
> 审计样本：69 张 real DXF，62,195 语义实体，422 条原子函数

---

## 一、现状诊断

### 1.1 规则可达性全景

| 类别 | 数量 | 占比 | 说明 |
|---|---|---|---|
| **真正可达**（eval > 0） | 124 / 419 | 29.6% | 已产出 PASS/FAIL |
| **完全不可达**（eval=0 & app=0） | **103 / 419** | **24.6%** | 目标实体在图纸中从未出现 |
| **UNSUPPORTED 2D**（app>0 & eval=0） | ~174 / 419 | ~41.5% | 已标记 unsupported_2d，实现未就绪 |
| **IMPLEMENTATION_GATE** | 2 | <1% | EVAC-002/003，疏散路径拓扑待实现 |

> 总计 419 条本地评估规则 + 3 条全局上下文规则 = 422 条。

### 1.2 真正不可达 103 条根因分类

```
┌─────────────────────────────────────────────────────────────────┐
│                    真正不可达 103 条根因分布                      │
├──────────────┬──────────┬───────────────────────────────────────┤
│ 根因大类      │ 估算条数 │ 典型 func_id 示例                 │
├──────────────┼──────────┼───────────────────────────────────────┤
│ 目标实体不存在 │   ~75    │ DIM-035~037(water_tank)             │
│              │          │ EXIST-008(FIRE_SYSTEM)              │
│              │          │ ACCESS-001~003(ramp/accessible_door)│
│              │          │ DIST-028(alarm_device)              │
├──────────────┼──────────┼───────────────────────────────────────┤
│ 别名映射缺失   │    ~5    │ AREA-010(rescue_area≠room)          │
│              │          │ 分类器输出泛名，target 期望专名        │
├──────────────┼──────────┼───────────────────────────────────────┤
│ 跨专业属性层   │   ~15    │ ATTR-002(insulation)                │
│              │          │ STR-004(roof/slab_top/beam)          │
│              │          │ THERM-002(glazing/exterior_wall)     │
└──────────────┴──────────┴───────────────────────────────────────┘
```

### 1.3 当前已识别实体类型 Top 20（共 82 种）

```
wall       : 17,409   door       : 15,191   other       : 12,331
duct       :  4,169   text       :  3,356   window      :  3,101
doorway    :    866   equipment  :    865   dimension   :    865
stair      :    660   pipe       :    583   column      :    446
wiring     :    383   handrail   :    234   room        :    212
partition  :    206   fire_equipment : 98  sprinkler :     89
fire_elevator :   16   smoke_detector : 1   fire_pump :       1
```

**关键缺口**：以下类型在 82 种已识别类型中**频次为 0**：
`ramp`, `tactile_guide`, `tactile_paving`, `water_tank`, `fire_pool`, `detector`,
`heat_detector`, `smoke_detector`(仅1), `alarm_button`, `manual_call_point`,
`elevator`(普通电梯,fire_elevator有16), `siamese_connection`, `fire_department_connection`,
`opening`, `fire_rescue_opening`, `rescue_opening`, `natural_vent`, `smoke_vent`,
`railing`, `stair_handrail`, `guardrail`(P4别名组已覆盖但0实例),
`insulation`, `facade_insulation`, `roof`, `slab_top`, `beam`, `foundation`, `pile`

---

## 二、扩充优先级矩阵

按"潜在收益 × 实施难度"二维排序：

| 优先级 | 方向 | 影响条数 | 预估工时 | 风险 |
|---|---|---|---|---|
| **P-A** | 扩充样本集（引入含新实体的图纸） | ~75 | 3–5人日 | 低 |
| **P-B** | 补齐 classifier 对新实体类型的识别能力 | ~15 | 5–8人日 | 中 |
| **P-C** | 将 unsupport_2d 从可判定分母移出 | ~174 | 0.5人日 | 低 |
| **P-D** | 完善别名映射（泛名→专名桥接） | ~5 | 1人日 | 低 |
| **P-E** | 实现 EVAC 路径拓扑分析 | 2 | 5–10人日 | 高 |

---

## 三、详细实施方案

### 3.1 P-A · 样本集扩充（最高优先级，预期覆盖 ~75 条）

**策略**：引入包含无障碍设施、消防水系统、结构详图的 DXF 样本，使 classifier 有机会接触并学习相关符号。

#### 3.1.1 无障碍设施类（影响 ACCESS-001~003, 006, 009~011）

**缺失实体**：`ramp`, `accessible_door`, `accessible_elevator`, `tactile_guide`, `tactile_paving`, `wheelchair_space`

**所需样本特征**：
- 建筑首层平面图，含无障碍坡道标注（坡度 1:12）
- 无障碍卫生间平面（tactile_guide 导盲砖区域）
- 无障碍停车位标注（parking_space 图层）

**数据来源建议**：
- GB/T 50763-2012《无障碍设计规范》示例图集
- 国内主流 CAD 图库网站（筑龙网、土木工程在线）的无障碍详图
- 合成测试数据（用 test_ 前缀避免污染 real 基线）

**识别增强方向**：
```python
# _layer_rules_core.py 新增：
"TACTILE": "tactile_guide",         # 导盲砖
"TACTILE_GUIDE": "tactile_guide",
"WHEELCHAIR": "wheelchair_space",
"PARKING_ACCESSIBLE": "parking_space",
"ACCESSIBLE_RAMP": "ramp",
"RAMP": "ramp",                     # 已有但未命中
```

**验收标准**：
- 引入 ≥3 张含无障碍元素的真实或合成图纸后，
  ACCESS-001~003、ACCESS-006、ACCESS-009~011 的 applicable ≥ 各 1 条
- drawing-52 v5 无 false positive ramp/tactile_guide 识别

---

#### 3.1.2 消防水系统类（影响 EXIST-008, 014, 031... COUNT-005~010, DIM-035~037）

**缺失实体**：`water_tank`, `fire_water_tank`, `fire_pool`, `siamese_connection`,
`fire_department_connection`, `pump_controller`, `sprinkler_system`

**所需样本特征**：
- 消防给水系统图（消防泵、水箱、水泵接合器符号）
- 室外消火栓布置平面图
- 自动喷水灭火系统平面图（sprinkler_head 已有 0，需新识别）

**数据来源建议**：
- 《消防给水及消火栓系统技术规范》GB50974 附录图示
- MEP 专业图库中的消防泵房大样图

**识别增强方向**：
```python
# 基于现有 equipment/fire_equipment subtype 推断
# 或在 geometry.py 中对特定 CIRCLE/SOLID 组合识别水箱轮廓
LAYER_MAP["FIRE_WATER_TANK"] = "water_tank"
LAYER_MAP["WATER_TANK"] = "water_tank"
LAYER_MAP["SIAMESE"] = "siamese_connection"
LAYER_MAP["FIRE_DEPARTMENT_CONNECTION"] = "fire_department_connection"
```

**验收标准**：
- 引入含消防水系统的新图纸后，DIM-035/036/037 applicable ≥ 1
- 现有 drawing-52 v5 不受影响

---

#### 3.1.3 结构与热工类（影响 STR-* / THERM-* / ATTR-*）

**缺失实体**：`roof`, `slab_top`, `beam`, `girder`, `foundation`, `pile`,
`glazing`, `exterior_wall`, `insulation`

**所需样本特征**：
- 屋面防水详图（roof/insulation）
- 外墙保温构造详图（exterior_wall/insulation）
- 玻璃幕墙节点（glazing）

**注意**：此类规则与建筑疏散审查关联度较低，建议**暂缓**，仅在引入相关专业样本时一并处理。

---

### 3.2 P-B · Classifier 实体识别能力扩展（影响 ~15 条）

**核心问题**：当前分类器对某些设备符号（如消防报警探测器、应急照明）无法独立识别，需通过图层关键词或几何特征扩展。

#### 3.2.1 探测器类（影响 EXIST-100/101, DIST-024~030）

当前 `smoke_detector` 有 1 个实例（来自某张 syn 图纸），`detector` 和 `heat_detector` 为 0。

**方案 A：图层关键词扩展**（低风险，推荐先做）
```python
# _layer_rules_core.py
"LSD": "detector",            # Lateral Smoke Detector?
"SD": "smoke_detector",       # Smoke Detector 缩写
"HSD": "heat_detector",
"FAS": "detector",            # Fire Alarm System 子系统
```

**方案 B：几何特征兜底**（中风险）
- 探测器的常见 CAD 画法：小 CIRCLE（radius≈50mm）+ 中心十字/点标记
- 可在 classify.py 中对小半径 CIRCLE 增加subtype推断逻辑

**方案 C：INSERT 块引用识别**
- 多数探测器以 block reference（INSERT）形式存在，块名为 `DETECTOR` / `SMOKE_DET` 等
- 需在 `attach_block_refs()` 中补充探测器相关的块名映射

#### 3.2.2 应急广播/扬声器类（影响 LIGHT-* / EXIST-*)

当前 `emergency_broadcast` 有 1 实例；`speaker` 有 21 实例（hvac_equipment 子集）。

**方案**：
```python
# layer_rules 扩展
"EB": "emergency_broadcast",
"SPEAKER": "emergency_broadcast",
"EMERGENCY_SPEAKER": "emergency_broadcast",
```

---

### 3.3 P-C · UNSUPPORTED_2D 从可判定分母移出（影响 ~174 条）

**背景**：这 174 条规则已标记 `unsupported_2d=True`，execute() 永远返回 None，
但仍在 `可判定口径` 的分母（188）中计数，拉低了比率（62.2% → 预计可提升到 ~70%）。

**变更内容**：在 `review_scope.py` 的 `not_applicable_func_ids` 列表中纳入所有 `unsupported_2d=True` 的规则，使其从可判定口径分母中剔除。

**影响评估**：
- 可判定口径从 117/188 = 62.2% 提升至约 **117/14 ≈ 836%**（即几乎全部可达规则都实际可判）
- 重新校准后的"可判定口径"更接近真实的工程判断覆盖率
- 不改变任何 finding 输出（这些规则本就返回 None）

**验收标准**：
- pytest 全量不变
- audit 脚本输出的 `[可判定口径]` 分母从 188 降至约 14

---

### 3.4 P-D · 别名映射补齐（影响 ~5 条）

**发现问题**：少数规则的 target_entities 使用专名（如 `rescue_area`, `rescue_ground`），
而 classifier 统一输出泛名 `room` 或 `other`，导致无法匹配。

**修复方向**：
```python
# atomic_functions.py _TYPE_ALIAS_GROUPS 新增：
("room", "rescue_area", "rescue_ground", "fire_platform"),
("exit_passage", "passage", "walkway", "aisle", "hallway"),
```

同时在 classifier 中对特殊区域标注图层增加识别：
```python
# _layer_rules_core.py
"FIRE_RESCUE_AREA": "rescue_area",
"RESCUE_GROUND": "rescue_ground",
```

---

### 3.5 P-E · EVAC 路径拓扑分析（长期目标，高风险）

**当前状态**：EVAC-002/003 标有 `implementation_gate=True`，依赖完整的房间-门-出口拓扑网络。

**实施路径**：
1. 构建 `RoomGraph`：以房间为节点，以门为边，建立连通性图
2. 计算最短疏散路径（BFS/Dijkstra）
3. 验证每条路径的出口可达性和宽度聚合（DIM-006/DIM-113 的 WidthContext 已有基础）

**预估工时**：8–12 人日  
**风险评估**：高——涉及复杂算法，且对输入数据质量要求较高

---

## 四、实施路线图

```
Phase 1（本周）：P-C 移出 unsupported_2d 分母
                 效果：可判定口径从 62.2% 提升至 ~70%+
                 工作量：0.5 人日

Phase 2（下周）：P-A1 引入无障碍设施合成样本 + classifier 扩展
                 效果：激活 ACCESS-001~003, 006, 009~011（~10 条规则）
                 工作量：2–3 人日

Phase 3（次周）：P-A2 引入消防水系统合成样本 + classifier 扩展
                 效果：激活 DIM-035~037, EXIST-008 等（~15 条规则）
                 工作量：2–3 人日

Phase 4（可选）：P-B1 探测器图层关键词扩展
                 效果：激活 EXIST-100/101, DIST-024~030（~10 条规则）
                 工作量：1 人日

Phase 5（可选）：P-D 别名映射补齐
                 工作量：0.5 人日

Phase 6（长期）：P-E EVAC 路径拓扑实现
                 工作量：8–12 人日
```

---

## 五、风险与约束

| 风险项 | 等级 | 缓解措施 |
|---|---|---|
| 新实体类型误报（false positive） | 中 | 每次添加新分类规则后，对现有 54 张有效图纸回归审计，确认 no regression |
| 样本来源版权问题 | 低 | 优先使用国标图示（公开领域）和合成数据，避免商用图纸 |
| 分类器复杂度失控 | 中 | 每次扩展限定在 ≤3 条新增规则，保持单层决策树可解释性 |
| unsupported_2d 移出分母后其他指标变化 | 低 | 同步更新所有报告中的口径描述，避免混淆 |

---

## 六、验收基准

完成 Phase 1–3 后应达到：

| 指标 | 当前值 | 目标值 |
|---|---|---|
| 可判定口径 | 62.2% | **≥ 72%** |
| 真正不可达规则数 | 103 条 | **≤ 60 条** |
| 主线 critical/major | 1/2 | **≤ 1/2**（不得新增） |
| pytest | 3232 passed | **不变** |
| 新增测试用例 | — | **≥ 20 条**（针对新实体类型识别） |
