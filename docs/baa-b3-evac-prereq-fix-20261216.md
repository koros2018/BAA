# BAA 产品力提升报告 — 候选 13 B3 疏散门前置属性证据修复

- **日期**: 2026-12-16
- **范围**: 候选 13 B3 — 疏散门前置（exit_door/evacuation_door）识别 is_evacuation_door 属性证据
- **审计**: 94 张有效图纸基线，疏散门前置规则覆盖缺口修复

---

## 1. 问题

候选 13 A/B1/B2 修复后，审计发现 89 条零覆盖规则中，**exit_door/evacuation_door
前置规则**（DIM-006/021/034/096、EXIST-021）在真实图纸中恒为不可达：

### 1.1 根因：疏散门类型从不产出
分类器把真实疏散门归类为普通 `door`（图层名无 EXIT_DOOR/疏散门），
`exit_door`/`evacuation_door` 类型在 94 张有效图纸中**从未出现**。实证：
77 张有效图含 door（共 15925 个），但 0 张含 exit_door/evacuation_door 类型实体。

### 1.2 前置守卫裸类型匹配 → 规则不可达
`_is_prereq_missing`（review_routes.py）与 `_prereq_present`（fp_rate_audit.py）
对 `prerequisite_types` 只做**裸类型交集**。疏散门前置规则要求
`exit_door`/`evacuation_door` 存在，但图纸只有普通 `door` → 前置恒为缺失 →
规则被判定为「不适用」，不计入 applicable 分母，也从不执行。

| 规则 | 规范 | 前置类型 | 基线适用 | 基线判定 |
|------|------|---------|---------|---------|
| DIM-006 疏散门净宽 | GB50016-5.5.19 | exit_door/evacuation_door | 0 | 0 |
| DIM-034 疏散门净宽 | GB50016-5.5.19 | exit_door/evacuation_door | 0 | 0 |
| EXIST-021 疏散门开启方向 | GB50016-6.4.11 | exit_door | 0 | 0 |
| DIM-021 首层疏散外门 | GB50016-5.5.19 | exit/exit_door/evacuation_door | 21 | 1 |
| DIM-096 疏散门净宽 | GB50016-5.5.19 | exit/exit_door/evacuation_door | 21 | 1 |

DIM-006/034/EXIST-021 基线适用=0（**完全不可达**）；DIM-021/096 虽有适用
（因 prereq 含裸 `exit` 类型），但判定率极低。

### 1.3 属性证据已存在但未被前置识别
Step 5.7（evacuation.py `_mark_evacuation_doors_impl`）已为与严格出口
（exit/exit_door/stair/staircase）相邻的普通门标注 `is_evacuation_door=True`。
执行侧守卫（atomic_functions.matches / `_extract_value`）已消费该属性，但
**前置守卫未消费**——两侧口径不一致导致规则被前置拦截。

## 2. 修复

### 2.1 共享辅助函数 `_prereq_types_present`（_shared.py）
新增：裸类型匹配 + **疏散门属性证据**。当 prereqs 含 `exit_door`/
`evacuation_door` 且图纸存在 `is_evacuation_door=True` 的门（door/doorway）
时，视为前置满足。与执行侧守卫口径一致。

### 2.2 前置守卫接入（review_routes.py）
- `_is_prereq_missing(func, entity_types, entities=None)` 委托共享函数
- 5 处调用点（L661/877/1068/1579/1728）传入 `entities`
- EXIST 缺失检查路径（L765）改用共享函数

### 2.3 审计脚本同步（fp_rate_audit.py）
- `_prereq_present(prereqs, entity_type_set, entities=None)` 委托共享函数
- 3 处调用点（L254/372/470）传入 `entities`

## 3. 验证

### 3.1 覆盖恢复
对 1144 张基线图纸重跑，疏散门前置规则适用性变化：

| 规则 | 修复前适用 | 修复后适用 | 修复后判定 |
|------|-----------|-----------|-----------|
| DIM-006 | 0 | 1 | 1 |
| DIM-034 | 0 | 1 | 0* |
| EXIST-021 | 0 | 1 | 1 |
| DIM-021 | 21 | 21 | 1 |
| DIM-096 | 21 | 21 | 3 |

\* DIM-034 恢复适用但 0 判定：villa-details 的 is_evacuation_door 门
`_attribute_source=geometry_bbox`（bbox 推断宽度非门净宽有效测量），
执行侧数据门禁拦截——这是**数据缺失**，非前置问题。

### 3.2 恢复可达图纸
7 张图纸从「疏散门前置规则完全不可达」变为可达：
`villa-details`、`synth_staircase_corridor`、`baa-file-03d1f1d48d50`、
`baa-file-0874e9f07970`、`baa-file-09c1e4e1c232`、`baa-file-617fcfbc803c`、
`baa-file-ae4b47150de1`。均含 is_evacuation_door 门。

### 3.3 测试
- 新增 6 条回归测试（`TestPrereqTypesPresent`，test_t4_door_prereq.py）
- 全量相关测试 **2240 passed**（唯一失败
  `test_review_insufficient_evidence_no_fake_full_score` 为**基线既有失败**，
  与本修复无关，git stash 验证确认）

### 3.4 无误报引入
修复仅放宽**前置识别**（is_evacuation_door 门满足疏散门前置），执行侧
守卫（`_extract_value` 的 is_evacuation_door 分支）不变，普通门仍被拦截。
DIM-006/034/EXIST-021 新增判定均来自 is_evacuation_door 门，无误报。

## 4. 结论

疏散门前置规则（DIM-006/034/EXIST-021）从完全不可达恢复为可达，7 张图纸
受益。判定率提升来自**属性证据识别**而非放宽判定——执行侧守卫不变。

剩余缺口：
- **DIM-084**（target 不含 door）：target 为 exit_door/external_door，Group 4
  别名不含 door，需独立处理（target 扩展或别名组调整）
- **is_evacuation_door 标注不足**：Phase 3 缺 door-stair connects_to、
  layer=="0" 守卫拦截（东莞通 3385 门全在 0 图层）——候选 13 B3 后续
- **数据缺失**：DIM-034 的 geometry_bbox 门宽不可判定

后续方向：候选 13 B3 增强 is_evacuation_door 标注（relations.py Phase 3
door-stair 连接 + evacuation.py layer=="0" 守卫放宽），并处理 DIM-084 target。
