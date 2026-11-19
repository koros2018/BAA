# BAA · villa-details 门宽不足专项复核方案

> 生成时间：2026-11-19 ｜ 关联提交：HEAD `7943ba0`（Phase 1）  
> 背景：移除 unsupported_2d 规则后，DIM-033/DIM-034 完整执行链被激活，villa-details 暴露 132 条门宽不足 finding。

---

## 一、现象确认

### 1.1 问题表现

| 指标 | 数值 |
|---|---|
| villa-details door 类实体总数 | 2,783 |
| is_evacuation_door=True 的门 | **77**（仅 2.8%） |
| DIM-033 FAIL | **62 条** |
| DIM-034 FAIL | **62 条**（与 DIM-033 完全同一批实体） |
| DIM-033 PASS | 15 条（真实疏散门） |
| DIM-034 PASS | 15 条 |

### 1.2 违规分布（按来源图层）

| 图层 | 失败数 | 说明 |
|---|---|---|
| **Furniture** | 57 | 家具铰链、把手、小圆弧被误分类为 door |
| **hatch** | 3 | 填充图案误分类 |
| **v** | 2 | 杂项矢量线误分类 |
| **其他** | 0 | — |

所有 62 条失败的实测宽度均来源于 **ARC 几何半径**（范围 60–430mm），而非真正的门宽标注。典型值：60mm、95mm、105mm、118mm、131mm……全是家具级 CAD 符号尺寸，与建筑疏散门规范门槛（850/900mm）差距极大。

### 1.3 根因判定：**误报（false positive）**，非真实违规

三层叠加原因：

```
┌─────────────────────────────────────────────────────────────┐
│ Layer 0 过滤守卫存在，但 Furniture/hatch/v 等层未被拦截      │
│                                                              │
│ Step 1: 分类器将小 ARC/Furniture 图元 → type=door           │
│          （泛化过度，缺少建筑构件专用图层白名单）              │
│    ↓                                                         │
│ Step 2: _mark_evacuation_door_evidence()                    │
│          只跳过 layer=="0"，未跳过 Furniture/hatch/v         │
│          77 个门中有 62 个被标 is_evacuation_door=True       │
│    ↓                                                         │
│ Step 3: DIM-033/034 读 clear_width（来自 ARC radius）        │
│          未经合理性下限检查（radius<300mm 应视为非门构件）    │
└─────────────────────────────────────────────────────────────┘
```

**关键代码路径**：
- [evacuation.py:66](file:///d:/OpenClawData/BAA/src/baa_engine/semantic_analyzer/evacuation.py#L66)：`if door.layer == "0": continue` —— 仅过滤了 "0" 层
- [main.py:402, 460](file:///d:/OpenClawData/BAA/src/baa_engine/semantic_analyzer/main.py#L402-L460)：`_arc_radius_width_m(radius)` 直接将 ARC 半径作为 clear_width

---

## 二、修复方案（三选一，推荐③+①组合）

### 方案①（最小改动，低收益）：在 DIM-033/034 execute 路径加宽度下限

```python
# atomic_functions.py, DIM-033 execute 入口附近：
clear_width = props.get("clear_width")
if clear_width is not None and clear_width < 0.3:  # 300mm 物理下限
    return None  # 不合理的门宽直接跳过，不计入 FAIL
```

**优点**：改动极小，零回归风险  
**缺点**：治标不治本，只是隐藏了分类器的误报；未来遇到真正小门（如 250mm 检修口）也会被漏判

---

### 方案②（中改，中等收益）：扩建 _mark_evacuation_door_evidence 的图层白名单

```python
# evacuation.py L66，将单层过滤改为白名单匹配：
_DOOR_APPROVED_LAYERS = {
    "", "0",                      # 未标注层或默认层
    "doors", "DOOR", "门", "Door",
    "门禁", "安全出口", "EXIT_DOOR",
    "fire_door", "FireDoor",
}
if door.layer.strip().lower() not in {l.lower() for l in _DOOR_APPROVED_LAYERS}:
    continue
```

**优点**：从源头阻断 Furniture/hatch/v 等非建筑层参与疏散标注  
**缺点**：需维护图层名列表，不同项目命名习惯可能不同

---

### 方案③（根本修复，最高收益）：分类器新增 layer → door 的白名单机制

参考 P3 已建立的 `_layer_rules_core.py` 模式，在 classify.py 主路径增加：

```python
# _BUILDING_DOOR_LAYERS：允许被识别为 door 的建筑专用图层关键词
_BUILDING_DOOR_LAYERS = {
    "doors", "DOOR", "门", "Door",
    "门禁", "安全出口", "EXIT",
    "fire_door", "FireDoor", "防火门",
}

def _classify_by_layer(analyzer, primitive) -> str:
    layer = primitive.layer.strip()
    if not layer:
        return "door"  # 空层默认归 door（历史行为）
    for keyword in _BUILDING_DOOR_LAYERS:
        if keyword.lower() in layer.lower():
            return "door"
    # 已有逻辑继续处理 LINE/POLYLINE/CIRCLE...
```

同时在 `_layer_rules_core.py` 中添加反向黑名单：

```python
_NON_BUILDING_LAYER_KEYWORDS = (
    "furniture", "hatch", "v-", "detail", "annotation", "dimension",
    "marker", "symbol",
)
```

**优点**：从分类源阻断 Furniture/hatch/v → door 的误分类  
**缺点**：改动影响 classify 主路径，需全量回归测试；可能遗漏某些特殊命名习惯

---

### 推荐方案：**③ + ② 组合**

先做方案③（分类层白名单），再做方案②（标注层白名单兜底），双重保险。

---

## 三、验证方案

### 3.1 验收标准

1. **drawing-52 v5 继续无回归**：findings = 0
2. **villa-details DIM-033/034 FAIL ≤ 5 条**（允许极少数合理误报）
3. **villa-details is_evacuation_door=True 数量保持在 15~20 条范围内**（与当前 PASS 门数量匹配）
4. **全量 pytest ≥ 3232 passed**（零回归）
5. **新测试用例 ≥ 5 条**（覆盖 Furniture/hatch/v 层 door 不触发疏散标注）

### 3.2 测试用例设计

```python
class TestVillaDetailsDoorLayerGuard:
    """防止非建筑图层被误标为疏散门。"""

    @pytest.mark.parametrize("layer,fail_count_expected", [
        ("Furniture", 0),     # 家具铰链不应触发 DIM-033/034
        ("hatch", 0),         # 填充图案不应触发
        ("v", 0),             # 杂项矢量不应触发
        ("0", 0),             # Layer-0 门已在 evacuation.py 过滤
        ("DOOR", 15),         # 合法 DOOR 层应保留原有判定
    ])
    def test_non_building_layers_not_marked_evac(self, layer, fail_count_expected):
        ...
```

### 3.3 人工复核要点

修复完成后对 villa-details.dxf 手动抽查：
- 统计实际真实疏散门数量（图纸上的正式门扇符号）
- 比对 `is_evacuation_door=True` 门清单是否与图纸吻合
- 重点核查原 62 条 FAIL 对应的图形元素是否确为非建筑构件

---

## 四、工作量评估

| 阶段 | 内容 | 预估工时 |
|---|---|---|
| W1 | 实施分类器层白名单（方案③） | 1 人日 |
| W2 | 实施标注层白名单兜底（方案②） | 0.5 人日 |
| W3 | 新增测试用例（≥5 条）+ 全量回归 | 0.5 人日 |
| W4 | 人工复核 villa-details 最终门宽判定结果 | 0.5 人日 |
| **合计** | | **2–3 人日** |

---

## 五、关联关系

| 上一阶段 | 本次任务 | 后续阶段 |
|---|---|---|
| Phase 1（P6）：unsupported_2d 移出执行链，激活 DIM-033/034 | ** villa-details 门宽误报专项修复** | P-A 样本集扩充（引入带明确门宽标注的真实项目图纸） |
| T5-PREEX subtype 守卫 | — | P-B classifier 扩展 |
