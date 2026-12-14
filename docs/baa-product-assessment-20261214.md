# BAA 产品力评估（2026-12-14 · 基于 HEAD b34a72a 实测）

> 口径：只采信仓库代码可复现的实测输出。本轮为**评估与取证**，不含代码改动。
> 样本：`scripts/fp_rate_audit.py` 全量基线（1829 张图纸，生产等价判定），
> 分 6 批前台运行（`python -u scripts/fp_rate_audit.py`），日志
> `data/full_baseline_head_20261214.log`（gitignored）。
> 旧报告（`docs/baa-product-assessment-20261209.md`）保留不动，本文件不覆盖其结论。

---

## 1. 结论

### 1.1 产品力总览（12/09 → 12/14）

| 指标 | 12/09 基线 | 当前 HEAD 实测 | 变化 |
|---|---|---|---|
| 规则可达性（适用/总规则） | 361/422 = 85.5% | **361/422 = 85.5%** | 持平 |
| 实际判定可达（判定/适用，并集） | 253/361 = 70.1% | **276/361 = 76.5%** | **+6.4pp** |
| count 判定率 | 41.4% | **58.6%** | **+17.2pp** |
| electrical 判定率 | 13.3% | **93.3%** | **+80.0pp** |
| thermal 判定率 | 50.0% | **57.1%** | +7.1pp |
| dist 判定率 | 31.2% | **31.2%** | 持平（样本限制） |

**核心结论**：判定率从 70.1% 提升至 76.5%（+6.4pp），主要贡献为
COUNT 修复（12-13 假适用分母 + META 单位门禁，count 41.4%→58.6%）与
电气口径改善（electrical 13.3%→93.3%）。12-13/12-14 的几何门禁与
DWG 魔数修复在真实基线中生效（corrupt_geometry 剔除 116 条）。

### 1.2 样本有效性（1829 张）

| 类别 | 数量 | 说明 |
|---|---|---|
| 有效判定（[OK]） | 779 | 参与判定 |
| 无效（[INVALID]） | 147 | empty_stub 30 / parse_failed 1 / **corrupt_geometry 116** |
| 跳过（[SKIP]） | 850 | 电气/结构/暖通/非平面图无疏散语义 |
| 解析失败（[FAIL]） | 53 | DXF 解析失败（既有） |

> corrupt_geometry=116 与 12-13 预测完全吻合（15 簇 116 条记录），
> 证明几何门禁在真实基线中按预期剔除坐标损坏样本。

---

## 2. 短板根因（本轮取证）

### 2.1 DIST 判定率 31.2%（最大短板，样本覆盖限制）

- **未判定 21 条**（DIST-002/006/012/013/015-032），全部因目标实体类型
  在图纸中缺失：fire_department_connection 缺 81 图、siamese_connection
  缺 80、bedroom 缺 73、car/parking_space 缺 73、water_tank 缺 72 等。
- 语义层识别规则完整（block_semantics.py 有 SMOKE_DETECTOR/WATER_TANK/
  SIAMESE 映射，classify.py 有 pump_room/parking_space 等），**非识别缺口**。
- 真实图纸已产出 fire_hydrant=25、indoor_hydrant=32、siamese_connection=3、
  water_tank=2、smoke_detector=13，但配对实体稀疏，多数图纸无成对实体。
- **baa-file-e4a98405fd6c.dwg**（fire_hydrant=20）：hydrant 跨度
  x=1.51e9mm/y=1.36e9mm，全图跨度 8.18e9mm（8184km），为 CGCS2000
  大地坐标混局部坐标，坐标基准分裂。`_dist_coord_span_reliable` 的 5km
  门禁正确拒绝（距离不可信），属**正确的既有行为**，非缺陷。
- **结论**：DIST 提升需引入含室外消防设施/探测器/广播成对实体的真实
  图纸样本，属样本扩展，非代码修复。

### 2.2 THERM 判定率 57.1%（样本覆盖限制）

- **未判定 6 条**（THERM-008/009/010/011/014/015），全部因目标类型缺失：
  exterior_wall 缺 188 图、facade 缺 89、window_insul 缺 22、insulation 缺 21。
- 生产路径完整（Phase 60/61/63 突破，exterior_wall/window_insul/wall_insul
  属性注入），真实图纸已产出 exterior_wall=44、insulation=3，但多数图纸
  未用 EXTERIOR_WALL 图层命名外墙。
- **结论**：THERM 提升需引入含保温层/外墙热工标注的图纸样本。

### 2.3 COUNT 判定率 58.6%（已修复，剩余样本限制）

- 未判定 11 条（COUNT-002/005/008/013/015/017/021/022/024/025/029），
  缺失目标类型：exit 缺 312 图、safety_exit 缺 213、staircase 缺 212、
  exit_door 缺 210、fire_zone 缺 101。
- fire_zone 识别正常（真实图纸 4 张产出，含 1号厂房 55 个假分区已由
  几何门禁剔除）。剩余未判定为样本覆盖限制（图纸无防火分区图层）。

---

## 3. 结论与建议

1. **判定率 76.5%**（+6.4pp），COUNT/电气修复生效，产品力持续提升。
2. **DIST/THERM/COUNT 剩余短板全部为样本覆盖限制**（判据载体在真实图纸
   中不可得或坐标不可信），非代码缺陷。
3. **无新增高价值可验证代码增量**：dist/thermal 需新样本，count 已修复，
   hydrant 坐标门禁为正确既有行为。按 11-17 工作纪律，建议停在此处，
   待引入含室外消防/保温标注的真实图纸后再推进。

## 4. 复现方式

```bash
# 全量基线（分 6 批，每批约 300 张，前台运行）
python -u scripts/fp_rate_audit.py > data/full_baseline_head_20261214.log

# 判定率并集（需 coverage 字段，来自增量 JSON）
python -c "import json; d=json.load(open('data/fp_rate_audit_report.json',encoding='utf-8')); v=[x for x in d if x.get('valid',True) and not x.get('skipped') and x.get('coverage')]; a=set(); e=set(); [a.update(x['coverage']['applicable_func_ids']) or e.update(x['coverage']['evaluated_func_ids']) for x in v]; print(len(e),'/',len(a), f'{len(e)/len(a):.1%}')"
```
