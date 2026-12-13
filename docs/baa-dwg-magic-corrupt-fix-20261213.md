# DWG 文件头误判修复报告（2026-12-13）

承接 [baa-geometry-corruption-fix-20261213.md](baa-geometry-corruption-fix-20261213.md)
第 5 节备案第 1 项，本轮单独处理。

## 1. 问题

`is_likely_corrupt`（drawing_classifier.py）只按 DXF 文本头判定：
前 1024 字节无 SECTION/HEADER 且文件 ≥10000B → corrupt。DWG 是二进制
容器（文件头为 AC10xx 版本码），必然没有文本头，故 ≥10KB 的 DWG 全部
被误判 corrupt（扫描确认 24/25 个）。生产第一审查路径
（review_routes.py:498）的 any-corrupt 门禁对 corrupt 直接 fail
CORRUPT_FILE，即该路径拒绝全部 DWG；第二路径与审计只按几何证据拦截，
不受影响。

## 2. 修复

`is_likely_corrupt` 在文本头检查之前增加 DWG 魔数分支：前 6 字节匹配
`AC10\d\d`（AC1009/1012/1014/1015/1018/1021/1024/1027/1032 等版本码，
含未来版本）即视为有效二进制容器，返回
`{corrupt: False, recoverable: True}`，不再按大小追加占位判定。

安全性：魔数放行只是文件头启发式，内容真实性仍由解析层兜底——
解析失败且零图元时 parse() 照常报错；坐标尺度爆炸另由上轮几何门禁
（corrupt.geometry）拦截。DXF 文本判定（缺 SECTION 的大文本文件、
小文件结构完整性）逻辑不变。

连带更新上轮三处已过时注释（drawing_parser 几何覆盖注、
review_routes 第二路径门禁注、fp_rate_audit 门禁注），行为不变：
审计仍只按几何证据剔除，不镜像 any-corrupt。

## 3. 验证

1. 新增回归单测 3 个（[test_p121_drawing_classifier.py](file:///D:/OpenClawData/BAA/src/tests/test_p121_drawing_classifier.py)
   TestCorruptDetection）：9 个已知 DWG 版本码大文件放行、小体积
   魔数文件放行、纯文本 AC10xx 开头假文件由解析层兜底（文件头层放行）。
2. 定向：Corrupt 组 9 passed；几何门禁 + 单位归一化 25 passed。
3. 真实样本探针：data/files 25 个 DWG 文件头判定 corrupt 0/25
   （修复前 24/25）；正常多视图 DWG（0951、5840）解析 success、
   corrupt=False、图元 48376/46201；1号厂房仍 corrupt=True 且
   geometry=True（上轮几何门禁不受影响）。
4. 全量单测：4221 passed, 28 skipped, 0 failed（较上轮 +3 为本轮新测）。
   test_mcp_server.py 因基线环境缺 mcp.server 隔离，与上轮同（既有问题）。

## 4. 备案（剩余）

1. COUNT-003 语义错配：维持备案，不在本轮范围。
2. 全量审计基线重跑（验证 116 条预测）：串行长时任务，待排期单独执行；
   旧 JSON 与当前 `_drawings()` 定义不一致，重跑后应以新产出为基线。
