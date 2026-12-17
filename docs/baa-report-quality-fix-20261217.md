# BAA 产品力提升报告 — 候选 13 D 报告质量修复（自动项实际执行判定）

- **日期**: 2026-12-17
- **提交**: `f55957a`（已推送 origin main）
- **范围**: 施工图审查报告自动检查项虚高修复（报告质量提升方向）

---

## 1. 问题

`generate_construction_review_report`（baa_api.py L1415）此前：

```python
"status": "PASS" if i["func_id"] else "PENDING",
"score": 100.0 if i["func_id"] else 0.0,
```

**仅凭 `func_id` 存在标 PASS**，未实际执行原子函数判定。所有自动检查项
（CD-011/014/015/019/024/025/027，对应 DIM-001/AREA-001/COUNT-001/DIST-001/
DIM-006/DIM-007 等）都虚高为 PASS → 报告评分失真（`passed` 恒等于
`total_items`，无法反映真实违规）。

`test_construction_review.py` 只测 `get_construction_review_items`（数据层），
未测报告端点判定逻辑，缺陷未被覆盖。

## 2. 修复

### 2.1 baa_api.py — 实际执行判定

`generate_construction_review_report` 改造：

1. 引擎未就绪（`_drawing_parser is None`）→ 503 `ENGINE_NOT_READY`
2. `get_file_path(file_id)` 查图纸，不存在 → 404
3. 解析 + 语义分析（线程池，CPU 密集）→ entities
4. 对每个自动项 `func_id`，遍历 entities 执行 `execute_chained([fid], e)`，
   收集结果：
   - 有 `FAIL` → `status="FAIL"`
   - 有 `PASS` → `status="PASS"`
   - 无匹配 → `status="PENDING"`
5. 解析/分析失败 → 返回 PENDING（不阻塞报告生成，记录 warning）

### 2.2 test_report_quality.py — 新增 3 条测试

- `test_report_file_not_found`：file_id 不存在 → 404
- `test_report_auto_item_fail_reflected`：自动项 func_id 判定 FAIL → status=FAIL
  （此前虚高为 PASS）
- `test_report_auto_item_pass_reflected`：自动项 func_id 判定 PASS → status=PASS

## 3. 验证

`python -m pytest src/tests -q --ignore=src/tests/test_mcp_server.py`
→ **4325 passed**（原 4322 + 新增 3 条报告质量测试），无回退。

## 4. 结论

报告自动检查项现在反映真实判定结果：违规图纸的 CD 项标 FAIL、合规标 PASS、
无匹配实体标 PENDING。报告评分（`passed`/`total_items`）不再虚高，真实反映
施工图审查结果。引擎预热、图纸缺失、解析失败均有明确处理（503/404/PENDING），
不阻塞报告生成。
