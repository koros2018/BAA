# 房间管线两处 O(n²) 邻域判定修复（2026-11-17）

> 目标：解决 heavy DWG 单图审计耗时的性能债。**不调整任何判据/阈值**，改动前后
> 逐实体、逐房间、逐抑制记录、逐关系全量比对。
>
> 口径：临时脚本与快照全部放在系统临时目录，用完即删，不进入仓库。

---

## 1. 前提校正：原定位的 36min 已不再复现

原定位（[post-merge-audit-20261109.md](file:///d:/OpenClawData/BAA/docs/post-merge-audit-20261109.md) §3）：

- `_split_t_junctions` 1081.8s（51%）、`_build_planar_graph` 867.8s（41%）、
  analyze 合计 2128.5s ≈ 36min。

在 HEAD（`03c4d5e`）用同一份 heavy DWG（`baa-file-5840029dbcb8.dwg`，与
`baa-file-b042e240337a.dwg` SHA-256 相同，46,201 原始图元）实测：

| 阶段 | 2026-11-09 定位 | 本次 HEAD 基线 |
|---|---|---|
| `_split_t_junctions` | 1081.8s | **2.42s** |
| `_build_planar_graph` | 867.8s | **0.45s** |
| `SemanticAnalyzer.analyze` | 2128.5s | **111.92s** |

结论：这两处热点已由 `cf74680`（空间网格/DDA 索引）修复，36min 的定位数据过期。
但 analyze 仍有 **112s**，是单图审计的最大剩余耗时，需重新定位。

---

## 2. 重新定位（cProfile，heavy DWG）

改动前 analyze 260.07s（profiler 开销，下同）：

| 热点 | 累计耗时 | 调用量 |
|---|---|---|
| `_suppress_implausible_rooms` D/E | 193.20s（自身 79.59s） | `_point_in_polygon` **31,076,192 次**（60.37s） |
| `_extract_closed_polyline_rooms` | 49.98s（自身 32.07s） | `max` 64,496,004 次、`min` 32,496,310 次 |
| `_split_t_junctions` | 4.04s | — |
| `_build_planar_graph` | 1.31s | — |

两处都是「对每个大空间/每个闭合多段线，遍历全部已收集对象」的 O(n²) 邻域判定：

1. D/E 容器/空壳判定：每个 bbox≥50㎡ 的空间都遍历全部 `spatial` + `texts` 做射线法。
2. 闭合多段线提取：每个候选房间与全部已收房间做 bbox 重叠比（>0.8 判重）。

---

## 3. 改动 1：D/E 判定的中心点网格（commit `b486556`）

[room.py `_suppress_implausible_rooms`](file:///d:/OpenClawData/BAA/src/baa_engine/semantic_analyzer/room.py#L2664-L2691)

- `spatial` 按 bbox 中心点插入 5m 网格；`texts` 先过滤为「含房间名关键词」的标注，
  再按中心点插入另一张 5m 网格。
- 每个大空间只查询其多边形 bbox 覆盖 cell 内的候选，再做原 `_point_in_polygon`。

**等价性**（不放宽/收紧任何判定）：

- 中心点落在多边形内 ⟹ 必落在多边形 bbox 内 ⟹ 必与 bbox 共享 cell。候选集是
  原全量集合的超集，射线法这一步逐点结果不变。
- 不含房间名关键词的标注即使落在多边形内，也不会进入 `labels`（原实现的射线法
  结果被直接丢弃），属纯冗余计算。
- `core_inside` 是计数、`labels` 是集合，均与遍历顺序无关。

**效果**：heavy analyze **111.92s → 27.87s**。

---

## 4. 改动 2：闭合多段线 bbox 去重网格（commit `b486556`）

[room.py `_extract_closed_polyline_rooms`](file:///d:/OpenClawData/BAA/src/baa_engine/semantic_analyzer/room.py#L3001-L3009)

- 已收房间按 bbox 覆盖的 5m cell 建索引；新候选只与同 cell 的已收房间比较。
- 重叠比公式、`> 0.8` 阈值、插入顺序、外框剔除逻辑全部未改。

**等价性**：重叠比 >0.8 ⟹ 重叠面积 >0 ⟹ 两 bbox 相交 ⟹ 必共享至少一个 cell，
因此同 cell 候选覆盖了所有可能判重的房间；比较公式逐字保留，浮点结果一致。

**效果**：heavy analyze **27.87s → 16.66s**（两次复测 16.66s / 16.70s）；
`_extract_closed_polyline_rooms` 自身 11.71s → **0.28s**。

---

## 5. 等价性验证（六图全量比对）

比对字段：全部 entity id 集合、room/corridor 的 id/type/bbox/area/point_count/
closed/clear_width/length、`room_suppressions` 全量记录、relation 三元组。

| 图纸 | 基线 analyze(s) | 优化后(s) | entities | rooms | suppressions | relations | 比对 |
|---|---|---|---|---|---|---|---|
| heavy DWG | 111.92 | **16.66** | 8,999 | 3,502 | 3,746 | 3,078 | **SAME** |
| multiple-stadion | 1.575 | 1.459 | 2,606 | 50 | 75 | 2,015 | **SAME** |
| plans-of-a-two-family-house | 1.118 | 1.246 | 1,101 | 30 | 21 | 3,935 | **SAME** |
| villa-details | 2.862 | 2.961 | 8,628 | 25 | 28 | 5,021 | **SAME** |
| mosque-detail | 1.059 | 1.003 | 86 | 0 | 0 | 76 | **SAME** |
| Demo - Hotel | 0.136 | 0.129 | 169 | 0 | 0 | 146 | **SAME** |

小图 ±0.1s 为进程噪声，所有计数与逐条内容完全一致。

逐项隔离验证：

- 基线 vs 改动 1 后：六图 SAME。
- 改动 1 后 vs 改动 2 后：六图 SAME。

即每一项改动单独落地都保持输出不变。

---

## 6. 测试

- 房间/分类专项：`test_room_geometry_integrity` + `test_p109_room_type_infer` +
  `test_p121_drawing_classifier`：**92 passed**。
- 全量：**3195 passed, 28 skipped, 22 deselected**（158.39s）。

---

## 7. 未改动与剩余热点

- 判据与阈值（`_MIN_ROOM_AREA_MM2`、`_MAX_ROOM_AREA_MM2`、`_MIN_SHORT_EDGE_MM`、
  `_MIN_AREA_TO_BBOX_RATIO`、重叠比 0.8、`_ROOM_CONTAINER_MIN_AREA_M2` 等）全部未动。
- 三项待产品方拍板的口径岔路（图框外房间、设备基础轮廓、小面积管井）未触碰。
- 优化后 heavy 房间管线剩余耗时：`_sweep_and_filter` 3.71s（内含 `_split_t_junctions`
  2.33s + `_build_planar_graph` 0.64s）、`_find_faces` 0.48s、`_axis_align_merge` 0.34s、
  `_extract_closed_polyline_rooms` 0.28s；`_merge_room_sources` 的
  O(显式×派生) 比较（278,699 次）约 0.7s。
- 下一步候选：`_sweep_and_filter` 的候选面过滤；`_merge_room_sources` 的 bbox 索引。

---

## 8. 复现

```powershell
# 单图 analyze 计时 + 快照
python <temp>/snapshot.py <out_dir> heavy

# six-drawing 快照对比脚本见本轮临时目录，已随任务清理
python -m pytest src/tests/test_room_geometry_integrity.py `
  src/tests/test_p109_room_type_infer.py src/tests/test_p121_drawing_classifier.py -q
```
