"""候选 13 B2 数据缺失修复回归测试（2026-12-16）。

实证背景（94 张审计样本）：
- COUNT-029：fire_alarm/detector 实体存在但无 count 属性——
  _inject_device_counts 文档宣称覆盖 COUNT-029，语义组却缺失报警组。
  修复：新增 alarm 聚合组（图层/文本关键词或 exists 标记为证据）。
- DIM-031/086、ATTR-021/022：样本无半径标注、无联动/手动文本、
  无系统形式载体（fire_alarm 仅 META exists 标记）→ 加实现门禁，
  handler 保留，能力就绪后按 EVAC 先例解除。
"""
from types import SimpleNamespace

import pytest

from src.baa_engine.atomic import IMPLEMENTATION_GATES
from src.baa_engine.atomic_functions import FuncRegistry
from src.baa_engine.semantic_analyzer.main import SemanticAnalyzer


def _ent(etype, layer="", props=None):
    return SimpleNamespace(type=etype, layer=layer, properties=dict(props or {}))


@pytest.fixture(scope="module")
def analyzer():
    return SemanticAnalyzer()


@pytest.fixture(scope="module")
def registry():
    return FuncRegistry()


# ── COUNT-029 注入 ──

def test_alarm_exists_evidence_injects_count(analyzer):
    """META 风格 fire_alarm（exists=1）应注入 count=1。"""
    ents = [_ent("fire_alarm", "META", {"exists": 1})]
    analyzer._inject_device_counts(ents)
    assert ents[0].properties.get("count") == 1


def test_alarm_group_aggregates_detectors(analyzer):
    """探测器×2 + 火灾报警×1（图层关键词证据）聚合计数共享。"""
    ents = [
        _ent("smoke_detector", "FIRE_ALARM_DETECTOR", {}),
        _ent("heat_detector", "DETECTOR", {}),
        _ent("fire_alarm", "FIRE_ALARM", {}),
    ]
    analyzer._inject_device_counts(ents)
    for e in ents:
        assert e.properties.get("count") == 3


def test_alarm_no_evidence_no_count(analyzer):
    """无图层/文本/exists 证据的实体不注入 count（防伪造判定）。"""
    ents = [_ent("detector", "EQUIP_OTHER", {"text": "普通设备"})]
    analyzer._inject_device_counts(ents)
    assert "count" not in ents[0].properties


def test_count029_passes_with_injected_count(registry):
    r = registry.get("COUNT-029").execute(
        {"id": "A1", "type": "fire_alarm", "properties": {"count": 1}})
    assert r is not None and r.result == "PASS"


def test_count029_no_count_still_skips(registry):
    r = registry.get("COUNT-029").execute(
        {"id": "A2", "type": "fire_alarm", "properties": {"exists": 1}})
    assert r is None


# ── 实现门禁 ──

B2_GATES = {"DIM-031", "DIM-086", "ATTR-021", "ATTR-022"}


def test_b2_gates_registered():
    assert B2_GATES <= set(IMPLEMENTATION_GATES)
    for fid in B2_GATES:
        assert IMPLEMENTATION_GATES[fid].strip()


def test_b2_gate_flags_on_funcs(registry):
    for fid in B2_GATES:
        assert registry.get(fid).implementation_gate is True, fid


def test_gated_rules_skipped_in_batch(registry):
    """链式批量执行跳过门禁规则（handler 直调不受影响，见下）。"""
    lane = {"id": "L1", "type": "fire_lane",
            "properties": {"radius": 12.0, "_attribute_source": "text_radius"}}
    alarm = {"id": "A3", "type": "fire_alarm", "properties": {"count": 2}}
    panel = {"id": "A4", "type": "control_panel", "properties": {}}
    judged = set()
    judged |= set(registry.execute_chained(["DIM-031", "DIM-086"], lane))
    judged |= set(registry.execute_chained(["ATTR-021", "ATTR-022", "COUNT-029"], alarm))
    judged |= set(registry.execute_chained(["ATTR-021"], panel))
    assert "DIM-031" not in judged and "DIM-086" not in judged
    assert "ATTR-021" not in judged and "ATTR-022" not in judged
    # COUNT-029 未门禁，注入 count 后应正常判定
    assert "COUNT-029" in judged


def test_dim031_handler_preserved_under_gate(registry):
    """门禁不销毁 handler：有 radius 标注时直调 execute 仍 PASS/FAIL。"""
    ok = registry.get("DIM-031").execute(
        {"id": "L2", "type": "road",
         "properties": {"radius": 12.0, "_attribute_source": "text_radius"}})
    assert ok.result == "PASS"
    ng = registry.get("DIM-031").execute(
        {"id": "L3", "type": "road",
         "properties": {"radius": 8.0, "_attribute_source": "text_radius"}})
    assert ng.result == "FAIL"
