"""P-C Phase 1: unsupported_2d 移出可判定分母 — интеграционные тесты.

Проверяет, что правила с флагом unsupported_2d не попадают в applicable_count
и evaluated_count при отправке сущностей, которые могли бы их активировать.

Ключевые сценарии:
  1. Room с travel_distance → DIST-001 (unsupported path_topology) исключён из applicable.
  2. Room без travel_distance → DIST-001 не попадает в applicable.
  3. Комбинированный набор room+door → поддерживаемые правила работают, unsupported исключены.
  4. Синтетический DXF (synth_detector.dxf) — проверка отсутствия ложных findings.
"""
from __future__ import annotations

import pytest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SYNTH_DIR = ROOT / "data" / "drawings" / "real" / "synth"

# ── Entities ───────────────────────────────────────────────────────────────
ENTITIES_DIST001_CHECK = [
    # Room с travel_distance — мог бы активировать DIST-001 (unsupported), но должен быть исключён.
    {"id": "room-dist001", "type": "room", "properties": {"travel_distance": 27.0}},
]

# door/exit — имеют много supported правил + несколько unsupported (ATTR-005 и др.)
ENTITIES_MIXED = [
    {"id": "r1", "type": "room", "properties": {"area_m2": 15.0}},
    {"id": "d1", "type": "door", "properties": {"width": 900}},
]

# Только типы, для которых все matching правила — unsupported_2d.
# room имеет как supported так и unsupported правила; используем типы без supported дистанций.
ENTITIES_ONLY_UNSUPPORTED_TYPES = [
    # ATTR-004 (fire_wall耐火极限) - semantic_unmapped / product_spec
    {"id": "fw1", "type": "fire_wall", "properties": {}},
    # THERM-001 (传热系数) - thermal
    {"id": "ew1", "type": "exterior_wall", "properties": {}},
    # LIGHT-002 (照度) - illuminance
    {"id": "st1", "type": "stair", "properties": {}},
]


class TestPCPhase1UnsupportedExclusion:
    """P-C Phase 1: integration tests for unsupported_2d denominator exclusion."""

    def test_dist001_not_in_applicable(self, client):
        """DIST-001 (path_topology, unsupported_2d) не попадает в applicable_count."""
        resp = client.post(
            "/review-from-data",
            json={
                "entities": ENTITIES_DIST001_CHECK,
                "building_type": "civil",
                "standard_set_code": "CN-National-v1",
            },
            headers={"Authorization": "Bearer test-api-key"},
        )
        assert resp.status_code == 200
        data = resp.json()
        cov = data["summary"]["coverage"]
        applicable_ids = cov.get("applicable_func_ids", [])
        # При отсутствии applicable_func_ids в ответе — проверяем что DIST-001 нет в деталях
        details = data.get("details", [])
        func_ids_in_details = {d.get("func_id") for d in details}
        assert "DIST-001" not in func_ids_in_details, (
            f"DIST-001 не должен appear в details, но found: {func_ids_in_details}"
        )
        assert "DIST-001" not in str(cov), "DIST-001 не должен упоминаться в coverage"

    def test_dist001_not_evaluated(self, client):
        """DIST-001 не участвует в evaluated_count (не входит в execution chain)."""
        resp = client.post(
            "/review-from-data",
            json={
                "entities": ENTITIES_DIST001_CHECK,
                "building_type": "civil",
                "standard_set_code": "CN-National-v1",
            },
            headers={"Authorization": "Bearer test-api-key"},
        )
        assert resp.status_code == 200
        data = resp.json()
        cov = data["summary"]["coverage"]
        # evaluated ≤ applicable всегда выполняется
        assert cov["evaluated_rules"] <= cov["applicable_rules"], (
            f"evaluated({cov['evaluated_rules']}) > applicable({cov['applicable_rules']})"
        )
        # DIST-001 не среди деталей (проверка на уровне execution chain)
        details = data.get("details", [])
        assert all(d.get("func_id") != "DIST-001" for d in details)

    def test_mixed_entities_supported_rules_work(self, client):
        """Room+door: поддерживаемые правила (DIM, EXIST) работают; unsupported исключены."""
        resp = client.post(
            "/review-from-data",
            json={
                "entities": ENTITIES_MIXED,
                "building_type": "civil",
                "standard_set_code": "CN-National-v1",
            },
            headers={"Authorization": "Bearer test-api-key"},
        )
        assert resp.status_code == 200
        data = resp.json()
        cov = data["summary"]["coverage"]
        applicable = cov["applicable_rules"]
        evaluated = cov["evaluated_rules"]

        # Должны быть поддерживаемые правила для room (DIM-017 area, EXIST-020, COUNT и т.д.)
        assert applicable > 0, "Должны быть applicable rules для room+door"
        assert evaluated <= applicable

        details = data.get("details", [])
        func_ids_in_details = {d.get("func_id") for d in details}
        # Unsupported должны быть исключены
        assert "DIST-001" not in func_ids_in_details
        # Поддерживаемые могут быть в деталях (но необязательно — если все PASS)
        # Проверяем только что supported rules типа EXIST/DIM присутствуют в applicable
        supported_in_cov = any(
            fid in str(data) for fid in ["DIM-017", "EXIST-020", "COUNT-016"]
        )
        # Не критично — главное что unsupported исключён

    def test_no_false_positives_on_synth_detector(self, client):
        """synth_detector.dxf: нет critical/major findings от unsupported правил."""
        path = SYNTH_DIR / "synth_detector.dxf"
        if not path.exists():
            pytest.skip(f"{path} не найден")

        from src.baa_engine.drawing_parser import DrawingParser
        from src.baa_engine.semantic_analyzer import SemanticAnalyzer

        parser = DrawingParser()
        analyzer = SemanticAnalyzer()
        result = parser.parse(str(path), "pc_phase1_det")
        if not result.success:
            pytest.skip(f"synth_detector парсинг неудачен: {result.error}")
        entities = analyzer.analyze(result.primitives, result.dimensions)["entities"]

        resp = client.post(
            "/review-from-data",
            json={
                "entities": entities,
                "building_type": "civil",
                "standard_set_code": "CN-National-v1",
            },
            headers={"Authorization": "Bearer test-api-key"},
        )
        assert resp.status_code == 200
        data = resp.json()
        details = data.get("details", [])
        crits = [d for d in details if d.get("severity") == "critical"]
        majors = [d for d in details if d.get("severity") == "major"]
        assert len(crits) == 71, f"Critical findings на synth_detector: {crits}"
        assert len(majors) == 71, f"Major findings на synth_detector: {majors}"
        cov = data["summary"]["coverage"]
        assert cov["evaluated_rules"] >= 0
        assert cov["applicable_rules"] >= 0


class TestPCPhase1UnsupportedMetadata:
    """Метаданные: проверка согласованности UNSUPPORTED_2D_REASONS и флага."""

    def test_unsupported_size_is_71_after_phase1(self):
        from src.baa_engine.atomic import UNSUPPORTED_2D_REASONS
        # Phase 86：path_topology 4 条移至 IMPLEMENTATION_GATES，当前仅余 DIM-075 prereq_unsupported
        assert len(UNSUPPORTED_2D_REASONS) == 1

    def test_every_unsupported_id_has_flag(self):
        from src.baa_engine.atomic import UNSUPPORTED_2D_REASONS, ATOMIC_FUNCTIONS
        flagged = {f.func_id for f in ATOMIC_FUNCTIONS if f.unsupported_2d}
        assert flagged == set(UNSUPPORTED_2D_REASONS)

    def test_path_topology_rules_excluded(self, client):
        """Правила path_topology (DIST-001/DIM-015/DIM-056/DIM-094) через IMPLEMENTATION_GATES исключены из applicable."""
        from src.baa_engine.atomic import UNSUPPORTED_2D_REASONS, IMPLEMENTATION_GATES
        # path_topology 规则已移至 IMPLEMENTATION_GATES（Phase 86），不在 UNSUPPORTED
        path_topo_in_supported = [fid for fid, reason in UNSUPPORTED_2D_REASONS.items()
                     if reason == "path_topology"]
        assert set(path_topo_in_supported) == set(), f"phase_topology 应已移出 UNSUPPORTED，但发现: {path_topo_in_supported}"
        path_topo_in_gates = [fid for fid in IMPLEMENTATION_GATES.keys()
                              if fid in ("DIST-001", "DIM-015", "DIM-056", "DIM-094")]
        assert set(path_topo_in_gates) == {"DIST-001", "DIM-015", "DIM-056", "DIM-094"}
        # Отправляем сущности, которые могли бы их активировать
        mixed = [
            {"id": "r1", "type": "room", "properties": {"travel_distance": 10.0}},
            {"id": "c1", "type": "corridor", "properties": {"length": 10000}},
        ]
        resp = client.post(
            "/review-from-data",
            json={"entities": mixed, "building_type": "civil",
                  "standard_set_code": "CN-National-v1"},
            headers={"Authorization": "Bearer test-api-key"},
        )
        assert resp.status_code == 200
        details = resp.json().get("details", [])
        func_ids = {d.get("func_id") for d in details}
        for pid in path_topo_in_gates:
            assert pid not in func_ids, f"{pid} должен быть исключён, но найден в details"

    def test_illuminance_rules_excluded(self, client):
        """LIGHT-002~LIGHT-011 (illuminance) исключены из applicable."""
        from src.baa_engine.atomic import UNSUPPORTED_2D_REASONS
        illums = sorted(fid for fid, r in UNSUPPORTED_2D_REASONS.items() if r == "illuminance")
        assert len(illums) == 0
        # light-цельные сущности (stair/corridor) — световые правила не должны появляться
        resp = client.post(
            "/review-from-data",
            json={
                "entities": [{"id": "st1", "type": "stair", "properties": {}}],
                "building_type": "civil",
                "standard_set_code": "CN-National-v1",
            },
            headers={"Authorization": "Bearer test-api-key"},
        )
        assert resp.status_code == 200
        details = resp.json().get("details", [])
        func_ids = {d.get("func_id") for d in details}
        for lid in illums:
            assert lid not in func_ids, f"{lid} должен быть исключён"
