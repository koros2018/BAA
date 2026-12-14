# DOOR_FIRE 图层识别修复（2026-12-14 · ae94e74）

> 本轮为「产品力提升」延续（其他方向）。先取证 dim/attr/access/area 未判定
> 根因，确认为图纸信息缺失（样本覆盖限制）；全量图层语义扫描（154 张）发现
> 唯一明确识别缺口：DOOR_FIRE 图层。实施修复并验证。

---

## 1. 背景：产品力短板取证（12-14 评估后）

12-14 评估确认 DIST/THERM/COUNT 为样本覆盖限制。本轮转向剩余类别
（dim/attr/access/area），取证未判定根因：

| 类别 | 适用 | 判定 | 未判定 | 缺失目标类型（图纸数） |
|---|---|---|---|---|
| dim | 110 | 74 | 36 | fire_door 缺 511、exit_door 缺 357、exit 缺 295、staircase 缺 173 |
| attr | 23 | 17 | 6 | staircase 缺 43、fire_window 缺 38、stair_tread 缺 33、floor_slab 缺 26 |
| access | 9 | 6 | 3 | step 缺 45、staircase 缺 42、handrail 缺 3 |
| area | 19 | 17 | 2 | control_room 缺 203、fire_control_room 缺 138 |

**结论**：四类未判定全部为**图纸信息缺失**（判据载体属性在真实图纸中未标注），
非识别缺口。语义层识别规则完整（fire_door 块名/图例/文本/图层四路、exterior_wall
图层映射、control_room 等），真实图纸未用对应图层命名。

## 2. 全量图层语义扫描（154 张）

扫描真实图纸图层名含明确消防语义（FIRE_DOOR/防火门/SIAMESE/水箱/烟感/消火栓/
喷淋/广播/外墙/保温）但语义层未产出对应实体的图层：

- **唯一明确缺口**：`broadcast_speaker` 未产出（消广播线层/FAS-广播线/EQUIP-广播
  3 图层含广播语义）。但 DIST-029 适用未判定主因是**配对实体缺失**（speaker=14
  有产出但配对缺失），非 broadcast_speaker 缺口本身。
- **DOOR_FIRE 图层**：含 FIRE+DOOR 语义，被 "DOOR" 子串误判为普通 door。

## 3. DOOR_FIRE 识别缺口（已修复）

### 3.1 证据（baa-file-074c9274af1a.dxf）

- DOOR_FIRE 图层 5 图元（3 INSERT + 1 LWPOLYLINE + 1 LINE），产出 door=1/window=1，
  **fire_door=0**。
- INSERT 块名：2 个 `$DorLib2D$00000213`（天正门库块）+ 1 个 `$WINLIB2D$00000001`
  （天正窗库块）。块名含 "Dor"（门）但无防火等级标记。
- **图层名含 "FIRE"+"DOOR" 是唯一防火门信号**，语义明确是防火门。
- 该图未被几何门禁拦截（median=881mm、frac_gt_100m=0、span=77.6e6mm < 1e8），
  valid=True。

### 3.2 根因

`LAYER_RULES` 子串匹配按关键字长度降序（classify.py:749-756）。DOOR_FIRE 含
"DOOR"（len=4）子串，被 `"DOOR"→door` 命中为普通 door；LAYER_RULES 无
"DOOR_FIRE" 映射（"FIRE_DOOR" 是精确匹配，DOOR_FIRE ≠ FIRE_DOOR 子串）。

### 3.3 修复（ae94e74）

`_layer_rules_core.py` 新增 `"DOOR_FIRE": "fire_door"`（len=9，优先于 "DOOR" len=4）。
子串匹配覆盖 DOOR_FIRE 变体（DOOR_FIRE_2 / X-DOOR_FIRE）。

### 3.4 验证

- 单测：新增 `test_layer_rules_fire_door.py` 6 个（DOOR_FIRE→fire_door、变体、
  FIRE_DOOR 回归、普通 DOOR 回归、FIRE_ZONE 不误伤、中文防火门回归）。
- 真实图纸：074c9274af1a DOOR_FIRE 层 door→fire_door（fire_door total 1→2）。
- 全量单测：**4227 passed, 28 skipped, 22 deselected**（test_mcp_server 因环境
  缺 mcp.server 隔离，既有环境问题），无回归。

## 4. 结论

1. dim/attr/access/area 未判定全部为**图纸信息缺失**（样本覆盖限制），非识别缺口。
2. 本轮唯一明确识别缺口（DOOR_FIRE 图层）已修复，影响有限（1 图 1 实体），
   但语义正确、低风险，符合「修复真实缺口」原则。
3. broadcast_speaker 识别缺口存在但被配对缺失掩盖，DIST-029 提升需新样本。

## 5. 复现方式

```bash
# 单测
python -m pytest src/tests/test_layer_rules_fire_door.py -q

# 全量（排除环境缺失的 mcp_server）
python -m pytest src/tests -q --ignore=src/tests/test_mcp_server.py
```
