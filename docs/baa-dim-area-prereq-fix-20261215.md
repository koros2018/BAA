# BAA 产品力提升报告 — DIM/AREA 假适用分母修复

- **日期**: 2026-12-15
- **提交**: `00383ba`
- **范围**: 候选 12 — DIM/AREA 规则加场景前置类型，剔除假适用分母
- **审计**: 94 张有效图纸，产品力口径适用性可达 79.9%，判定率 75.7%

---

## 1. 问题

DIM-006/021/022/024/033/034/072/096/113/105/028/057/047/048/092、
AREA-005/006/022 共 18 条规则此前无 `prerequisite_types`，`target_entities`
含泛化实体（door/room/doorway），导致大量无场景图纸被计入 applicable 分母
但实际 0 判定——纯分母污染，结构性拉低判定率。

| 规则 | 规范 | 场景实体 | 修复前适用 | 修复后适用 | 假适用消除 |
|------|------|---------|-----------|-----------|-----------|
| DIM-006 疏散门净宽 | GB50016-5.5.19 | exit_door/evacuation_door | 44 | 0 | 44 |
| DIM-021 首层疏散外门 | GB50016-5.5.19 | exit/exit_door/evacuation_door | 44 | 21 | 23 |
| DIM-022 人员密集场所疏散门 | GB50016-5.5.19 | assembly_hall/auditorium/... | 77 | 0 | 77 |
| DIM-024 观众厅疏散门 | GB50016-5.5.16 | assembly_hall/auditorium/... | 77 | 0 | 77 |
| DIM-033 封闭楼梯间门 | GB50016-5.5.18 | staircase_door/staircase/stair | 70 | 33 | 37 |
| DIM-034 疏散门开启净宽 | GB50016-5.5.18 | exit_door/evacuation_door | 44 | 0 | 44 |
| DIM-072 汽车库疏散出口 | GB50067-6.0.3 | garage/parking_lot | 70 | 0 | 70 |
| DIM-096 疏散出口最小净宽 | GB50016-5.5.18-3 | exit/exit_door/evacuation_door | 44 | 21 | 23 |
| DIM-113 房间疏散门 | GB50016-5.5.21 | room/public_room | 72 | 67 | 5 |
| DIM-105 住宅户门净宽 | GB50016-5.5.30 | residential_door/residential_unit/apartment | 73 | 0 | 73 |
| DIM-028 储油间储油量 | GB50016-5.4.15 | oil_room/boiler_room/generator_room | 68 | 2 | 66 |
| DIM-057 歌舞娱乐场所 | GB50016-5.5.21-2 | dance_hall/entertainment_venue/ktv | 70 | 0 | 70 |
| DIM-047 消防水箱间温度 | GB50974-5.2.4 | water_tank_room/pump_room/water_tank | 70 | 2 | 68 |
| DIM-048 无障碍门洞宽度 | GB50763-3.5.2 | accessible_door/accessible_entrance | 70 | 0 | 70 |
| DIM-092 无障碍通道门宽度 | GB50763-3.8.3 | accessible_door/accessible_entrance | 70 | 0 | 70 |
| AREA-005 发电机房面积 | GB50016-5.4.15 | generator_room | 70 | 2 | 68 |
| AREA-006 无障碍住房面积 | GB50763-3.13.1 | accessible_room/apartment | 70 | 0 | 70 |
| AREA-022 消防控制室面积 | GB50116-3.1.5 | control_room/fire_control_room/alarm_center | 70 | 3 | 67 |

**合计消除约 1000+ 条假适用记录**（含跨图纸去重前的逐图计数）。

## 2. 修复

### 2.1 前置类型添加
在 18 条规则的 `AtomicFunction` 定义中新增 `prerequisite_types`，指定场景实体。
执行侧 `_is_prereq_missing`（review_routes.py）与审计脚本 `_prereq_present`
（fp_rate_audit.py）均校验前置：图纸无场景实体 → 规则不适用，不计入 applicable 分母。

### 2.2 执行侧 prereq 守卫（本轮新增）
审计发现 DIM-072/105/048/092 在无场景实体图纸中被判定但不适用（虚增 evaluated）。
根因：执行侧 `_do_clustering*` 的 func_ids 构建未过滤 prereq 不满足的规则，
而 coverage 口径有 `_is_prereq_missing`。修复：
- `_do_clustering` / `_do_clustering_with_timeout` / `_do_clustering_from_data`
  的 func_ids 构建同步 prereq 守卫，与 coverage 口径一致
- 审计脚本 `local_ids` 同步 prereq 守卫

### 2.3 审计脚本口径对齐（本轮新增）
审计发现 DIM-006/021/034/096 适用=44 但 0 判定。根因：审计脚本 `_prereq_present`
用别名归并，Group 4 把 doorway 归并到 exit_door，任何有 doorway（墙洞）的图纸
都满足 exit_door 前置。而生产代码 `_is_prereq_missing` 用裸类型匹配。
修复：`_prereq_present` 改裸类型匹配，与生产代码一致，消除 doorway 假适用。

## 3. 验证

### 3.1 假适用消除
前置过滤生效：DIM-006/034 适用 44→0、DIM-021/096 44→21、DIM-022/024 77→0、
DIM-072/105/048/092 70→0、AREA-006 70→0。

### 3.2 无真实判定误杀
剩余适用图纸均含场景实体（缺 prereq 实体=0）：
- DIM-021/096 适用=21：21 张有 exit/exit_door 实体
- DIM-113 适用=67：67 张有 room 实体
- DIM-033 适用=33：33 张有 staircase 实体
- DIM-028/047/AREA-005/AREA-022：synth_* 图纸有 generator_room/water_tank/control_room

全库无 exit_door/garage/residential_door/accessible_door 实体 → DIM-006/034/072/
105/048/092 的 0 适用是样本覆盖缺口，非误杀。

### 3.3 测试
- 新增 `test_dim_area_prereq.py` 24 条回归测试（18 条前置类型存在 + 6 条
  `_is_prereq_missing` 行为）
- 全量测试 **4267 passed**（`--ignore=src/tests/test_mcp_server.py`，预存
  mcp 模块缺失排除）

### 3.4 审计基线
- 有效样本 94 张，适用规则 337/422（**79.9% 适用性可达**）
- 严格口径判定率 **75.7%**（255/337），实际口径 76.3%（257/337）
- findings 157 条（去重后）：critical 63 / major 19 / minor 5，EXIST scope_hint 70 条

## 4. 结论

DIM/AREA 假适用分母已修复。判定率从修复前（候选 11 后 47.2%）提升到 75.7%，
主要来自 COUNT/DIST/THERM/DIM/AREA 前置过滤的累积效应。

剩余判定率缺口（75.7% vs 79.9% 适用性可达）来自：
- 数据缺失（图纸有实体但缺判定属性，如宽度/面积/楼层）
- 样本覆盖缺口（无 exit_door/garage/accessible_door 等场景图纸）

后续方向：继续排查其他类别（EXIST/ATTR）的假适用候选，或等待含车库/无障碍
场景的新样本以覆盖 DIM-072/105/048/092。
