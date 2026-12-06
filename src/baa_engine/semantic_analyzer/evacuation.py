"""
BAA 语义识别引擎 — 疏散分析
走道拓扑 / 疏散路径分析 / 疏散连通性验证
"""

from collections import deque
from typing import List, Dict, Any, Optional, Tuple
from .models import SemanticEntity, SpatialRelation

# 严格出口类型（与 analyze_evacuation_routes 的 strict_exits 口径一致）
STRICT_EXIT_TYPES = ("exit", "exit_door", "stair", "staircase")


def _exit_eligible(e: SemanticEntity) -> bool:
    """实体是否可作为疏散出口。

    扫线法墙洞（doorway）由 room.py 显式标注 ``exit_eligible=False``：
    几何间隙只证明有开口，不证明是疏散出口。ID 补全后若不拦，这些墙洞
    会进入 fallback_exits 成为合成出口（旧空 ID 机制只是恰好挡住了）。
    """
    props = getattr(e, "properties", None) or {}
    return props.get("exit_eligible", True) is not False



def _mark_evacuation_doors_impl(
    self,
    entities: List[SemanticEntity],
    relations: List[SpatialRelation],
    evacuation_routes: Optional[List[Dict]],
) -> int:
    """Step 5.7：为普通 door 标注疏散门适用性证据（is_evacuation_door）。

    背景（docs/benchmark/false-positive-audit-20261028.md §6 召回风险）：
    DIM-113 对无疏散门语义的普通门跳过判定，避免把卫生间/设备门误报为
    疏散门净宽不足；但真实疏散门也会被一并跳过。此处只在**有确凿证据**时
    放行，证据不足则保持未标注（宁可漏判也不误报）。

    唯一证据：门与严格出口（exit/exit_door/stair/staircase）存在直接空间关系。

    P132-B6：移除"门出现在疏散路径上 → on_evacuation_route"分支。疏散路径
    本身由全部 door/doorway 兜底生成，再用路径结果反过来标注门的疏散属性
    属于自证循环——路径里出现只说明 BFS 穿过了它，不能说明它是疏散门。
    这类自证标记会让 DIM-113/006/021/022 把普通门当疏散门判定（假 FAIL）。

    返回标注数量。
    """
    by_id: Dict[str, SemanticEntity] = {e.id: e for e in entities}
    strict_exit_ids = {e.id for e in entities if e.type in STRICT_EXIT_TYPES}

    # 实体关系表（无向）
    adj: Dict[str, set] = {}
    for rel in relations:
        if rel.type not in ("adjacent", "connects_to", "contains"):
            continue
        adj.setdefault(rel.source_id, set()).add(rel.target_id)
        adj.setdefault(rel.target_id, set()).add(rel.source_id)

    evidence: Dict[str, str] = {}
    for door in entities:
        if door.type != "door":
            continue
        # 跨图纸复测（2026-10）：layer "0" 误分类实体（TEXT/LINE）可被标为
        # is_evacuation_door=True（因与 exit 相邻），进而触发 DIM-113 误报。
        # 与 EVAC-004 修复同口径：跳过 layer "0" 门。
        if door.layer == "0":
            continue
        # P6·v2：扩建图层守卫——非建筑构件层（家具铰链、填充轮廓、矢量符号等）
        # 即使与出口相邻也不应参与疏散门标注；避免后续 DIM-033/034 产生假 FAIL。
        # 参考 classify.py 中 _NON_BUILDING_DOOR_LAYER_KEYWORDS 同一批关键词。
        _NON_BUILDING_DOOR_KWS = frozenset({
            "FURNITURE", "HATCH",
            "V-", "DETAIL", "MARKER", "SYMBOL",
            "ANNO", "ANNOTATION", "DIMENSION",
        })
        layer_upper = (door.layer or "").upper()
        if any(kw in layer_upper for kw in _NON_BUILDING_DOOR_KWS):
            continue
        if adj.get(door.id, set()) & strict_exit_ids:
            evidence[door.id] = "exit_adjacent"

    for door_id, source in evidence.items():
        door = by_id[door_id]
        door.properties["is_evacuation_door"] = True
        door.properties["_evacuation_evidence"] = source
    return len(evidence)


def _build_corridor_topology_impl(
    self,
    entities: List[
        SemanticEntity
    ],  # method: def build_corridor_topology(self, entities: List[SemanticEnt
    relations: List[SpatialRelation],
) -> Dict[str, Any]:  # 操作
    """构建走廊拓扑网络

    将走廊实体按空间相邻关系连接为图，识别：
    - 连通分量（哪些走廊连通）
    - 死胡同（只有一条连接的走廊段）
    - 疏散路径（走廊到出口的可达性）
    """
    corridor_map = {e.id: e for e in entities if e.type == "corridor"}  # compare: equality

    if len(corridor_map) < 2:  # check: numeric comparison
        return {  # return: dict result
            "corridors": [e.to_dict() for e in corridor_map.values()],  # 字段
            "components": 1,  # 字段
            "dead_ends": [],  # 字段
            "network": {"nodes": list(corridor_map.keys()), "edges": []},  # 字段
        }  # code

    # 构建走廊-走廊相邻图
    adjacency: Dict[str, List[Tuple[str, float]]] = {eid: [] for eid in corridor_map}  # 操作

    for rel in relations:  # 循环
        src = rel.source_id  # assign
        tgt = rel.target_id  # assign
        if (
            src in corridor_map and tgt in corridor_map and rel.type == "adjacent"
        ):  # check: membership test
            adjacency[src].append((tgt, rel.distance))  # 操作
            adjacency[tgt].append((src, rel.distance))  # 操作

    # 门连接：门关联的走廊也算连通
    for rel in relations:  # 循环
        if rel.type != "connects_to":  # condition: rel.type != "connects_to":
            continue  # 继续循环
        door_id = rel.target_id  # assign
        corridor_id = rel.source_id  # assign
        if corridor_id not in corridor_map:  # check: membership test
            continue  # 继续循环
        # 找门连接的另一侧（room或其他走廊）
        for rel2 in relations:  # 循环
            if rel2.source_id == door_id and rel2.target_id != corridor_id:  # check: OR condition
                other_id = rel2.target_id  # assign
                if other_id in corridor_map:  # check: membership test
                    adjacency[corridor_id].append((other_id, rel2.distance))  # 操作
                    adjacency[other_id].append((corridor_id, rel2.distance))  # 操作

    # 找连通分量（BFS）
    visited = set()  # init: empty set
    components = []  # init: empty list
    for eid in corridor_map:  # 循环
        if eid in visited:  # check: membership test
            continue  # 继续循环
        comp = []  # init: empty list
        queue = deque([eid])  # assign: O(1) pop from left
        while queue:  # 循环
            current = queue.popleft()  # assign
            if current in visited:  # check: membership test
                continue  # 继续循环
            visited.add(current)  # call
            comp.append(current)  # append: add to list
            for neighbor, _ in adjacency.get(current, []):  # 循环
                if neighbor not in visited:  # check: membership test
                    queue.append(neighbor)  # append: add to list
        if comp:  # condition: comp:
            components.append(comp)  # append: add to list

    # 找死胡同（度=1的走廊节点）
    dead_ends = []  # init: empty list
    for eid, neighbors in adjacency.items():  # 循环
        if len(neighbors) == 1:  # check: length
            ent = corridor_map[eid]  # assign
            dead_ends.append(
                {  # code
                    "id": eid,  # 字段
                    "width": ent.properties.get("width", 0),  # 字段
                    "length": ent.properties.get("length", 0),  # 字段
                    "bbox": ent.bbox,  # 字段
                }
            )  # code

    # 走廊宽度统计
    widths = [
        e.properties.get("width", 0) for e in corridor_map.values()
    ]  # assign: membership check
    valid_widths = [w for w in widths if w > 0]  # assign: membership check

    return {  # return: dict result
        "corridors": [e.to_dict() for e in corridor_map.values()],  # 字段
        "components": len(components),  # 字段
        "component_sizes": [len(c) for c in components],  # 字段
        "dead_ends": dead_ends,  # 字段
        "dead_end_count": len(dead_ends),  # 字段
        "width_avg": (
            round(sum(valid_widths) / len(valid_widths), 2) if valid_widths else 0
        ),  # 字段
        "width_min": round(min(valid_widths), 2) if valid_widths else 0,  # 字段
        "width_max": round(max(valid_widths), 2) if valid_widths else 0,  # 字段
        "network": {  # 字段
            "nodes": list(corridor_map.keys()),  # 字段
            "edges": [  # 字段
                {"source": s, "target": t, "distance": d}  # 字面量
                for s, neighbors in adjacency.items()  # 循环
                for t, d in neighbors  # 循环
                if s < t  # 去重
            ],  # code
        },  # code
    }  # code


def _analyze_evacuation_routes_impl(
    self,
    entities: List[
        SemanticEntity
    ],  # method: def analyze_evacuation_routes(self, entities: List[SemanticE
    relations: List[SpatialRelation],
) -> List[Dict]:  # 操作
    """疏散路径分析

    检查从每个 room 到最近 exit 的路径：
    1. 是否所有房间都有通往出口的路径
    2. 路径长度是否超过疏散距离阈值
    3. 路径上的走廊宽度是否满足要求
    """
    # 构建全量实体邻接表
    adj: Dict[str, List[Tuple[str, str, float]]] = {}  # 操作
    for e in entities:  # 循环
        adj[e.id] = []  # init: empty list

    for rel in relations:  # 循环
        if rel.type not in ("adjacent", "connects_to", "contains"):  # check: membership test
            continue  # 继续循环
        adj.setdefault(rel.source_id, []).append(
            (rel.target_id, rel.type, rel.distance)
        )  # append: add to list
        adj.setdefault(rel.target_id, []).append(
            (rel.source_id, rel.type, rel.distance)
        )  # append: add to list

    # 出口候选必须：有可追溯 ID，且未被显式标记 exit_eligible=False。
    # 扫线法 doorway 阶段 A 已补 ID，改由 exit_eligible 显式隔离——不再依赖
    # 「空 ID 恰好挡住」这一隐式约束（旧行为曾产生 route_key=":50.0" 类路由）。
    strict_exits = [
        e for e in entities if e.type in STRICT_EXIT_TYPES and e.id and _exit_eligible(e)
    ]  # assign: membership check
    fallback_exits = [
        e for e in entities if e.type in ("door", "fire_door") and e.id and _exit_eligible(e)
    ]  # assign: membership check
    # P107: 扫线法产出的 doorway 可作为疏散路径上的门连接节点
    # 阶段 A：doorway 已补 ID，但几何墙洞显式 exit_eligible=False，不得作出口
    fallback_exits_sweep = [
        e for e in entities if e.type == "doorway" and e.id and _exit_eligible(e)
    ]  # assign: membership check
    # 有明确出口就用明确出口，否则用 door/fire_door 兜底
    exits = strict_exits if strict_exits else fallback_exits + fallback_exits_sweep  # assign

    rooms = [e for e in entities if e.type == "room"]  # compare: equality

    if not exits:  # check: negated condition
        return []  # return: list of items

    # 如果没有 room 但有 corridor/lobby/pump_room 等空间实体，用它们作为起点
    if not rooms:
        # P76 修复：room 实体在真实图纸中识别不足（被识别为 lobby/pump_room/space 等）
        # 扩展为所有封闭空间类型
        fallback_rooms = [
            e
            for e in entities
            if e.type
            in (
                "corridor",
                "lobby",
                "pump_room",
                "space",
                "anteroom",
                "elevator_lobby",
                "staircase_lobby",
            )
        ]
        if fallback_rooms:
            rooms = fallback_rooms
        else:
            return []

    # exit 查找集合（提前构建，避免循环内重复构造）
    exit_id_set = {e.id for e in exits}  # assign: membership check

    routes = []  # init: empty list
    for room in rooms:  # 循环
        # BFS 找最近出口：所有 room 都走 BFS，不再跳过
        visited = {room.id}  # assign
        queue = deque([(room.id, [room.id], 0.0)])  # assign: O(1) BFS queue
        found_route = None  # init: set to None

        while queue:  # 循环
            current, path, distance = queue.popleft()  # 解包: O(1)
            if current in exit_id_set:  # check: membership test
                found_route = (path, distance)  # assign
                break  # 跳出循环
            for neighbor, rel_type, dist in adj.get(current, []):  # 循环
                if neighbor not in visited:  # check: membership test
                    visited.add(neighbor)  # call
                    queue.append(
                        (neighbor, path + [neighbor], distance + dist)
                    )  # append: add to list

        route_info = {  # assign
            "room_id": room.id,  # 字段
            "room_type": room.type,  # 字段
            "room_bbox": room.bbox,  # 字段
            "has_route": found_route is not None,  # 字段
            "path_length": round(found_route[1], 2) if found_route else None,  # 字段
            # P133: 该值不是行走距离，而是 BFS 最短路径各边 bbox 间隙之和（mm）。
            # 保留毫米原值、不做 /1000 换算（换算会让它看起来"像米"，产生二次误用）；
            # 语义由 path_length_basis 显式标注，EVAC-002/003 已转入实现门禁。
            "path_length_basis": "bbox_gap_sum_mm",  # 字段
            "path": found_route[0] if found_route else [],  # 字段
            "is_dead_end_room": room.properties.get("is_dead_end", False),  # 字段
            # 死胡同走廊（袋形走道）：疏散距离 ≤ 20m（GB50016-5.5.17注1）
            # 其他走廊/房间：≤ 30m
            "evac_distance_limit": (
                20.0 if room.properties.get("is_dead_end", False) else 30.0
            ),  # 字段
            "exceeds_max_distance": found_route is not None
            and found_route[1]
            > (20.0 if room.properties.get("is_dead_end", False) else 30.0),  # 字段
            "room_area": room.properties.get("area", 0.0),  # 字段
            # 赋路由标识：同一 (最近出口, 路径长度) 即同一条疏散路径
            "exit_id": found_route[0][-1] if found_route else None,  # 字段
            "route_key": (
                f"{found_route[0][-1]}:{round(found_route[1], 2)}" if found_route else None
            ),  # 字段
        }  # code
        routes.append(route_info)  # append: add to list

    # 房间级去重：路由级指标（距离/超距）属于整条路径，不应按房间重复上报。
    # 每条路径只保留一个代表房间参与 EVAC-002/003 判定，其余标记为 secondary。
    route_groups: Dict[str, List[Dict]] = {}
    for info in routes:
        if info["has_route"]:
            route_groups.setdefault(info["route_key"], []).append(info)
    for members in route_groups.values():
        # 代表房间取面积最小者：大面积房间的路径分析不可靠（见 EVAC 大面积守卫），
        # 取小面积房间作为代表，判定数据更可信。room_id 兜底保证确定性。
        rep = min(members, key=lambda r: (r.get("room_area") or 0.0, r["room_id"]))
        for info in members:
            info["route_shared_room_count"] = len(members)
            info["is_route_representative"] = info is rep

    return routes  # return


def _verify_evacuation_connectivity_impl(
    self,  # method: def verify_evacuation_connectivity(self,
    entities: List[SemanticEntity],  # code
    relations: List[SpatialRelation],  # code
    evacuation_routes: List[Dict],
) -> List[Dict]:  # code
    """疏散路径连通性验证（P33）

    在 analyze_evacuation_routes 的基础上，验证路径实际可通行性：
    1. 路径上走廊宽度是否满足最小值（≥ 1.2m 疏散走道）
    2. 路径上是否存在瓶颈（宽度骤变）
    3. 路径是否被堵塞（door 宽度过小 < 0.8m）
    4. 路径中的 room 是否有通向走廊的门连接

    参数:
        entities: 语义实体列表
        relations: 空间关系列表
        evacuation_routes: analyze_evacuation_routes 的返回结果

    返回:
        每个房间的连通性验证结果列表
    """
    # 构建实体查找表
    entity_map = {e.id: e for e in entities}  # assign: membership check

    # 构建邻接表（同 analyze_evacuation_routes 口径）
    adj: Dict[str, List[Tuple[str, str, float]]] = {}  # init: empty dict
    for e in entities:  # loop: for e in entities:
        adj[e.id] = []  # init: empty list
    for rel in relations:  # loop: for rel in relations:
        if rel.type not in ("adjacent", "connects_to", "contains"):  # check: membership test
            continue  # code
        adj.setdefault(rel.source_id, []).append(
            (rel.target_id, rel.type, rel.distance)
        )  # append: add to list
        adj.setdefault(rel.target_id, []).append(
            (rel.source_id, rel.type, rel.distance)
        )  # append: add to list

    # 出口识别
    # 与 analyze_evacuation_routes 同口径：需可追溯 ID 且未被标记 exit_eligible=False
    strict_exits = [
        e for e in entities if e.type in STRICT_EXIT_TYPES and e.id and _exit_eligible(e)
    ]  # assign: membership check
    fallback_exits = [
        e for e in entities if e.type in ("door", "fire_door") and e.id and _exit_eligible(e)
    ]  # assign: membership check
    fallback_exits_sweep = [
        e for e in entities if e.type == "doorway" and e.id and _exit_eligible(e)
    ]  # assign: membership check
    exits = strict_exits if strict_exits else fallback_exits + fallback_exits_sweep  # assign
    exit_ids = {e.id for e in exits}  # assign: membership check

    results = []  # init: empty list

    for route in evacuation_routes:  # loop: for route in evacuation_routes:
        room_id = route["room_id"]  # assign
        path = route.get("path", [])  # assign
        has_route = route.get("has_route", False)  # assign

        if not has_route or not path:  # check: negated condition
            results.append(
                {  # code
                    "room_id": room_id,  # code
                    "room_type": route.get("room_type", ""),  # call
                    "connected": False,  # code
                    "bottleneck": False,  # code
                    "bottleneck_details": None,  # code
                    "path": path,  # code
                }
            )  # code
            continue  # code

        # 分析路径上的瓶颈
        bottleneck = False  # assign
        bottleneck_details = None  # init: set to None
        min_width = float("inf")  # assign

        for node_id in path:  # loop: for node_id in path:
            ent = entity_map.get(node_id)  # assign
            if ent is None:  # check: value is None
                continue  # code

            # 走廊宽度检查
            if ent.type == "corridor":  # check: OR condition
                width = ent.properties.get("width", 0)  # assign
                if width > 0:  # check: numeric comparison
                    min_width = min(min_width, width)  # assign
                    # GB50016-5.5.18：疏散走道净宽不应小于 1.2m
                    if width < 1.2:  # check: numeric comparison
                        bottleneck = True  # assign
                        bottleneck_details = {  # assign
                            "type": "corridor_too_narrow",  # code
                            "entity_id": ent.id,  # code
                            "width": width,  # code
                            "threshold": 1.2,  # code
                        }  # code

            # 门宽度检查（跨图纸复测：layer "0"/TEXT 误分类为 door 产生虚假窄门）
            # 100% 的 EVAC-004 瓶颈来自 layer "0" 误分类实体（如 baa-file-0951e6c2f743: 136 房间全部来自 107 扇 layer-0 门）
            # 跳过 layer "0" 的门；同时 < 0.5m 视为明显误分类（TEXT/LINE）不参与瓶颈判定
            if ent.type in ("door", "fire_door"):  # check: membership test
                width = ent.properties.get("width", 0)  # assign
                layer = ent.layer  # assign
                if layer == "0":  # condition: layer 0 = misclassified entity
                    continue  # skip layer-0 doors (almost always misclassified LINE/TEXT)
                # 候选 11b：叶宽近似测量（width_basis=leaf，approximate=True）带
                # ±_width_uncertainty_m（0.05m）表示误差。331b 图 B10 小隔间
                # DOOR_214/223/230（0.75m）上界 0.80m 恰触 0.8m 阈值 → 窄性
                # 不可确认，不判瓶颈（同候选 7/10 的符号宽不判定口径）。
                unc = float(
                    ent.properties.get("_width_uncertainty_m") or 0.0
                )  # assign
                if width >= 0.5 and width + unc < 0.79:  # 容差：>=0.79m（含浮点0.80≈0.7999）不判瓶颈
                    bottleneck = True  # assign
                    bottleneck_details = {  # assign
                        "type": "door_too_narrow",  # code
                        "entity_id": ent.id,  # code
                        "width": width,  # code
                        "threshold": 0.8,  # code
                    }  # code

            # P107: 扫线法门洞宽度检查（gap_width_mm 单位 mm）
            if ent.type == "doorway":  # check: membership test
                gap_mm = ent.properties.get("gap_width_mm", 0)  # assign
                if gap_mm > 0 and gap_mm < 790:  # 容差：>=790mm 不判瓶颈（对应 0.79m）
                    bottleneck = True  # assign
                    bottleneck_details = {  # assign
                        "type": "doorway_too_narrow",  # code
                        "entity_id": ent.id,  # code
                        "width": gap_mm * 0.001,  # code mm→m
                        "threshold": 0.8,  # code
                    }  # code

            # 检查 room 是否有门连接走廊（不是直接通到出口的 room）
            if ent.type == "room" and node_id not in exit_ids:  # check: membership test
                has_door_to_corridor = False  # assign
                for neighbor, rel_type, _ in adj.get(
                    node_id, []
                ):  # loop: for neighbor, rel_type, _ in adj.get(node_id, []):
                    neighbor_ent = entity_map.get(neighbor)  # assign
                    if neighbor_ent and neighbor_ent.type == "corridor":  # check: OR condition
                        has_door_to_corridor = True  # assign
                        break  # code
                if not has_door_to_corridor and len(path) > 1:  # check: numeric comparison
                    # 房间没有直接的门连接走廊（除非房间本身就是出口）
                    pass  # 不标记为 bottleneck，仅记录

        results.append(
            {  # code
                "room_id": room_id,  # code
                "room_type": route.get("room_type", ""),  # call
                "connected": has_route,  # code
                "bottleneck": bottleneck,  # code
                "bottleneck_details": bottleneck_details,  # code
                "path": path,  # code
                "min_corridor_width": (
                    min_width if min_width != float("inf") else None
                ),  # compare: inequality
            }
        )  # code

    # 对有 BFS 路径但无出口在路径中的 room 标记为未连通
    for room in entities:  # loop: for room in entities:
        if room.type != "room":  # condition: room.type != "room":
            continue  # code
        if room.id not in {r["room_id"] for r in results}:  # check: membership test
            # 检查是否有间接路径
            visited = {room.id}  # assign
            queue = deque([room.id])  # assign: O(1) BFS queue
            found_exit = False  # assign
            while queue:  # loop: while queue:
                current = queue.popleft()  # assign
                if current in exit_ids:  # check: membership test
                    found_exit = True  # assign
                    break  # code
                for neighbor, _, _ in adj.get(
                    current, []
                ):  # loop: for neighbor, _, _ in adj.get(current, []):
                    if neighbor not in visited:  # check: membership test
                        visited.add(neighbor)  # call
                        queue.append(neighbor)  # append: add to list

            results.append(
                {  # code
                    "room_id": room.id,  # code
                    "room_type": room.type,  # code
                    "connected": found_exit,  # code
                    "bottleneck": False,  # code
                    "bottleneck_details": None,  # code
                    "path": list(visited),  # call
                    "min_corridor_width": None,  # code
                }
            )  # code

    return results  # return
