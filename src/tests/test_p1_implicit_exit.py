"""P1：贴边 door/corridor implicit_exit 出口推断测试。"""

import pytest
from src.baa_engine.semantic_analyzer import SemanticAnalyzer, SemanticEntity, SpatialRelation
from src.baa_engine.semantic_analyzer.main import _evacuation_evidence_level


class _StubAnalyzer:
    ADJACENT_THRESHOLD = 500.0


def _ent(eid, etype, props=None, bbox=None, layer=""):
    return SemanticEntity(
        entity_id=eid,
        entity_type=etype,
        layer=layer,
        properties=props or {},
        bbox=bbox or {"x": 0, "y": 0, "width": 0, "height": 0},
    )


def _rel(src, tgt, rtype, dist=0.0):
    return SpatialRelation(source_id=src, target_id=tgt, rel_type=rtype, distance=dist)


class TestImplicitExitInjection:
    """P1：_inject_implicit_exits 标记贴边 door/corridor 为出口。"""

    def setup_method(self):
        self.analyzer = SemanticAnalyzer()

    def _prims(self):
        """模拟图元：图纸有效边界 [0,0]~[20000,15000]（mm）。"""
        return [
            _ent("p1", "LINE", {"start_point": {"x": 0, "y": 0}, "end_point": {"x": 20000, "y": 0}},
                 {"x": 0, "y": 0, "width": 20000, "height": 1}),
            _ent("p2", "LINE", {"start_point": {"x": 0, "y": 15000}, "end_point": {"x": 20000, "y": 15000}},
                 {"x": 0, "y": 15000, "width": 20000, "height": 1}),
        ]

    def test_edge_door_with_room_neighbor_marked(self):
        """贴边 door 且连接 room → 标记 implicit_exit。"""
        room = _ent("r1", "room", {"area_m2": 20.0}, {"x": 2000, "y": 2000, "width": 5000, "height": 4000})
        edge_door = _ent("DOOR_1", "door", {"width": 0.9}, {"x": 0, "y": 2000, "width": 100, "height": 900})
        relations = [_rel("r1", "DOOR_1", "connects_to", 50.0)]
        self.analyzer._last_relations = relations
        marked = self.analyzer._inject_implicit_exits([room, edge_door], self._prims())
        assert marked == 1
        assert edge_door.properties.get("_implicit_exit") is True
        assert edge_door.properties.get("exit_eligible") is True

    def test_edge_door_without_space_neighbor_not_marked(self):
        """贴边 door 但不连任何空间实体（机电符号）→ 不标记。"""
        edge_door = _ent("DOOR_1", "door", {"width": 0.9}, {"x": 0, "y": 2000, "width": 100, "height": 900})
        self.analyzer._last_relations = []
        marked = self.analyzer._inject_implicit_exits([edge_door], self._prims())
        assert marked == 0
        assert "_implicit_exit" not in edge_door.properties

    def test_interior_door_not_marked(self):
        """非贴边 door（图纸中部）→ 不标记。"""
        room = _ent("r1", "room", {"area_m2": 20.0}, {"x": 2000, "y": 2000, "width": 5000, "height": 4000})
        interior_door = _ent("DOOR_1", "door", {"width": 0.9}, {"x": 8000, "y": 2000, "width": 100, "height": 900})
        relations = [_rel("r1", "DOOR_1", "connects_to", 50.0)]
        self.analyzer._last_relations = relations
        marked = self.analyzer._inject_implicit_exits([room, interior_door], self._prims())
        assert marked == 0
        assert "_implicit_exit" not in interior_door.properties

    def test_edge_corridor_marked(self):
        """贴边 corridor → 标记 implicit_exit（走廊尽头开向室外）。"""
        edge_corr = _ent("CORR_1", "corridor", {"width": 1.5}, {"x": 0, "y": 5000, "width": 3000, "height": 1500})
        self.analyzer._last_relations = []
        marked = self.analyzer._inject_implicit_exits([edge_corr], self._prims())
        assert marked == 1
        assert edge_corr.properties.get("_implicit_exit") is True

    def test_exit_eligible_false_doorway_edge_still_marked(self):
        """扫线 doorway 显式 exit_eligible=False，但贴边（外墙真实开口）→ 标记。"""
        room = _ent("r1", "room", {"area_m2": 20.0}, {"x": 2000, "y": 2000, "width": 5000, "height": 4000})
        edge_gap = _ent(
            "doorway_gap_h_3500_0", "doorway",
            {"gap_width_mm": 1000, "exit_eligible": False, "inferred_from": "wall_gap"},
            {"x": 0, "y": 2000, "width": 800, "height": 200},
        )
        relations = [_rel("r1", "doorway_gap_h_3500_0", "connects_to", 50.0)]
        self.analyzer._last_relations = relations
        marked = self.analyzer._inject_implicit_exits([room, edge_gap], self._prims())
        assert marked == 1
        assert edge_gap.properties.get("_implicit_exit") is True
        assert edge_gap.properties.get("exit_eligible") is True


class TestImplicitExitInRoutes:
    """P1：标记后的贴边 door 进入疏散路径出口候选。"""

    def _analyze(self, entities, relations):
        from src.baa_engine.semantic_analyzer.evacuation import _analyze_evacuation_routes_impl
        return _analyze_evacuation_routes_impl(_StubAnalyzer(), entities, relations)

    def test_marked_edge_door_serves_as_exit(self):
        """贴边 door 被标记 exit_eligible=True 后，BFS 可到达。"""
        room = _ent("r1", "room", {"area_m2": 20.0}, {"x": 2000, "y": 2000, "width": 5000, "height": 4000})
        edge_door = _ent(
            "DOOR_1", "door",
            {"width": 0.9, "exit_eligible": True, "_implicit_exit": True},
            {"x": 0, "y": 2000, "width": 100, "height": 900},
        )
        relations = [_rel("r1", "DOOR_1", "connects_to", 50.0)]
        routes = self._analyze([room, edge_door], relations)
        assert len(routes) == 1
        assert routes[0]["has_route"] is True
        assert routes[0]["exit_id"] == "DOOR_1"

    def test_unmarked_edge_door_no_route(self):
        """未标记贴边 door 仍可作出口（普通 door 默认 exit_eligible=True）。

        现有语义：door 类型默认 exit_eligible=True（_exit_eligible 只拦显式
        False），故未标记 door 也进入 fallback_exits。P1 不改变此行为，
        只对「原本 exit_eligible=False 的扫线 doorway」做贴边豁免。
        """
        room = _ent("r1", "room", {"area_m2": 20.0}, {"x": 2000, "y": 2000, "width": 5000, "height": 4000})
        edge_door = _ent("DOOR_1", "door", {"width": 0.9}, {"x": 0, "y": 2000, "width": 100, "height": 900})
        relations = [_rel("r1", "DOOR_1", "connects_to", 50.0)]
        routes = self._analyze([room, edge_door], relations)
        # 普通 door 默认即可作出口 → 有路由（现有行为，非 P1 引入）
        assert len(routes) == 1
        assert routes[0]["has_route"] is True
