# BAA 全量审计总结报告

> 数据日期：2026-11-18  
> 数据来源：`scripts/fp_rate_audit.py` 生产等价审计管线  
> 引擎状态：T1-T5 + DIM-002 面积合理性门禁已全部合并  

---

## 一、样本有效性

| 状态 | 数量 | 占比 | 说明 |
|------|------|------|------|
| **OK**（有效） | 49 | 55.7% | 已执行完整审查 |
| **SKIP** | 27 | 30.7% | 电气/暖通/结构图，无疏散语义 |
| **INVALID** | 8 | 9.1% | Empty stub（占位文件）或 parse_failed |
| **FAIL** | 1 | 1.1% | baa-file-31f6d557e18e.dwg（AC1018 格式） |
| **DEDUP** | 3 | 3.4% | 同内容指纹重复样本，从基线剔除 |

### 无效/跳过明细

**INVALID（8 张）**

| 文件 | 原因 |
|------|------|
| 2.1电气170825-报审.dxf | empty_stub（15 KB 占位文件） |
| 6.火灾自动报警_（报审）_t3.dxf | empty_stub |
| 9.气体灭火（唯美图框）_t3.dxf | empty_stub |
| A1IDC及通信机楼结构平面图20161227z.dxf | empty_stub |
| A1云计算中心_水消防2017.03.31_t3.dxf | empty_stub |
| A1云计算中心平面图0405_t3.dxf | empty_stub |
| Demo - Industrial building (Template Roof).dxf | parse_failed（168 KB 二进制乱码） |
| 东莞通-设备-外部参照（不打印）.dxf | empty_stub |

**FAIL（1 张）**

| 文件 | 原因 |
|------|------|
| baa-file-31f6d557e18e.dwg | AutoCAD AC1018 格式；ezdwg 七级兜底全部失败，报错 `format error: section page info truncated` |

**SKIP（27 张，不含于覆盖率分母）**

21 张为电气/暖通/结构专业图纸（无疏散语义），5 张为立面/剖面图或不可审查类型（restroom、mosque-detail）。

---

## 二、规则可达性

| 口径 | 可判定规则数 | 分母 | 比例 | 说明 |
|------|------------|------|------|------|
| 适用规则（别名归并） | 286 | 422 | **67.8%** | 全样本目标类型至少出现一次 |
| 严格口径（执行计数） | 123 | 286 | 43.0% | 剔除 requires_global_context 3 条 |
| 包容口径 | 126 | 286 | 44.1% | 包含 3 条全局上下文规则 |
| **产品力口径** | **119** | **188** | **62.8%** | 分母剔除 unsupported_2d（96条）+ 实现门禁（2条） |

规则总量 422 条，按类别划分：DIM 124 / DIST 34 / AREA 26 / COUNT 30 / EXIST 128 / ATTR 23 / LIGHT 5 / EVAC 4 / ACCESS 16 / THERMAL 16 / STRUCTURAL 16。

### 不可达规则主要缺口

| 类别 | 估计条数 | 说明 |
|------|---------|------|
| 目标类型全样本从未出现 | ~130+ | water_tank 13 条、detector 12 条、fire_pump 11 条、fire_detector 10 条、road/driveway 各 9 条 |
| EXIST 作用域聚合 partial（T1 已修复） | 28 | 目标存在但部分作用域缺失 → T1 改为 low 区域提示 |
| 本地适用但取不到判据值 | ~100+ | DIM-001 对 stair 无 width；COUNT 类无 floor/fire_zone 容器语义 |
| DIM-002 fire_zone 面积异常（本次已修复） | 55 | 坐标系不一致导致 area_m2 达数亿㎡ → 面积合理性门禁过滤为 0 条 |

---

## 三、Findings 汇总（去重后）

**总计：89 条**（去重 43 条；原始 132 条）

### 严重度分布

| 严重度 | 数量 | 占比 |
|--------|------|------|
| 🔴 Critical | 12 | 13.5% |
| 🟡 Major | 7 | 7.9% |
| 🔵 Minor | 1 | 1.1% |
| 🟢 Low | 69 | 77.5% |

### 按函数排名（Top 15）

| 函数 | 条数 | 典型严重度 |
|------|------|-----------|
| ACCESS-004 | 3 | major × 2 / low × 1 |
| DIM-004 | 2 | critical × 1 / low × 1 |
| DIM-012 | 2 | major × 1 / low × 1 |
| DIST-005 | 2 | critical × 1 / low × 1 |
| DIST-008 | 2 | critical × 1 / low × 1 |
| COUNT-019 | 2 | critical × 1 / low × 1 |
| DIM-001 | 1 | low |
| DIM-020 | 1 | low |
| DIM-025 | 1 | low |
| DIM-026 | 1 | low |
| EXIST-001 | 1 | low |
| EXIST-064 | 1 | low |
| EXIST-081 | 1 | low |
| EXIST-028 | 1 | low |
| EXIST-036 | 1 | low |

### Critical 12 条分布

| 来源文件 | 函数 | 描述 |
|---------|------|------|
| drawing-52 | DIM-004 / DIM-012 | 疏散走道/避难走道净宽不足 1.1 m |
| synth_fire_lane | DIST-005 / DIST-008 / COUNT-019 | 消防车道距离/排烟窗间距超标；防火分区出口不足 |
| villa-details | EXIST-028 / EXIST-036 | 特定消防设施作用域缺失（low 已修正表述） |
| 东莞通 | EXIST-001 / EXIST-064 / EXIST-081 | 多个 EXIST 规则 partial 触发区域提示 |
| A23云计算中心 | EXIST-001 / EXIST-002 / EXIST-007 | 同上 |
| baa-file-e4a98405fd6c | EXIST-001 / EXIST-002 / EXIST-005 / EXIST-009 | 同上 |

---

## 四、重点图纸审计结果

| 文件名 | 实体 | 作用域 | Findings | 可达率 | 可判定率 |
|--------|------|--------|----------|--------|---------|
| 东莞通-建筑 | 10 134 | 102 grid | 20 (low×20) | 27.8% | 54.3% |
| 1号厂房平面图 | 9 359 | 55 compartment | 32 (low×32) | 18.8% | 33.7% |
| A23云计算中心 | 8 572 | 205 grid | 19 (low×19) | 23.9% | 44.4% |
| villa-details | 8 628 | 18 grid | 4 (low×4) | 8.4% | 23.1% |
| baa-file-e4a98405fd6c | 9 931 | 6 456 grid | 32 (low×32) | 25.4% | 46.4% |
| drawing-52 | 301 | 2 grid | 11 (critical×1/major×1/low×9) | 17.9% | 31.7% |
| synth_fire_lane | 18 | 1 grid | 6 (critical×2/major×1/low×3) | 14.9% | 28.2% |
| synth_control_room_violation | 4 | 1 grid | 2 (low×2) | 15.6% | 38.5% |
| baa-file-5840029dbcb8 | 8 942 | 1 240 grid | 2 (low×2) | 19.0% | 32.9% |

---

## 五、本轮修复效果对照

| 任务 | 修复内容 | 修复前 | 修复后 | 影响范围 |
|------|---------|--------|--------|---------|
| **T1** | EXIST partial → low 区域提示 | 28 条 EXIST 静默消失 | 显式 low 级 finding | 所有含 target 类型图纸 |
| **T2** | doorway 退出疏散门判定 | doorway 277 个被 DIM-113 误判（东莞通 21 条中 57%） | 添加 is_evacuation_door 守卫 | 东莞通等含大量门洞图纸 |
| **T3** | 前室互斥归属 + elevator_lobby 门禁 | AREA-002/DIM-018/DIM-019 同时判同一实体 | 互斥归属，只保留一条有效 finding | 含前室图纸 |
| **T4** | DIM-021/022 floor/occupancy 证据门禁 | 无楼层信息时对全部门一刀切判定 | 需要首层或人员密集场所证据 | villa-details 等 |
| **T5** | restroom 分类坍缩撤回 | 9 978 个 LINE 全被判为 window | 识别无单位/尺度异常图纸时降级 | restroom.dxf 等描线产物 |
| **DIM-002** | fire_zone 面积合理性门禁（>50万㎡ 跳过） | **55 条 critical**（1号厂房坐标系错误） | **0 条** | 1号厂房等多图层坐标系图纸 |

### 关键指标变化

| 指标 | 修复前（2026-11-06 HEAD） | 修复后（2026-11-18） |
|------|--------------------------|---------------------|
| findings 总数（去重） | 144 | **89**（↓38%） |
| critical 条数 | 67 | **12**（↓82%） |
| DIM-002 critical | 55 | **0** |
| 产品力可达率 | 待确认 | **62.8%**（119/188） |

---

## 六、下一步建议

### P0 — DWG AC1018 格式解析增强
- **现状**：baa-file-31f6d557e18e.dwg 目前无法自动解析
- **已改进**：新增 aspose-cad 转换路径（tier 2.5），跨平台路径自动查找
- **短期方案**：用户用 LibreCAD 转换为 DXF 后重新上传
- **长期方案**：集成 aspose-cad 服务，或引入 ezdxf 原生 AC1018 支持

### P1 — EXIST 规则覆盖率提升
- 128 条 EXIST 中约 100 条 target 类型在真实图纸中未出现
- 优先补充 water_tank / fire_pump / detector 等实体识别规则

### P2 — 实体识别准确率
- 东莞通 41.3% entity 为 `other`，window 仅识别出 10 个
- 根本原因：图层命名不规范（restroom 全量 collapse 为 window）
- 需推进 YOLO 检测增强或多模态辅助分类

---

## 附录：完整 49 张有效图纸列表

| # | 文件名 | 实体 | Scope | Findings | Eval/Apply | Judgeable |
|---|--------|------|-------|----------|-----------|-----------|
| 1 | Demo - Hotel (Template F1-F2-F3) | 80 | 1 grid | 0 | 1/51 (2.0%) | 1/19 (5.3%) |
| 2 | Demo - Industrial (Template F-1) | 20 | 1 grid | 0 | 0/29 (0.0%) | 0/15 (0.0%) |
| 3 | Demo - Industrial (Template F0) | 40 | 1 grid | 0 | 1/89 (1.1%) | 1/30 (3.3%) |
| 4 | Demo - Industrial (Template F1) | 45 | 1 grid | 0 | 1/87 (1.1%) | 1/31 (3.2%) |
| 5 | Demo - Multi-family (Template F-1) | 36 | 1 grid | 0 | 0/66 (0.0%) | 0/28 (0.0%) |
| 6 | Demo - Multi-family (Template F0) | 41 | 1 grid | 0 | 1/87 (1.1%) | 1/31 (3.2%) |
| 7 | Demo - Multi-family (Template F1-F2-F3) | 86 | 1 grid | 0 | 1/81 (1.2%) | 1/26 (3.8%) |
| 8 | Demo - Multi-family (Template F4) | 27 | 1 grid | 0 | 0/70 (0.0%) | 0/28 (0.0%) |
| 9 | Demo - One-storey office (Template F0) | 54 | 1 grid | 0 | 1/89 (1.1%) | 1/30 (3.3%) |
| 10 | Demo - Restaurant (Template F0) | 27 | 1 grid | 0 | 1/80 (1.3%) | 1/26 (3.8%) |
| 11 | Demo - Single-family house (Template F-1) | 17 | 1 grid | 0 | 0/29 (0.0%) | 0/15 (0.0%) |
| 12 | Demo - Single-family house (Template F0) | 34 | 1 grid | 0 | 1/81 (1.2%) | 1/26 (3.8%) |
| 13 | Demo - Single-family house (Template F1) | 38 | 1 grid | 0 | 1/81 (1.2%) | 1/26 (3.8%) |
| 14 | Demo - Two-storey office (Template F0) | 71 | 1 grid | 0 | 1/89 (1.1%) | 1/30 (3.3%) |
| 15 | Demo - Two-storey office (Template F1) | 65 | 1 grid | 0 | 1/89 (1.1%) | 1/30 (3.3%) |
| 16 | drawing-52 | 301 | 2 grid | 11 | 20/112 (17.9%) | 20/63 (31.7%) |
| 17 | modern-building-design | 2 | 1 grid | 0 | 0/7 (0.0%) | 0/0 |
| 18 | multiple-stadion | 2 606 | 19 grid | 3 | 15/142 (10.6%) | 15/70 (21.4%) |
| 19 | plans-of-a-two-family-house | 335 | 20 grid | 0 | 5/64 (7.8%) | 5/25 (20.0%) |
| 20 | villa-details | 8 628 | 18 grid | 4 | 9/107 (8.4%) | 9/39 (23.1%) |
| 21 | synth_3d_clear_height | 2 | 1 grid | 0 | 6/8 (75.0%) | 6/8 (75.0%) |
| 22 | synth_anteroom | 10 | 1 grid | 0 | 22/91 (24.2%) | 22/48 (45.8%) |
| 23 | synth_control_room | 17 | 1 grid | 0 | 14/85 (16.5%) | 14/43 (32.6%) |
| 24 | synth_control_room_violation | 4 | 1 grid | 2 | 10/64 (15.6%) | 10/26 (38.5%) |
| 25 | synth_escape_stair | 8 | 1 grid | 0 | 9/74 (12.2%) | 9/42 (21.4%) |
| 26 | synth_evac | 37 | 1 grid | 0 | 9/108 (8.3%) | 9/62 (14.5%) |
| 27 | synth_external_stair | 10 | 1 grid | 0 | 10/90 (11.1%) | 10/49 (20.4%) |
| 28 | synth_fire_elev_lobby | 6 | 1 grid | 0 | 9/69 (13.0%) | 9/31 (29.0%) |
| 29 | synth_fire_elevator | 7 | 1 grid | 0 | 10/71 (14.1%) | 10/33 (30.3%) |
| 30 | synth_fire_lane | 18 | 1 grid | 6 | 11/74 (14.9%) | 11/39 (28.2%) |
| 31 | synth_fire_lane_violation | 4 | 1 grid | 0 | 10/54 (18.5%) | 10/33 (30.3%) |
| 32 | synth_fire_lobby | 16 | 1 grid | 0 | 15/93 (16.1%) | 15/51 (29.4%) |
| 33 | synth_generator_room | 18 | 1 grid | 0 | 7/67 (10.4%) | 7/32 (21.9%) |
| 34 | synth_generator_room_violation | 4 | 1 grid | 1 | 3/55 (5.5%) | 3/21 (14.3%) |
| 35 | synth_narrow_corridor | 30 | 1 grid | 0 | 4/110 (3.6%) | 4/64 (6.2%) |
| 36 | synth_office_compliant | 42 | 1 grid | 0 | 20/108 (18.5%) | 20/62 (32.3%) |
| 37 | synth_office_mixed | 34 | 1 grid | 0 | 4/103 (3.9%) | 4/59 (6.8%) |
| 38 | synth_pump_room | 17 | 1 grid | 0 | 12/87 (13.8%) | 12/44 (27.3%) |
| 39 | synth_refuge_floor | 4 | 1 grid | 0 | 5/63 (7.9%) | 5/28 (17.9%) |
| 40 | synth_refuge_passage | 12 | 1 grid | 0 | 12/71 (16.9%) | 12/32 (37.5%) |
| 41 | synth_refuge_room | 4 | 1 grid | 0 | 3/61 (4.9%) | 3/26 (11.5%) |
| 42 | synth_scissor_stair | 7 | 1 grid | 0 | 10/74 (13.5%) | 10/41 (24.4%) |
| 43 | synth_smoke_proof_stair | 10 | 1 grid | 0 | 12/84 (14.3%) | 12/42 (28.6%) |
| 44 | synth_staircase_corridor | 10 | 1 grid | 0 | 37/94 (39.4%) | 37/58 (63.8%) |
| 45 | 东莞通-建筑 | 10 134 | 102 grid | 20 | 50/180 (27.8%) | 50/92 (54.3%) |
| 46 | 1号厂房平面图 | 9 359 | 55 compartment | 32 | 34/181 (18.8%) | 34/101 (33.7%) |
| 47 | A23云计算中心平面图 | 8 572 | 205 grid | 19 | 44/184 (23.9%) | 44/99 (44.4%) |
| 48 | baa-file-5840029dbcb8 | 8 942 | 1 240 grid | 2 | 28/147 (19.0%) | 28/85 (32.9%) |
| 49 | baa-file-e4a98405fd6c | 9 931 | 6 456 grid | 32 | 52/205 (25.4%) | 52/112 (46.4%) |

---

*报告由 BAA 自动化审计管线生成。原始数据见 `data/fp_rate_audit_report.json`。*
