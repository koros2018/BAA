# 坐标尺度爆炸几何门禁修复报告（2026-12-13）

## 1. 问题与根因

样本「1号厂房平面图（替换：回复预算意见）.dwg」经转换链存入后坐标被随机放大
（无固定缩放因子，解析层不可恢复）：归一化后 LINE 长度中位数 31226.5mm、
超过 100m 的长线占 32.67%、整体跨度 9.34e9mm（9344km），n_line=6819。

损坏几何进入语义层后产出 55 个假 `fire_zone`（scope_mode="compartment"，
scope_count=55）。EXIST scope 聚合触发门槛 `threshold = len(scope_results)`
= 55 个假作用域 + 1 个未作用域桶 = 56，故产生 13 条
actual 1–8 / threshold 55–56 的 low 级 EXIST finding（entity=missing）。
这类 finding 不是规则误判，而是输入几何本身不可审查；结构性处置是在解析层
标记几何损坏、审查层拦截，不再产出任何 finding。

## 2. 修复

### 2.1 解析层（drawing_parser.py）

抽取共用 `_line_lengths()`（`_detect_source_unit` 与几何检测共用，语义不变），
新增 `_detect_geometry_corruption()`，在单位归一化之后、视图聚类之前运行
（non_plan 图幅跳过）。命中时覆盖文件头 corrupt 诊断，图元保留
（只标记不删图元）。

判定为四条件合取（归一化 mm 口径），任一单条件均不足以拦截合法图纸：

| 条件 | 阈值 | 守卫对象 |
|---|---|---|
| LINE 条数 | ≥ 50 | 小图样本不足 |
| LINE 长度中位数 | > 4000mm | 远距离多视图图纸（中位数仅 504mm） |
| >100m 长线占比 | ≥ 3% | 大平面图长墙线（合法侧恒 0） |
| 整体跨度 | > 1e8mm（100km） | 紧凑大图（如中位 29900mm 但跨度 5.23e5mm） |

### 2.2 阈值定标证据（全量扫描 1829 文件）

1776 张解析成功，gate 候选 1185 条（success 且 n_line≥50 且 scope≠non_plan）。
最终规则命中 116 条记录 / 15 个互异数值簇（疑似 15 张不同图纸重复上传）：

| 中位数(mm) | >100m 占比 | 跨度(mm) | 记录数 |
|---|---|---|---|
| 4562 | 0.179 | 7.91e9 | 8 |
| 4839 | 0.049 | 3.86e10 | 7 |
| 4873 | 0.268 | 8.30e9 | 16 |
| 5949 | 0.224 | 9.65e9 | 5 |
| 5976 | 0.282 | 3.35e10 | 5 |
| 5979 | 0.280 | 2.34e10 | 12 |
| 5979 | 0.333 | 9.65e9 | 5 |
| 8400 | 0.035 | 6.65e9 | 27 |
| 10000 | 0.366 | 6.83e10 | 6 |
| 10076 | 0.190 | 5.49e8 | 10 |
| 13000 | 0.320 | 6.00e9 | 3 |
| 29488 | 0.419 | 1.16e11 | 5 |
| 31227 | 0.327 | 9.34e9 | 1（1号厂房） |
| 44298 | 0.343 | 3.35e9 | 5 |
| 48569 | 0.452 | 8.31e9 | 1 |

合法侧间隙：中位数 >4000 的合法数值簇 frac 恒为 0、跨度 ≤1.03e7mm；
非命中侧最大跨度 7.47e9mm 的多视图图纸中位数仅 504mm、frac=0。
阈值均取双峰间隙中的保守值。语义抽验：命中簇 baa-file-101f28c758e7.dxf
语义层 rooms=353、wall 中位 32.4m，但跨度 1.16e11mm（万亿公里级）不可
物理存在，损坏判定成立。近边界 acad46 簇（中位恰 10000mm）同为本族，
新规则已命中。

### 2.3 审查层

- 生产 `review_multi_sheet` 路径此前完全不查 corrupt，本轮补齐几何门禁：
  `corrupt.geometry` 存在 → fail CORRUPT_FILE 并返回诊断。另一条路径
  （review_routes.py:498）原有 any-corrupt 门禁不动。
- 审计 `fp_rate_audit.run_review()` 插入同口径门禁：`valid=False`、
  `content_validity="corrupt_geometry"`、findings=[]、coverage 全零
  （镜像 P2-6 空壳门禁形状，聚合时被排除出基线统计）。

### 2.4 审计只按 geometry 拦截的理由

文件头 `is_likely_corrupt` 只读前 1024 字节查 DXF 文本头，DWG 二进制必然
缺失 → ≥10240B 的 DWG 全部被误判 corrupt（扫描确认 24/25 个 DWG）。
若审计镜像生产第一路径的 any-corrupt 门禁，会误杀全部 DWG 覆盖样本。
故审计与生产第二路径均只按 geometry 几何证据拦截，文件头口径维持既有行为。

## 3. 验证

1. 合成探针（mm/米制爆炸 DXF）：解析器标记 corrupt.geometry、审计
   valid=False 均触发；正常图放行。
2. 15 簇代表文件逐个跑审计 `run_review`：全部
   valid=False / corrupt_geometry / findings=0（含 1号厂房、A1水消防、
   A1气体灭火等命名真实图）。
3. 对照组正常多视图 DWG（baa-file-0951e6c2f743.dwg、
   baa-file-5840029dbcb8.dwg）：仅文件头误判、无 geometry 标记，放行。
4. 新增单测 [test_geometry_corruption.py](file:///D:/OpenClawData/BAA/src/tests/test_geometry_corruption.py)
   13 个（函数层 8 + 解析集成 3 + 审计门禁 2）；与单位归一化、P121 分类器
   合跑 81 passed。
5. 全量单测：4218 passed, 28 skipped（165s）。基线环境缺 `mcp.server`
   模块的 test_mcp_server.py 隔离（`--ignore`），属既有环境问题，与本次
   改动无关；baa-py312 venv 已定位（D:\APPstore\miniconda3\envs\baa-py312）
   但未装 pytest。
6. 真实图纸基线 `pytest -m real_drawing`：10 failed / 6 passed。已用
   `git stash` 在未改代码上复跑，结果完全相同（同一断言
   baa-file-03d862eba9e3.dxf dimension expected 479±143 actual 199），
   定性为既有漂移，非本轮回归（技能文档「预期 8 passed」已过时）。

## 4. 审计基线影响口径

全量审计重跑（串行 1829 文件约 8800s）未实跑；以扫描枚举作精确预测：
116 条记录由 valid 转为 invalid（corrupt_geometry），退出基线分母。
旧 JSON（1140 条）与当前 `_drawings()`（1829 文件）定义不一致，不可
直接比总数；后续重跑时应以新产出 JSON 为基线，并核对 116 条是否吻合。

## 5. 备案（本轮不修）

1. **DWG 文件头误判**：`is_likely_corrupt` 对全部 DWG（≥10KB）判
   corrupt=True。生产第一路径（review_routes.py:498）仍会以文件头理由
   拒绝 DWG，属既有行为；本轮第二路径与审计只按几何证据拦截。
   修复方向：DWG 应改按魔数/解析成功判定，单独一轮处理。
2. **坐标本身不可恢复**：损坏族为转换链存入件，随机放大无固定因子，
   门禁拦截即既定处置，不做坐标修复。
3. **COUNT-003 语义错配**：维持备案，不在本轮范围。
