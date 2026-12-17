"""报告质量修复测试：施工图审查报告自动项实际执行判定。

覆盖候选 13 D（2026-12-17）修复：
- 自动检查项 status 反映真实判定结果（有 FAIL → FAIL；有 PASS → PASS；
  无匹配 → PENDING），而非仅凭 func_id 存在标 PASS（此前虚高）。
"""

import os
import sys
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

import pytest
from fastapi.testclient import TestClient

from src.api.baa_api import app, API_KEYS
from src.baa_engine.atomic_functions import FuncResult, Severity

client = TestClient(app)
os.environ["BAA_API_KEY"] = "test-report-key"
API_KEYS.add("test-report-key")

_AUTH = {"Authorization": "Bearer test-report-key"}


def _mock_parse_result():
    r = MagicMock()
    r.success = True
    r.error = None
    r.primitives = []
    r.dimensions = []
    return r


def _func_result(fid, result):
    return FuncResult(
        func_id=fid,
        func_name=fid,
        clause_id="TEST",
        operator=">=",
        threshold=1.0,
        actual=0.5,
        result=result,
        delta=-0.5,
        severity=Severity.CRITICAL,
        entity_id="e1",
        entity_type="door",
    )


def _patch_engine(entities, chained_results):
    """mock 引擎：解析返回 entities，execute_chained 返回 chained_results。"""
    import src.api.baa_api as baa_api

    parse_result = _mock_parse_result()
    registry = MagicMock()
    registry.execute_chained = MagicMock(
        side_effect=lambda fids, e: {fid: chained_results.get(fid) for fid in fids}
    )

    def _apply():
        baa_api._drawing_parser = MagicMock()
        baa_api._drawing_parser.parse = MagicMock(return_value=parse_result)
        baa_api._semantic_analyzer = MagicMock()
        baa_api._semantic_analyzer.analyze = MagicMock(
            return_value={"entities": entities, "relations": []}
        )
        baa_api._func_registry = registry

    return _apply


def test_report_file_not_found():
    """file_id 不存在 → 404。"""
    with patch("src.api.baa_api.get_file_path", return_value=None):
        resp = client.post(
            "/api/v1/construction-review/report",
            json={"file_id": "baa-file-nonexistent"},
            headers=_AUTH,
        )
    assert resp.status_code == 404
    assert resp.json()["detail"]["status"] == "error"


def test_report_auto_item_fail_reflected():
    """自动项 func_id 判定 FAIL → status=FAIL（此前虚高为 PASS）。"""
    entities = [{"id": "door_001", "type": "door", "bbox": {"width": 0.9}}]
    # 所有自动项 func_id 均 FAIL（模拟违规图纸）
    from src.baa_engine.spec_data import get_construction_review_items

    auto_items = get_construction_review_items(check_method="auto")
    chained = {
        i["func_id"]: _func_result(i["func_id"], "FAIL")
        for i in auto_items
        if i.get("func_id")
    }
    apply = _patch_engine(entities, chained)

    with (
        patch("src.api.baa_api.get_file_path", return_value="/tmp/test.dxf"),
        patch("src.api.baa_api._drawing_parser") as mock_dp,
        patch("src.api.baa_api._semantic_analyzer") as mock_sa,
    ):
        apply()
        mock_dp.parse = MagicMock(return_value=_mock_parse_result())
        mock_sa.analyze = MagicMock(
            return_value={"entities": entities, "relations": []}
        )
        resp = client.post(
            "/api/v1/construction-review/report",
            json={"file_id": "baa-file-test"},
            headers=_AUTH,
        )

    assert resp.status_code == 200, resp.text
    data = resp.json()
    auto_statuses = {i["item_id"]: i["status"] for i in data["items"] if i["check_method"] == "auto"}
    # 有 func_id 的自动项应反映 FAIL（非全 PASS 虚高）
    assert any(s == "FAIL" for s in auto_statuses.values()), auto_statuses
    assert data["passed"] < data["total_items"]


def test_report_auto_item_pass_reflected():
    """自动项 func_id 判定 PASS → status=PASS。"""
    entities = [{"id": "door_001", "type": "door", "bbox": {"width": 0.9}}]
    from src.baa_engine.spec_data import get_construction_review_items

    auto_items = get_construction_review_items(check_method="auto")
    chained = {
        i["func_id"]: _func_result(i["func_id"], "PASS")
        for i in auto_items
        if i.get("func_id")
    }
    apply = _patch_engine(entities, chained)

    with (
        patch("src.api.baa_api.get_file_path", return_value="/tmp/test.dxf"),
        patch("src.api.baa_api._drawing_parser") as mock_dp,
        patch("src.api.baa_api._semantic_analyzer") as mock_sa,
    ):
        apply()
        mock_dp.parse = MagicMock(return_value=_mock_parse_result())
        mock_sa.analyze = MagicMock(
            return_value={"entities": entities, "relations": []}
        )
        resp = client.post(
            "/api/v1/construction-review/report",
            json={"file_id": "baa-file-test"},
            headers=_AUTH,
        )

    assert resp.status_code == 200, resp.text
    data = resp.json()
    auto_statuses = {i["item_id"]: i["status"] for i in data["items"] if i["check_method"] == "auto"}
    assert any(s == "PASS" for s in auto_statuses.values()), auto_statuses
