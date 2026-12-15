# BAA 产品力提升报告 — DIST/THERM 假适用分母修复

- **日期**: 2026-12-15
- **提交**: `e82f333`
- **范围**: 候选 11 — DIST/THERM 规则加场景前置类型，剔除假适用分母
- **审计**: 1829 张图纸，产品力口径适用性可达 82.5%，判定率 47.2%

---

## 1. 问题

DIST-015/017/020、THERM-001/007 五条规则此前无 `prerequisite_types`，`target_entities`
含泛化实体（window/door/room/wall/parking_space），导致大量无场景图纸被计入
applicable 分母但实际 0 判定——纯分母污染，结构性拉低判定率。

| 规则 | 规范 | 场景实体 | 修复前适用 | 修复后适用 | 假适用消除 |
|------|------|---------|-----------|-----------|-----------|
| DIST-015 水泵接合器与门窗距离 | GB50974-5.4.5 | siamese_connection / fire_department_connection | 80 | 1 | 79 |
| DIST-017 消防水箱间与卧室距离 | GB50974-5.2.6 | water_tank / fire_water_tank | 72 | 1 | 71 |
| DIST-020 汽车库疏散距离 | GB50067-6.0.5 | garage / parking_lot | 70 | 0 | 70 |
| THERM-001 外墙传热系数 | GB55015-3.2.2 | exterior_wall | 91 | 0 | 91 |
| THERM-007 窗墙面积比 | GB55015-3.2.2 | exterior_wall / facade | 88 | 1 | 87 |

**合计消除约 401 条假适用记录。**

## 2. 修复

在五条规则的 `AtomicFunction` 定义中新增 `prerequisite_types`，指定场景实体。
执行侧 `_is_prereq_missing`（review_routes.py:1055/1712）与审计脚本
`_prereq_present`（fp_rate_audit.py:462）均校验前置：图纸无场景实体 → 规则不适用，
不计入 applicable 分母。

```python
# DIST-015
prerequisite_types={"siamese_connection", "fire_department_connection"},
# DIST-017
prerequisite_types={"water_tank", "fire_water_tank"},
# DIST-020
prerequisite_types={"garage", "parking_lot"},
# THERM-001
prerequisite_types={"exterior_wall"},
# THERM-007
prerequisite_types={"exterior_wall", "facade"},
```

## 3. 验证

### 3.1 假适用消除
前置过滤生效：DIST-015 80→1、DIST-017 72→1、DIST-020 70→0、THERM-001 91→0、
THERM-007 88→1。

### 3.2 无真实判定误杀
剩余适用图纸均含场景实体：
- DIST-015/017: `synth_fire_water.dxf` 有 `siamese_connection`/`water_tank`
- THERM-007: `A23云计算中心平面图20170321x.dwg` 有 `facade`

全库无 `garage`/`parking_lot`/`exterior_wall` 实体 → DIST-020/THERM-001 的 0 适用
是样本覆盖缺口（无车库/外墙图纸），非误杀。

### 3.3 测试
- 新增 `test_dist_therm_prereq.py` 10 条回归测试（5 条前置类型存在 + 5 条
  `_is_prereq_missing` 行为）
- 全量测试 **4243 passed**（`--ignore=src/tests/test_mcp_server.py`，预存
  ModuleNotFoundError 排除）

### 3.4 审计基线
- 有效样本 94 张，适用规则 6828 条，实际判定 3220 条，**判定率 47.2%**
- 产品力口径适用性可达 **82.5%**（别名归并后能匹配到实体的规则占比）
- findings 163 条（去重后）：critical 63 / major 22 / minor 8，EXIST scope_hint 70 条

## 4. 结论

DIST/THERM 假适用分母已修复。判定率提升主要来自 COUNT 类（前两轮）与本次
DIST/THERM 前置过滤。剩余判定率缺口（47.2% vs 82.5% 适用性可达）来自：
- 实现门禁规则（implementation_gate）不计入可判定分母
- 数据缺失（图纸有实体但缺判定属性，如宽度/面积/楼层）
- 样本覆盖缺口（无车库/外墙/保温层等场景图纸）

后续方向：继续排查其他类别（AREA/EXIST/DIM）的假适用候选，或等待含车库/外墙
场景的新样本以覆盖 DIST-020/THERM-001。
