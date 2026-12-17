# BAA 产品力提升报告 — 候选 13 D2 COUNT-015/025 防火分区判定不一致修复

- **日期**: 2026-12-17
- **范围**: COUNT-015/025 的 fire_compartment vs fire_zone 判定载体不一致修复
- **审计基线**: 94 张有效图纸，适用 332/422，严格口径判定率 77.4%（257/332）

---

## 1. 问题

候选 13 D 报告质量修复后，剩余「适用但 0 判定」中有一组为判定载体不一致：

| 规则 | 规范 | 语义 | 适用图纸 | 判定 |
|------|------|------|---------|------|
| COUNT-015 疏散楼梯数量 | GB50016-5.5.8 | 公共建筑每个防火分区安全出口 ≥2 | 3 | 0 |
| COUNT-025 公共建筑安全出口 | GB50016-5.5.15 | 公共建筑每个防火分区安全出口 ≥2 | 3 | 0 |

两条规则在 3 张含 fire_zone 的图纸（baa-file-11e4504ed29b / 15537d9aa5d0 /
2178c0dec99d）上**适用但 0 判定**（合计 6 条记录）。

## 2. 根因实证

### 2.1 判定载体不一致

语义层 `_inject_zone_exit_counts`（main.py L1842）按 fire_zone/fire_compartment
聚合 `exit_count`（分区内出口数）。但：

- **语义层产出 fire_zone**：94 张样本中 `fire_compartment` 产出 **0**，
  `fire_zone` 产出 3（即上述 3 张图纸）。
- **COUNT-001/019 接受 fire_zone**：`COUNT-001`（L1113）直接读
  `count/exit_count`，`COUNT-019`（L1153）读 room 容器 `exit_count`，均能
  在 fire_zone 图纸上判定。
- **COUNT-015/025 仅认 fire_compartment**：handler（L2906/L2990）要求
  `props.get("fire_compartment")` 或 `entity.type == "fire_compartment"`，
  而实体是 fire_zone → 恒返回 None。

### 2.2 实测复现

对 baa-file-11e4504ed29b 的 FIRE_ZONE_032（exit_count=2）直接调用：

```
COUNT-001 -> 2.0   (PASS)
COUNT-019 -> 2.0   (PASS)
COUNT-015 -> None  (缺陷：仅认 fire_compartment)
COUNT-025 -> None  (缺陷：仅认 fire_compartment)
```

COUNT-015 的 target 也不含 fire_zone（仅 exit/safety_exit/staircase），
`matches()` 对 fire_zone 返回 False → `execute()` 直接返回 None。

## 3. 修复

### 3.1 count_functions.py — COUNT-015 target 加 fire_zone

COUNT-015 语义是「每个防火分区安全出口 ≥2」，与 COUNT-001/019/025 同口径，
判定载体是 fire_zone 容器的 exit_count。target 加 `fire_zone`，与 COUNT-025
（target 含 fire_zone）对齐。

### 3.2 atomic_functions.py — COUNT-015/025 handler 同口径接受 fire_zone

两条 handler 的 fire_compartment 守卫改为接受 `fire_zone ∪ fire_compartment`，
与 COUNT-001/019 一致。独立 exit 实体（无分区上下文）守卫保留。

### 3.3 测试（test_count_prereq.py）

新增 `TestCountFireZoneJudgment` 4 条：
- `test_count015_judges_fire_zone`：fire_zone exit_count=2 → PASS
- `test_count015_fire_zone_fail`：fire_zone exit_count=1 → FAIL
- `test_count025_judges_fire_zone`：fire_zone exit_count=2 → PASS
- `test_count015_plain_exit_no_context_skipped`：独立 exit 无分区上下文 → 不判定

## 4. 验证

### 4.1 端到端（生产等价判定）

3 张 fire_zone 图纸（11e4504ed29b / 15537d9aa5d0 / 2178c0dec99d）的
COUNT-015/025 由「适用但 0 判定」恢复为**适用且判定**（exit_count=2 ≥ 2 → PASS）。

### 4.2 全量回归

`python -m pytest src/tests -q --ignore=src/tests/test_mcp_server.py`
→ **4329 passed**（原 4325 + 新增 4 条），无回退。

## 5. 全量审计验证（修复后基线）

`python scripts/fp_rate_audit.py`（1833 张图纸，94 张有效）→

| 指标 | 修复前 | 修复后 |
|------|--------|--------|
| 适用规则（别名归并） | 332 | 332 |
| 实际判定可达 | 257 | **259**（+2） |
| 严格口径判定 | 257 | 257 |
| 严格口径判定率 | 77.4% | 77.4% |
| findings 总数 | 371 | 371（无新增） |

COUNT-015/025 由「适用但 0 判定」恢复为判定（3 张 fire_zone 图纸，exit_count=2
≥ 2 → PASS，无新 finding）。严格口径判定率不变（这两条规则本就在适用集合内），
改进体现在**判定完整性**（适用但 0 判定记录减少 6 条）。

## 6. 结论

COUNT-015/025 的 fire_compartment vs fire_zone 判定载体不一致已修复：语义层
产出的 fire_zone 容器现被两条规则接受，3 张 fire_zone 图纸恢复判定（6 条
适用但 0 判定记录消除）。与 COUNT-001/019 同口径对齐，无回退、无新增误报。

剩余「适用但 0 判定」中：
- **COUNT-021/022/024**（住宅安全出口，30 条记录）：handler 完整可用
  （有住宅证据即判定，已单测验证），但 94 张样本无「住宅建筑 + staircase +
  业态证据 + 楼层数」组合 → **样本覆盖缺口**，非能力缺口。待含住宅业态
  标注的平面图样本到达后自动恢复判定。
- **DIM-084**（首层疏散外门，7 条记录）：B3 修复已按「外门证据缺失 → 不判定」
  保守处理（库中无 external_door/exit_door 产出），数据缺失型，非缺陷。
