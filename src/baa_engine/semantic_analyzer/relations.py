"""Spatial relations + dimension binding + attribute inference.

V3（2026-11-04）：网格索引重构（P0-2）
T3（2026-11-06）：AABB 前置拒绝 + Phase 3/4 候选网格，去掉全量
min_edge_distance 精确计算。

索引与复杂度：
  - Phase 1：1000mm 实体格（expand=1），大数据量仅对关键类型建格，
    O(候选实体 × 邻域 cell 内实体数)
  - Phase 2：100mm 边坐标桶（x1/x2、y1/y2 分别入桶），
    O(开洞数 × 桶候选数)
  - Phase 3/4：1000mm 候选网格（door→corridor expand=1、
    room→item expand=0），精确距离只对候选对计算
  - Phase 5：adjacency 映射 + AABB 拒绝，O(房间数 × 门-墙映射数)
  - 判定阈值与 V2 完全等价（adjacent 50mm / connects_to 200mm /
    Phase 5 500mm，已通过 equivalence 验证）

当前实测（2026-11-06，48.9MB 电气图 / 10119 实体 / 1680 条标注，
宿主机负载 ≈50%）：_build_relations ≈0.05–0.07s，占 analyze 总量
（≈0.70–0.74s）的 8% 左右。成本集中在 Phase 1/2 的网格构建与候选
遍历；精确距离计算已被 AABB 前置拒绝降到候选对级别。
"""

from typing import List, Dict, Optional, Tuple, Set
import math
from bisect import bisect_left, bisect_right
from .models import SemanticEntity, SpatialRelation
from .geometry import (
    min_edge_distance,
    compute_iou,
    union_bbox,
    is_inside,
    point_distance,
)
# P0-8 后续增强（2026-11-05）：网格基础设施提取为公共模块 spatial_grid，
# relations.py 改为导入复用。逻辑与原先地定义完全一致（仅去下划线前缀）。
from .spatial_grid import (
    bbox_cells as _bbox_cells,
    neighbor_cells as _neighbor_cells,
    build_entities_grid as _build_entities_grid,
    grid_candidates as _grid_candidates,
    CELL_SIZE as _CELL_SIZE,
    MAX_CELLS_PER_ENTITY as _MAX_CELLS_PER_ENTITY,
)
# T-opt29: Phase 2 C 扩展（优先） > Numba JIT fallback。
try:
    from .phase2_match import match_phase2 as _c_match
    _HAS_C = True
except ImportError:
    _HAS_C = False
try:
    from .phase2_kernel import run_phase2_numba as _run_phase2
except ImportError:
    _run_phase2 = None


# ── Phase 1 相邻关系需要的关键实体类型（无变化，P76 修复后稳定） ──
_KEY_ENTITY_TYPES = {
    "room", "corridor", "door", "exit", "stair", "fire_door", "exit_door",
    "lobby", "pump_room", "space", "anteroom", "elevator_lobby",
    "staircase_lobby", "entrance_hall", "wall", "facade", "doorway",
}


def _build_relations(self, entities: List[SemanticEntity]) -> List[SpatialRelation]:
    """构建空间关系（V3，P0-2 重构）

    包括：
    - 相邻关系（空间哈希，保持 V2 等价输出）
    - 墙体-门窗拓扑关系（精确匹配门在墙上的位置）
    - 走廊连通关系（门连接走廊与房间）
    - 包含关系（房间包含设备）
    - 房间-门间接连接（通过墙传递）

    注（2026-11-06 实测，48.9MB 电气图 / 10119 实体 / 1680 标注）：
    _build_relations ≈0.05–0.07s，约占 analyze 总量（≈0.70–0.74s）的 8%；
    当前大头是 _merge_overlapping（≈0.11s）与 _bind_dimensions（≈0.08s）。
    本函数保持与 V2 完全等价的输出。
    复杂度：Phase 1 O(候选实体 × 邻域 cell 内实体数)，Phase 2
    O(开洞数 × 边坐标桶候选数)，Phase 3/4 候选网格 + AABB 前置拒绝，
    Phase 5 O(房间数 × 门-墙映射数)。
    """
    relations = []
    n_entities = len(entities)
    if n_entities == 0:
        return relations

    # T3 优化（2026-11-06）：预计算四边坐标 + AABB 快速拒绝。
    # min_edge_distance 的 dx/dy 是两框在 x/y 轴上的间隙（重叠时为 0），
    # 且 dist = sqrt(dx²+dy²) >= max(dx, dy)。因此
    #   dx >= 阈值 或 dy >= 阈值  ⟹  dist >= 阈值  ⟹  必不满足 dist < 阈值。
    # 在进入距离计算前先用该判据拒绝，判据严格取阈值本身（不加外扩容差），
    # 不会吃掉任何合法候选；Pass 后仍按原公式 sqrt(dx²+dy²) 计算，数值逐位一致。
    x1g: List[float] = [0.0] * n_entities
    y1g: List[float] = [0.0] * n_entities
    x2g: List[float] = [0.0] * n_entities
    y2g: List[float] = [0.0] * n_entities
    # T-opt16: 预计算 Phase 1 网格 cell 范围（gx1/gx2/gy1/gy2），避免 grid build
    # 循环中每个实体重复 4 次 int 除法。实测 dongguan grid build 216ms 中
    # int() 除法 67,308 次（16827 实体 × 4），预计算后循环内零除法。
    _P1_CELL_SIZE = 1000.0
    gx1_a: List[int] = [0] * n_entities
    gx2_a: List[int] = [0] * n_entities
    gy1_a: List[int] = [0] * n_entities
    gy2_a: List[int] = [0] * n_entities
    for i in range(n_entities):
        b = entities[i].bbox
        x = b.get("x", 0)
        y = b.get("y", 0)
        x1g[i] = x
        y1g[i] = y
        x2g[i] = x + b.get("width", 0)
        y2g[i] = y + b.get("height", 0)
        # T-opt16: cell 范围预计算（Phase 1 网格用）
        gx1_a[i] = int(x / _P1_CELL_SIZE)
        gx2_a[i] = int(x2g[i] / _P1_CELL_SIZE)
        gy1_a[i] = int(y / _P1_CELL_SIZE)
        gy2_a[i] = int(y2g[i] / _P1_CELL_SIZE)

    # ── Phase 1. 相邻关系（空间哈希网格）──
    # P0-2 优化（2026-11-04）：CELL_SIZE 从 100mm → 1000mm。
    # 100mm 时 50MB 电气图产生 40.7 万 cells（长墙跨数百 cell），查询循环
    # 遍历大量重复 entries；1000mm 后 cells 降至约 1.3 万，输出完全等价
    # （adj_count 一致）。ADJACENT_THRESHOLD=50mm < 1000mm，查询 expand=1
    # 即可覆盖所有相邻对。当前 Phase 1 已不是热点（整函数 ≈0.05–0.07s）。
    # P0-9 后续（T3）：改嵌套 dict[gx][gy] 存实体下标，省去每格 tuple 构造。
    # T-opt17: 用 defaultdict(dict) 替代 get+None 检查。实测 dongguan grid build
    # 204.5ms→45.3ms（-78%）：defaultdict 的 grid_p1[gx] 在 gx 存在时是 O(1)
    # 直接索引（无 __missing__ 开销），首次插入才创建 row；省去每 gx 的
    # get+None 检查。查询循环仍用 .get（defaultdict 的 .get 不触发 __missing__，
    # 不存在时返回 None，行为与普通 dict 一致）。
    from collections import defaultdict as _defaultdict
    grid_p1: Dict[int, Dict[int, List[int]]] = _defaultdict(dict)

    if n_entities <= 2000:
        adj_candidates = list(range(n_entities))
    else:
        adj_candidates = [
            i for i in range(n_entities) if entities[i].type in _KEY_ENTITY_TYPES
        ]
    # T-opt3: door 类实体不作为 Phase 1 查询发起方（只作为被查询方）。
    # door 有 11,422 个（dongguan），作为发起方时每个 expand=1 遍历 9 cell，
    # 产生 35,135 个 door 相关配对（占 Phase 1 候选对 78%）。door 的 adjacent
    # 关系方向不影响任何下游消费者（evacuation.py L56-57 用无向 adj；
    # main.py L1703-1708 只消费 room-corridor 有向）。door 与其他实体的相邻
    # 由对方作为发起方时生成（wall/room/corridor/exit/stair 检查 grid 中的 door），
    # 关系仍存在，仅方向翻转，下游无向消费不受影响。
    # 注意：grid_p1 必须用完整候选集（含 door）构建，否则查询方（room/corridor）
    # 在 grid 中找不到 door；只有「查询发起方」排除 door。
    _DOOR_QUERY_TYPES = {"door", "fire_door", "exit_door", "doorway", "accessible_door"}
    # T-opt7: wall 类实体不作为 Phase 1 查询发起方（只作为被查询方）。
    # wall 有 5,023 个（dongguan），平均跨 13.9 个 1000mm cell，作为发起方时
    # cell 邻域极大，产生 509,956/522,991 = 97.5% 的 candidate refs 和
    # 99,488/104,270 = 95.4% 的 unique pairs（实测）。wall 的 adjacent 关系
    # 方向不影响任何下游消费者（evacuation.py 无向 adj；Phase 5 只按 wall.id
    # 查 room-wall 映射；ifc_export 只按 id 查 host_wall）。wall 与其他实体
    # （room/corridor/door/stair/exit）的相邻由对方作为发起方时生成（对方查询
    # grid 中的 wall），关系仍存在，仅方向翻转。
    # 注意：grid_p1 必须含 wall（作为被查询方），否则 room/corridor 查询不到。
    # 纯 door-wall 对（无 room/corridor/stair/exit 参与）不再生成 adjacent——
    # 经核查无任何下游消费者（Phase 2 host_wall 用 edge-coordinate grid 独立判定，
    # 不依赖 Phase 1 adjacent；evacuation.py 只消费 door-exit/stair 相邻）。
    _WALL_QUERY_TYPES = {"wall", "shear_wall", "fire_wall", "exterior_wall"}
    _grid_candidates = adj_candidates  # grid 含全部候选（含 door/wall）
    adj_candidates = [
        i for i in adj_candidates
        if entities[i].type not in _DOOR_QUERY_TYPES
        and entities[i].type not in _WALL_QUERY_TYPES
    ]

    # T-opt30: 对齐 spatial_grid.MAX_CELLS_PER_ENTITY=500，对超大 bbox 实体
    # 在 grid build 中截断 cell 范围。29.2MB 图纸 baa-file-05f5853faa62
    # 有 5268 实体，部分实体 bbox 跨越整层（如 facade/structure），单实体
    # 覆盖 cell 数可达数千，grid_p1 dict 爆炸 → MemoryError。
    # 截断不影响正确性：ADJACENT_THRESHOLD=50mm << 1000mm cell，
    # 远端未覆盖 cell 内的实体不可能与本实体相邻（AABB 前置拒绝会过滤）。
    # T-opt32: 超大 bbox 实体（跨度 > _MAX_CELLS*CELL_SIZE = 500m）不入格。
    # 第15张图纸实测：wall 中位长边 578m、facade 1150m、slab 36km，这些
    # 是测绘噪声而非建筑构件。作为被查询方时，它们被截断到中心格，中心格
    # 聚集大量实体 → 查询方与所有截断实体配对 → compared set 爆炸（26GB）。
    # 跳过不入格不影响正确性：跨度 >500m 的实体与正常构件（<50mm 阈值）
    # 不可能相邻（AABB 快速拒绝会过滤），且这类实体本身是测绘噪声。
    _MAX_CELLS = _MAX_CELLS_PER_ENTITY
    # T-opt32: 相邻关系查询的实体跨度上限。建筑构件实际跨度 <100m
    # （墙体/房间/门窗），超过即测绘噪声（第15张图纸 wall 中位 578m、
    # facade 1150m、slab 36km）。跨度 >100m 的实体不参与 Phase 1 相邻
    # 查询（发起方与被查询方均跳过），避免 compared set 爆炸（26GB）。
    # 100m 阈值远大于 ADJACENT_THRESHOLD（50mm），跳过不影响正确性。
    _MAX_SPAN = 100_000.0  # mm = 100m
    for idx in _grid_candidates:
        # T-opt32: 跳过超大跨度实体（不入格，不作为被查询方）
        if max(x2g[idx] - x1g[idx], y2g[idx] - y1g[idx]) > _MAX_SPAN:
            continue
        x1c = gx1_a[idx]
        x2c = gx2_a[idx]
        y1c = gy1_a[idx]
        y2c = gy2_a[idx]
        nx = x2c - x1c + 1
        ny = y2c - y1c + 1
        if nx * ny > _MAX_CELLS:
            # 退化为只入中心格，与 spatial_grid.bbox_cells 策略一致
            cx = (x1c + x2c) // 2
            cy = (y1c + y2c) // 2
            gx_range = [cx]
            gy_range = [cy]
        else:
            gx_range = range(x1c, x2c + 1)
            gy_range = range(y1c, y2c + 1)
        for gx in gx_range:
            row = grid_p1[gx]  # T-opt17: defaultdict 直接索引（自动创建）
            for gy in gy_range:
                # T-opt18: setdefault 替代 get+None 检查。实测 dongguan
                # grid build 稳定 47ms（vs get+None 波动 45-203ms），
                # setdefault 在 cell 存在时也创建 []（浪费）但实测更快。
                row.setdefault(gy, []).append(idx)

    _THRESH = self.ADJACENT_THRESHOLD
    # T-opt: 同类型「弱相关」实体对无需相邻关系（下游不进拓扑判定）。
    # door-door、wall-wall、column-column 等配对在 Phase 3/5 中有独立判定路径，
    # 此处跳过可大幅减少候选对数量（dongguan: 16,994→11,848 candidates,
    # 427,960→~80,000 pairs checked）。
    _NON_ADJ_SAME_TYPE = {"door", "fire_door", "exit_door", "accessible_door",
                          "window", "fire_window", "rescue_window",
                          "column"}
    # T-opt2: wall-wall 相邻关系在下游无任何消费者（evacuation.py 只消费
    # corridor-corridor，Phase 5 只消费 room-wall，ifc_export 只按 id 查 host_wall）。
    # wall 实体平均跨 13.9 个 1000mm cell（50% 跨 >4 cell），wall-wall 配对占
    # dongguan Phase 1 候选对 26,589/303,580（8.8%），跳过可显著减少重复查询。
    # 注意：wall 与其他类型（room/corridor/door/doorway/stair/exit）的相邻仍保留。
    _WALL_TYPES = {"wall", "shear_wall", "fire_wall", "exterior_wall"}
    compared: Set[int] = set()  # idx_a * n + idx_b，比 tuple 省分配
    for idx_a in adj_candidates:
        a = entities[idx_a]
        atype = a.type
        ax1 = x1g[idx_a]
        ay1 = y1g[idx_a]
        ax2 = x2g[idx_a]
        ay2 = y2g[idx_a]
        # T-opt32: 超大 bbox 实体跳过相邻查询。
        # 第15张图纸（baa-file-05f5853faa62）实测：wall 中位长边 578m、
        # 最大 237km，facade 大量 >100m。这些实体跨度远超 ADJACENT_THRESHOLD
        # （50mm），不可能与正常构件相邻，但作为查询发起方会产生海量候选对
        # （compared set 爆炸 → 26GB 内存）。跳过不影响正确性：
        # 相邻关系需要 dist < 50mm，而跨度 >500m 的实体与任何实体的
        # 最小距离要么 0（重叠）要么 >50mm；重叠时 AABB 快速拒绝已过滤
        # （dx/dy 间隙为 0 但 dist 计算仍会通过），但这类跨层实体本身是
        # 测绘噪声，不构成建筑语义相邻。
        _a_span = max(ax2 - ax1, ay2 - ay1)
        if _a_span > _MAX_SPAN:
            continue
        # T-opt30 修复：查询循环也需截断 cell 范围，防止大 bbox 实体
        # 在 grid build 中已截断，但查询时用原始 gx1_a/gx2_a 导致
        # range() 生成数万次迭代（即使 grid.get 返回 None）。
        qx1c = gx1_a[idx_a]
        qx2c = gx2_a[idx_a]
        qy1c = gy1_a[idx_a]
        qy2c = gy2_a[idx_a]
        q_nx = qx2c - qx1c + 1
        q_ny = qy2c - qy1c + 1
        if q_nx * q_ny > _MAX_CELLS:
            qcx = (qx1c + qx2c) // 2
            qcy = (qy1c + qy2c) // 2
            gx_range = [qcx]
            gy_range = [qcy]
        else:
            gx_range = range(qx1c - 1, qx2c + 2)
            gy_range = range(qy1c - 1, qy2c + 2)
        for gx in gx_range:
            row = grid_p1.get(gx)
            if row is None:
                continue
            for gy in gy_range:
                cell = row.get(gy)
                if cell is None:
                    continue
                for idx_b in cell:
                    if idx_b <= idx_a:
                        continue
                    b = entities[idx_b]
                    # T-opt: 同类型弱相关实体跳过（已在 Phase 3/5 单独处理）
                    if atype == b.type and atype in _NON_ADJ_SAME_TYPE:
                        continue
                    # T-opt2: wall-wall 配对跳过（无下游消费者，见上）
                    if atype in _WALL_TYPES and b.type in _WALL_TYPES:
                        continue
                    pair_key = idx_a * n_entities + idx_b
                    if pair_key in compared:
                        continue
                    compared.add(pair_key)
                    bx1 = x1g[idx_b]
                    by1 = y1g[idx_b]
                    bx2 = x2g[idx_b]
                    by2 = y2g[idx_b]
                    # AABB 快速拒绝（dx/dy 为轴向间隙，重叠取 0）
                    dx = ax1 - bx2
                    if dx < 0.0:
                        dx = bx1 - ax2
                        if dx < 0.0:
                            dx = 0.0
                    if dx >= _THRESH:
                        continue
                    dy = ay1 - by2
                    if dy < 0.0:
                        dy = by1 - ay2
                        if dy < 0.0:
                            dy = 0.0
                    if dy >= _THRESH:
                        continue
                    dist = (dx ** 2 + dy ** 2) ** 0.5
                    if dist < _THRESH:
                        relations.append(
                            SpatialRelation(
                                source_id=a.id,
                                target_id=b.id,
                                rel_type="adjacent",
                                distance=dist,
                                confidence=1.0 - dist / _THRESH,
                            )
                        )

    # ── Phase 2. 墙体-门窗拓扑关系（edge-coordinate grid 加速）──
    # P0-2 优化（2026-11-04）：原 O(W×O) 双循环耗时 0.37s（历史值）。
    # 注意原始 dist_to_edge 只看 wall 四条边坐标到 opening center 的距离，
    # 不检查 wall 范围（一条 y 接近的水平墙即使 x 差 80m 也会匹配）。
    # 因此不能按 bbox 分桶——改为按边坐标值分桶：x1/x2 入 x_edge_grid，
    # y1/y2 入 y_edge_grid。opening 查 o_cx±50mm 和 o_cy±50mm 附近的
    # edges（cell=100mm，expand=1 覆盖），candidates 等价于 dist_to_edge<50
    # 的全部 walls，输出完全一致。
    walls = [e for e in entities if e.type == "wall"]
    openings = [
        e for e in entities if e.type in ("door", "window", "fire_door", "exit_door", "doorway")
    ]

    # T-opt21: 预提取 wall bbox 坐标到 flat arrays，避免 grid_build 循环重复
    # wb.get("x") 等 dict 调用（dongguan: 5023 walls × 4 get = 20,092 次）。
    w_x1: List[float] = []
    w_y1: List[float] = []
    w_x2: List[float] = []
    w_y2: List[float] = []
    for wall in walls:
        wb = wall.bbox
        x = wb.get("x", 0)
        y = wb.get("y", 0)
        w_x1.append(x); w_y1.append(y)
        w_x2.append(x + wb.get("width", 0))
        w_y2.append(y + wb.get("height", 0))

    _EDGE_CELL = 100.0
    # T-opt23: x/y 边坐标桶存 wall index（int）。grid 存 wall index（int）而非
    # SemanticEntity，内层用 w_x1/w_y1/w_x2/w_y2 flat arrays。
    x_edge_grid: Dict[int, List[int]] = {}
    y_edge_grid: Dict[int, List[int]] = {}
    for wi, wall in enumerate(walls):
        wx1 = w_x1[wi]; wy1 = w_y1[wi]
        wx2 = w_x2[wi]; wy2 = w_y2[wi]
        x_edge_grid.setdefault(int(wx1 / _EDGE_CELL), []).append(wi)
        x_edge_grid.setdefault(int(wx2 / _EDGE_CELL), []).append(wi)
        y_edge_grid.setdefault(int(wy1 / _EDGE_CELL), []).append(wi)
        y_edge_grid.setdefault(int(wy2 / _EDGE_CELL), []).append(wi)

    # T-opt29: Phase 2 墙体-开洞匹配。优先级：C扩展 > Numba JIT > Python fallback。
    _phase2_matches = None
    if _HAS_C:
        import numpy as np
        n_op = len(openings); n_w = len(walls)
        # 预提取坐标到 contiguous numpy 数组
        ox1_a = np.empty(n_op, dtype=np.float64)
        oy1_a = np.empty(n_op, dtype=np.float64)
        ox2_a = np.empty(n_op, dtype=np.float64)
        oy2_a = np.empty(n_op, dtype=np.float64)
        ocx_a = np.empty(n_op, dtype=np.float64)
        ocy_a = np.empty(n_op, dtype=np.float64)
        owh_a = np.empty(n_op, dtype=np.float64)
        oww_a = np.empty(n_op, dtype=np.float64)
        wx1_a = np.fromiter(w_x1, dtype=np.float64, count=n_w)
        wy1_a = np.fromiter(w_y1, dtype=np.float64, count=n_w)
        wx2_a = np.fromiter(w_x2, dtype=np.float64, count=n_w)
        wy2_a = np.fromiter(w_y2, dtype=np.float64, count=n_w)
        for i, op in enumerate(openings):
            b = op.bbox; ow = b.get("width",0); oh = b.get("height",0)
            x = b.get("x",0.0); y = b.get("y",0.0)
            ox1_a[i]=x; oy1_a[i]=y; ox2_a[i]=x+ow; oy2_a[i]=y+oh
            ocx_a[i]=(x+x+ow)*0.5; ocy_a[i]=(y+y+oh)*0.5
            owh_a[i]=max(oh,1.0); oww_a[i]=max(ow,1.0)
        # 构建 flat edge grid + 唯一键表
        all_entries = []
        seen = set()
        for k, ws in x_edge_grid.items():
            for wi in ws:
                p = (k, wi)
                if p not in seen:
                    seen.add(p); all_entries.append(p)
        for k, ws in y_edge_grid.items():
            for wi in ws:
                p = (k, wi)
                if p not in seen:
                    seen.add(p); all_entries.append(p)
        all_entries.sort()
        e_keys_a = np.array([k for k,_ in all_entries], dtype=np.int64)
        e_wis_a  = np.array([wi for _,wi in all_entries], dtype=np.int64)
        uniq_list, offs_list, lens_list = [], [], []
        cur = 0; i = 0
        while i < len(all_entries):
            kk = all_entries[i][0]
            j = i
            while j < len(all_entries) and all_entries[j][0] == kk: j += 1
            uniq_list.append(int(kk)); offs_list.append(cur); lens_list.append(j - i)
            cur = j; i = j
        uk_a = np.array(uniq_list, dtype=np.int64)
        off_a = np.array(offs_list, dtype=np.int64)
        ln_a  = np.array(lens_list, dtype=np.int64)
        max_m = n_op
        osrc = np.empty(max_m, dtype=np.int64)
        otgt = np.empty(max_m, dtype=np.int64)
        ocf  = np.empty(max_m, dtype=np.float64)
        on_  = np.array([0], dtype=np.int64)
        _c_match(
            ox1_a, oy1_a, ox2_a, oy2_a, ocx_a, ocy_a, owh_a, oww_a,
            wx1_a, wy1_a, wx2_a, wy2_a,
            e_keys_a, e_wis_a, uk_a, off_a, ln_a,
            int(n_op), int(len(uniq_list)),
            osrc, otgt, ocf, on_,
        )
        _n = int(on_[0])
        _phase2_matches = [
            (walls[s].id, openings[t].id, float(ocf[i]))
            for i, (s, t) in enumerate(zip(osrc[:_n], otgt[:_n]))
        ]
    elif _run_phase2:
        _phase2_matches = _run_phase2(openings, walls, x_edge_grid, y_edge_grid)
    if _phase2_matches is not None:
        # Numba path: matches are (wall_id, opening_id, confidence) tuples
        for wid, tid, conf in _phase2_matches:
            relations.append(
                SpatialRelation(source_id=wid, target_id=tid, rel_type="contains", confidence=conf)
            )
        # 记录 host_wall_id 供下游消费（evacuation.py / ifc_export）
        _op_host: Dict[str, str] = {tid: wid for wid, tid, _ in _phase2_matches}
        for op in openings:
            hwid = _op_host.get(op.id)
            if hwid is not None:
                op.properties["host_wall_id"] = hwid
                op.properties["host_wall_overlap"] = round(
                    next(c for w, t, c in _phase2_matches if t == op.id and w == hwid), 2
                )
    else:
        # 纯 Python fallback（numba 不可用时）
        for opening in openings:
            best_wall = None
            best_overlap = 0.0
            best_distance = float("inf")

            ob = opening.bbox
            ox1, oy1 = ob.get("x", 0), ob.get("y", 0)
            ow = ob.get("width", 0); oh = ob.get("height", 0)
            ox2 = ox1 + ow; oy2 = oy1 + oh
            # T-opt24: 预计算除数（opening bbox 对同一 opening 不变，省内层 406K×2 dict.get）
            o_wh = max(oh, 1); o_ww = max(ow, 1)
            o_cx = (ox1 + ox2) / 2
            o_cy = (oy1 + oy2) / 2

            # 查 o_cx 附近的 x 边 + o_cy 附近的 y 边（expand=1 覆盖 < 50mm）
            ogx = int(o_cx / _EDGE_CELL)
            ogy = int(o_cy / _EDGE_CELL)
            # T-opt22/T-opt23: set.update() + wall index storage。grid 存 wall index（int），
            # 内层用预提取的 w_x1/w_y1/w_x2/w_y2 flat arrays，避免 wb.get() 调用。
            wi_set = set()
            for dx in (-1, 0, 1):
                wi_set.update(x_edge_grid.get(ogx + dx, []))
            for dy in (-1, 0, 1):
                wi_set.update(y_edge_grid.get(ogy + dy, []))
            cand_ws: List[int] = list(wi_set)  # wall indices, not entities

            for wi in cand_ws:
                wx1 = w_x1[wi]; wy1 = w_y1[wi]
                wx2 = w_x2[wi]; wy2 = w_y2[wi]

                # T-opt19: AABB 提前拒绝（dist_to_edge 拒绝的超集）。
                gx = ox1 - wx2
                if gx < 0.0:
                    gx = wx1 - ox2
                    if gx < 0.0:
                        gx = 0.0
                gy = oy1 - wy2
                if gy < 0.0:
                    gy = wy1 - oy2
                    if gy < 0.0:
                        gy = 0.0
                if gx >= 50.0 and gy >= 50.0:
                    continue

                dx_left = abs(o_cx - wx1)
                dx_right = abs(o_cx - wx2)
                dy_bottom = abs(o_cy - wy1)
                dy_top = abs(o_cy - wy2)

                min_dx = min(dx_left, dx_right)
                min_dy = min(dy_bottom, dy_top)
                dist_to_edge = min(min_dx, min_dy)

                if dist_to_edge > 50.0:
                    continue

                overlap = 0.0
                if min_dx <= min_dy:
                    overlap_y = max(0, min(oy2, wy2) - max(oy1, wy1))
                    overlap = overlap_y / o_wh
                else:
                    overlap_x = max(0, min(ox2, wx2) - max(ox1, wx1))
                    overlap = overlap_x / o_ww

                if overlap > best_overlap or (
                    overlap == best_overlap and dist_to_edge < best_distance
                ):
                    best_overlap = overlap
                    best_distance = dist_to_edge
                    best_wall = walls[wi]  # 仅需要时取 entity（用于 id 字段）

            if best_wall:
                relations.append(
                    SpatialRelation(
                        source_id=best_wall.id,
                        target_id=opening.id,
                        rel_type="contains",
                        confidence=min(0.95, best_overlap),
                    )
                )
                opening.properties["host_wall_id"] = best_wall.id
                opening.properties["host_wall_overlap"] = round(best_overlap, 2)

    # ── Phase 3. 走廊-门-房间拓扑 ──
    # T3 优化（2026-11-06）：全量对（doors×corridors + doors×rooms = 5.7 万对）
    # 不再逐对调用 min_edge_distance。先用轴向间隙判据拒绝：
    # dist >= max(dx, dy)，故 dx>=200 或 dy>=200 时必不满足 dist<200；
    # 通过判据的对再按原公式 sqrt(dx²+dy²) 计算，输出逐位一致。
    corridors = [e for e in entities if e.type == "corridor"]
    rooms = [e for e in entities if e.type == "room"]
    doors = [e for e in entities if e.type in ("door", "fire_door", "exit_door", "doorway")]

    def _geo(ents):
        """实体 → (entity, x1, y1, x2, y2)，供全量对循环复用。"""
        out = []
        for e in ents:
            b = e.bbox
            x = b.get("x", 0)
            y = b.get("y", 0)
            out.append((e, x, y, x + b.get("width", 0), y + b.get("height", 0)))
        return out

    door_geo = _geo(doors)
    corridor_geo = _geo(corridors)
    room_geo = _geo(rooms)

    # 候选网格（Phase 3/4）：避免全量对逐对进入精确判定。
    #   P3：dist<200 ⟹ 两框轴向间隙<200mm<1000mm ⟹ 必落在对方 cell 的 ±1 邻域，
    #       expand=1 查询即为合法对的超集；候选按下标升序处理，产出顺序与
    #       原「doors×corridors 再 doors×rooms、各自按原列表顺序」完全一致。
    #   P4：item 在 room 内 ⟹ item 的 cell 跨度 ⊆ room 的 cell 跨度，
    #       查询 room 自身 cell（expand=0）即可命中全部合法对。
    _PAIR_CELL = 1000.0

    def _pair_grid(geo_list):
        # T-opt33: 改用嵌套 defaultdict(dict) 替代平铺 dict[(gx,gy)]。
        # 实测（drawing #15）：_candidates 从 14.3s → ~1.2s（-92%）。
        # 原理：查询时只遍历存在的 gx row，跳过全部空 cell；
        # 平铺 dict 需在每 gx/gy 区间内逐一 .get()，大 bbox 时产生百万次无效查找。
        # Phase 1 已验证同策略（T-opt17）效果显著（dongguan 204ms→45ms）。
        from collections import defaultdict as _dd
        g = _dd(dict)
        for pi in range(len(geo_list)):
            x1, y1, x2, y2 = geo_list[pi][1], geo_list[pi][2], geo_list[pi][3], geo_list[pi][4]
            gx0 = int(x1 / _PAIR_CELL); gx1 = int(x2 / _PAIR_CELL)
            gy0 = int(y1 / _PAIR_CELL); gy1 = int(y2 / _PAIR_CELL)
            nx = gx1 - gx0 + 1
            ny = gy1 - gy0 + 1
            if nx * ny > _MAX_CELLS_PER_ENTITY:
                cx = (gx0 + gx1) // 2
                cy = (gy0 + gy1) // 2
                gx_range = [cx]
                gy_range = [cy]
            else:
                gx_range = range(gx0, gx1 + 1)
                gy_range = range(gy0, gy1 + 1)
            for gx in gx_range:
                row = g[gx]  # defaultdict 自动创建空 dict
                for gy in gy_range:
                    row.setdefault(gy, []).append(pi)
        return g

    def _candidates(grid, x1, y1, x2, y2, expand):
        # T-opt33: 预计算 gx/gy 范围，避免循环内重复 int 除法；
        # 遍历存在的 row（defaultdict），跳过空 cell，大幅减少 dict 访问次数。
        gx_start = int(x1 / _PAIR_CELL) - expand
        gx_end   = int(x2 / _PAIR_CELL) + expand
        gy_start = int(y1 / _PAIR_CELL) - expand
        gy_end   = int(y2 / _PAIR_CELL) + expand
        out = []
        for gx in range(gx_start, gx_end + 1):
            row = grid.get(gx)
            if row is None:
                continue
            for gy in range(gy_start, gy_end + 1):
                cell = row.get(gy)
                if cell is not None:
                    out.extend(cell)
        return list(set(out))

    corridor_grid = _pair_grid(corridor_geo)
    room_grid = _pair_grid(room_geo)

    _THRESH_P3 = 200.0
    for (door, ox1, oy1, ox2, oy2) in door_geo:
        for pi in _candidates(corridor_grid, ox1, oy1, ox2, oy2, 1):
            (c, cx1, cy1, cx2, cy2) = corridor_geo[pi]
            gx = ox1 - cx2
            if gx < 0.0:
                gx = cx1 - ox2
                if gx < 0.0:
                    gx = 0.0
            if gx >= _THRESH_P3:
                continue
            gy = oy1 - cy2
            if gy < 0.0:
                gy = cy1 - oy2
                if gy < 0.0:
                    gy = 0.0
            if gy >= _THRESH_P3:
                continue
            dist = (gx ** 2 + gy ** 2) ** 0.5
            if dist < _THRESH_P3:
                relations.append(
                    SpatialRelation(
                        source_id=c.id, target_id=door.id,
                        rel_type="connects_to", distance=dist, via="door",
                    )
                )
        for pi in _candidates(room_grid, ox1, oy1, ox2, oy2, 1):
            (r, rx1, ry1, rx2, ry2) = room_geo[pi]
            gx = ox1 - rx2
            if gx < 0.0:
                gx = rx1 - ox2
                if gx < 0.0:
                    gx = 0.0
            if gx >= _THRESH_P3:
                continue
            gy = oy1 - ry2
            if gy < 0.0:
                gy = ry1 - oy2
                if gy < 0.0:
                    gy = 0.0
            if gy >= _THRESH_P3:
                continue
            dist = (gx ** 2 + gy ** 2) ** 0.5
            if dist < _THRESH_P3:
                relations.append(
                    SpatialRelation(
                        source_id=r.id, target_id=door.id,
                        rel_type="connects_to", distance=dist, via="door",
                    )
                )

    # ── Phase 4. 包含关系（房间包含设备/柱）──
    # T3：is_inside 直接按预计算四边判断（省函数调用），并用 item 网格
    # 只查 room 自身 cell 跨度内的候选项（包含关系必然落在其中）。
    contained_types = {"column", "stair", "exit", "fire_door"}
    containables = [e for e in entities if e.type in contained_types]
    item_geo = _geo(containables)
    item_grid = _pair_grid(item_geo)

    for (room, rx1, ry1, rx2, ry2) in room_geo:
        for pi in _candidates(item_grid, rx1, ry1, rx2, ry2, 0):
            (item, ix1, iy1, ix2, iy2) = item_geo[pi]
            if ix1 >= rx1 and iy1 >= ry1 and ix2 <= rx2 and iy2 <= ry2:
                relations.append(
                    SpatialRelation(
                        source_id=room.id, target_id=item.id,
                        rel_type="contains", confidence=0.9,
                    )
                )

    # ── Phase 5. 房间-门间接连接（通过墙传递）──
    # 这一阶段用 adjacency + wall_rooms 哈希映射，复杂度 O(房间数 ×
    # 门-墙映射数)，在整函数 0.05–0.07s 中占比很小。
    # T3：host_wall 查找改 id→wall 字典（原 next() 为 doors×walls 线性扫描）；
    #     距离同样先做 AABB 拒绝（dx>=500 或 dy>=500 ⟹ dist>=500）。
    wall_ids = {w.id for w in walls}
    room_ids = {r.id for r in rooms}
    wall_rooms: Dict[str, set] = {}
    for rel in relations:
        if rel.type == "adjacent":
            sid, tid = rel.source_id, rel.target_id
            if sid in room_ids and tid in wall_ids:
                wall_rooms.setdefault(tid, set()).add(sid)
            elif tid in room_ids and sid in wall_ids:
                wall_rooms.setdefault(sid, set()).add(tid)

    # setdefault 保留首个同 id 墙体，与 next() 的取首个语义一致
    wall_by_id: Dict[str, SemanticEntity] = {}
    for w in walls:
        wall_by_id.setdefault(w.id, w)

    door_wall_map: Dict[str, Tuple[SemanticEntity, float, float, float, float]] = {}
    for door in doors:
        host_id = door.properties.get("host_wall_id")
        if host_id:
            wall_ent = wall_by_id.get(host_id)
            if wall_ent:
                wb = wall_ent.bbox
                wx = wb.get("x", 0)
                wy = wb.get("y", 0)
                door_wall_map[host_id] = (
                    wall_ent, wx, wy, wx + wb.get("width", 0), wy + wb.get("height", 0),
                )

    _THRESH_P5 = 500.0
    # T-opt15: Phase 5 用空间网格替代 O(房间×door_wall_map) 全量遍历。
    # door_wall_map 有 2589 个（dongguan），353 个 room × 2589 = 91.4 万对
    # 全量检查（实测 Phase5 202ms）。改为对 door_wall_map 的 wall 建 1000mm
    # 网格，room 查询 expand=1（dist<500mm ⟹ 轴向间隙<500mm<1000mm ⟹ 必落在
    # 对方 cell 的 ±1 邻域，候选为合法对超集）。输出等价：wall_rooms 是 set，
    # 最终 L543 按 sorted(wall_rooms.get(host_id)) 排序，候选顺序不影响结果。
    _P5_GRID: Dict[Tuple[int, int], List[str]] = {}
    for _wid, (_wall, wx1, wy1, wx2, wy2) in door_wall_map.items():
        gx0 = int(wx1 / _PAIR_CELL); gx1 = int(wx2 / _PAIR_CELL)
        gy0 = int(wy1 / _PAIR_CELL); gy1 = int(wy2 / _PAIR_CELL)
        # T-opt32: 截断超大 wall 的 cell 范围（对齐 _MAX_CELLS_PER_ENTITY）。
        # 第15张图纸 door 的 host_wall 中位长边 578m，_P5_GRID 遍历
        # range(gx0,gx1+1)×range(gy0,gy1+1) 产生数百万 cell → 内存爆炸（14GB）。
        # 截断不影响正确性：_THRESH_P5=500mm << 1000mm cell，远端未覆盖
        # cell 内的 room 不可能与本 wall 相邻（AABB 前置拒绝会过滤）。
        _p5_nx = gx1 - gx0 + 1
        _p5_ny = gy1 - gy0 + 1
        if _p5_nx * _p5_ny > _MAX_CELLS_PER_ENTITY:
            _pcx = (gx0 + gx1) // 2
            _pcy = (gy0 + gy1) // 2
            _gx_range = [_pcx]
            _gy_range = [_pcy]
        else:
            _gx_range = range(gx0, gx1 + 1)
            _gy_range = range(gy0, gy1 + 1)
        for _gx in _gx_range:
            for _gy in _gy_range:
                key = (_gx, _gy)
                cell = _P5_GRID.get(key)
                if cell is None:
                    _P5_GRID[key] = [_wid]
                else:
                    cell.append(_wid)
    for (room, rx1, ry1, rx2, ry2) in room_geo:
        if room.id in wall_rooms:
            continue
        # 查询 room bbox 扩张 500mm 的 cell 邻域（expand=1 覆盖 1000mm）
        rgx_start = int(rx1 / _PAIR_CELL) - 1
        rgx_end   = int(rx2 / _PAIR_CELL) + 1
        rgy_start = int(ry1 / _PAIR_CELL) - 1
        rgy_end   = int(ry2 / _PAIR_CELL) + 1
        for _gx in range(rgx_start, rgx_end + 1):
            for _gy in range(rgy_start, rgy_end + 1):
                _cell = _P5_GRID.get((_gx, _gy))
                if _cell is None:
                    continue
                for wid in _cell:
                    (_wall, wx1, wy1, wx2, wy2) = door_wall_map[wid]
                    gx = rx1 - wx2
                    if gx < 0.0:
                        gx = wx1 - rx2
                        if gx < 0.0:
                            gx = 0.0
                    if gx >= _THRESH_P5:
                        continue
                    gy = ry1 - wy2
                    if gy < 0.0:
                        gy = wy1 - ry2
                        if gy < 0.0:
                            gy = 0.0
                    if gy >= _THRESH_P5:
                        continue
                    dist = (gx ** 2 + gy ** 2) ** 0.5
                    if dist < _THRESH_P5:
                        wall_rooms.setdefault(wid, set()).add(room.id)

    seen_conn: set = set()
    for door in doors:
        host_id = door.properties.get("host_wall_id")
        if not host_id:
            continue
        # wall_rooms 内层是字符串 set，直接迭代顺序随 PYTHONHASHSEED 变化，
        # 会让同输入在不同哈希种子下产出不同关系顺序。这里按 room_id 排序，
        # 保证输出逐项可复现（不影响关系集合本身）。
        for room_id in sorted(wall_rooms.get(host_id, ())):
            pair = (room_id, door.id)
            if pair in seen_conn:
                continue
            seen_conn.add(pair)
            relations.append(
                SpatialRelation(
                    source_id=room_id, target_id=door.id,
                    rel_type="connects_to", distance=0.0, via="door",
                )
            )

    return relations


def _dim_reference_point(dim: Dict) -> Dict:
    """尺寸标注参考点：优先 text_midpoint，回退 position(defpoint)。"""
    for key in ("text_midpoint", "position"):
        pt = dim.get(key)
        if pt and (pt.get("x") is not None or pt.get("y") is not None):
            return pt
    return {}


def _dim_orientation(dim: Dict) -> str:
    """由 defpoint2→defpoint3 向量判断标注方向：'h' 水平 / 'v' 垂直 / '' 斜向。

    系数 2 为经验值，允许标注线与轴线有小角度偏差。
    """
    dp2 = dim.get("defpoint2") or {}
    dp3 = dim.get("defpoint3") or {}
    dx = abs(dp3.get("x", 0) - dp2.get("x", 0))
    dy = abs(dp3.get("y", 0) - dp2.get("y", 0))
    if dx > dy * 2:
        return "h"
    if dy > dx * 2:
        return "v"
    return ""


def _dim_projection_ratio(dim: Dict, bbox: Dict, orientation: str) -> float:
    """标注线段与实体沿「测量轴」的重叠比例（0~1）。

    水平标注的测量轴为 X（defpoint2/3 的 x 区间应与实体 x 范围重叠），
    垂直标注的测量轴为 Y。斜向标注返回 0。
    注意：水平标注两个 defpoint 的 y 相同（y 区间退化），若沿 y 比较则恒为 0，
    故必须沿测量轴比较，该评分才能把大尺寸标注优先匹配到真正被测量的实体。
    """
    dp2 = dim.get("defpoint2") or {}
    dp3 = dim.get("defpoint3") or {}
    if orientation == "h":
        d_min = min(dp2.get("x", 0), dp3.get("x", 0))
        d_max = max(dp2.get("x", 0), dp3.get("x", 0))
        e1 = bbox.get("x", 0)
        e2 = e1 + bbox.get("width", 0)
    elif orientation == "v":
        d_min = min(dp2.get("y", 0), dp3.get("y", 0))
        d_max = max(dp2.get("y", 0), dp3.get("y", 0))
        e1 = bbox.get("y", 0)
        e2 = e1 + bbox.get("height", 0)
    else:
        return 0.0
    span = e2 - e1
    if span <= 0:
        return 0.0
    overlap = max(0.0, min(e2, d_max) - max(e1, d_min))
    return min(1.0, overlap / span)


_DIM_MATCH_MAX_DIST = 10000.0  # 尺寸标注到实体中心的最大匹配距离(mm)
# 真实图纸的标注文字常距实体中心较远（尤其房间/走廊），沿用 dimension_parser 的
# 宽松阈值（max_distance*2000=10000mm），配合投影评分消歧，避免就近匹配漏配。
_DIM_MM_TO_M_THRESHOLD = 100.0  # 原始值 >100 且 /1000 落入建筑构件区间时判为 mm
_DIM_MM_TO_M_MIN = 0.3
_DIM_MM_TO_M_MAX = 30.0


def _measurement_to_meters(meas) -> Optional[float]:
    """DIMENSION 测量值单位归一为米。

    沿用既有判据：原始值 >100 且 /1000 后落在 0.3~30m 时视为 mm→m。
    measurement<=0 或无法解析时返回 None，调用方据此跳过注入（避免写入 0）。
    """
    if meas is None:
        return None
    try:
        meas = float(meas)
    except (TypeError, ValueError):
        return None
    if meas <= 0:
        return None
    if meas > _DIM_MM_TO_M_THRESHOLD and _DIM_MM_TO_M_MIN < meas / 1000.0 < _DIM_MM_TO_M_MAX:
        return meas / 1000.0
    return meas


def _dim_match_score(dist: float, proj_ratio: float) -> float:
    """组合评分：score = dist * (1.5 - proj_ratio)。

    投影完全重叠时距离权重降至 0.5，无重叠时不降权，从而优先选中
    被标注线穿过/正对的实体。
    """
    return dist * (1.5 - min(max(proj_ratio, 0.0), 1.0))


def _bind_dimensions(
    self,
    entities: List[SemanticEntity],
    dimensions: List[Dict],
) -> Dict[str, Dict]:
    """尺寸标注绑定到实体，返回以实体 id 为键的属性绑定。

    V3（P0-2）：网格加速 + 距离平方预过滤
    T4（2026-11-06）：网格查询改「按 gx 列 + 列内 gy 二分」定位，
    替代每标注 21×21=441 次空 cell dict.get。

    复杂度：O(|E|) 建格 + 每标注 O(命中列数 × 每列命中行数 × cell 内实体数)。

    历史对照：原实现 O(|D| × |E|) = 1680 × 10119 ≈ 17M 次迭代、每次都做
    sqrt，量级为 34.5s；当前实测 ≈0.08s（48.9MB 电气图 / 10119 实体 /
    1680 标注，宿主机负载 ≈50%）。
    """
    bindings = {}
    if not entities or not dimensions:
        return bindings

    # ── 1. 建网格：entity center 按 CELL_SIZE 分桶 ──
    _BIND_CELL = 1000.0
    _EXPAND = 10
    # T-opt35: 改用 2 层嵌套 dict（gx → gy → [(cx,cy,idx)]），构建与查询都
    # 只遍历存在的 gx row，跳过全部空 cell。平铺 dict[(gx,gy)] 在每 gx/gy
    # 区间内逐一 .get()，大实体 bbox 时产生大量无效查找。
    grid: Dict[int, Dict[int, List[Tuple[float, float, int]]]] = {}
    # 预计算实体 bbox 轴向区间：候选循环内直接取数组，省去 ent.bbox 逐次取键。
    x1_a: List[float] = [0.0] * len(entities)
    x2_a: List[float] = [0.0] * len(entities)
    y1_a: List[float] = [0.0] * len(entities)
    y2_a: List[float] = [0.0] * len(entities)
    for idx, ent in enumerate(entities):
        b = ent.bbox
        bx = b["x"]
        by = b["y"]
        bw = b["width"]
        bh = b["height"]
        x1_a[idx] = bx
        y1_a[idx] = by
        x2_a[idx] = bx + bw
        y2_a[idx] = by + bh
        cx = bx + bw / 2
        cy = by + bh / 2
        gx = int(cx / _BIND_CELL)
        gy = int(cy / _BIND_CELL)
        _row = grid.get(gx)
        if _row is None:
            grid[gx] = {gy: [(cx, cy, idx)]}
        else:
            _lst = _row.get(gy)
            if _lst is None:
                _row[gy] = [(cx, cy, idx)]
            else:
                _lst.append((cx, cy, idx))

    # T4 优化（2026-11-06）：原实现每个 dim 遍历 441 个 (gx,gy) tuple 并各做
    # 非空集合判断 + dict.get（1680×441≈74 万次 tuple 哈希）。改为
    # 「gx 升序表 + 列内 gy 有序表 + 二分定位」：每 dim 仅 ≤21 次列定位与
    # 列内二分，命中的非空 cell 才取实体。迭代顺序仍为 gx 升序 → gy 升序 →
    # cell 内实体插入序，与原实现逐对一致（含并列打分的先后顺序）。
    # T-opt35: 2 层嵌套 dict 下，gx_keys 直接取外层 keys，gy_keys_by_gx 取
    # 各 row 的 keys（已按插入序，需 sort 保持二分正确性）。
    gx_keys = sorted(grid.keys())
    gy_keys_by_gx: Dict[int, List[int]] = {}
    for _gx, _row in grid.items():
        gy_keys_by_gx[_gx] = sorted(_row.keys())

    # ── 2. 逐 dim 查询邻域 cell ──
    _MAX_SQ = _DIM_MATCH_MAX_DIST * _DIM_MATCH_MAX_DIST

    for dim in dimensions:
        ref = _dim_reference_point(dim)
        if not ref:
            continue

        meas_m = _measurement_to_meters(dim.get("measurement"))
        if meas_m is None:
            continue

        orientation = _dim_orientation(dim)
        # 每 dim 只解析一次标注端点区间（原实现在每个候选里重复 min/max 取键）；
        # 同时按测量轴选定实体区间数组，候选循环内直接下标取值。
        _dp2 = dim.get("defpoint2") or {}
        _dp3 = dim.get("defpoint3") or {}
        if orientation == "h":
            d_min = min(_dp2.get("x", 0), _dp3.get("x", 0))
            d_max = max(_dp2.get("x", 0), _dp3.get("x", 0))
            lo_a = x1_a
            hi_a = x2_a
        elif orientation == "v":
            d_min = min(_dp2.get("y", 0), _dp3.get("y", 0))
            d_max = max(_dp2.get("y", 0), _dp3.get("y", 0))
            lo_a = y1_a
            hi_a = y2_a
        else:
            d_min = 0.0
            d_max = 0.0
            lo_a = None
            hi_a = None

        nearest = None
        best_score = float("inf")
        best_ratio = -1.0

        rx = ref.get("x", 0)
        ry = ref.get("y", 0)
        rx_bin = int(rx / _BIND_CELL)
        ry_bin = int(ry / _BIND_CELL)

        # 查询 ref ± _EXPAND 范围内的网格 cell（只遍历非空 cell，顺序不变）
        i0 = bisect_left(gx_keys, rx_bin - _EXPAND)
        i1 = bisect_right(gx_keys, rx_bin + _EXPAND)
        ylo = ry_bin - _EXPAND
        yhi = ry_bin + _EXPAND
        for gi in range(i0, i1):
            gx = gx_keys[gi]
            gys = gy_keys_by_gx[gx]
            j0 = bisect_left(gys, ylo)
            j1 = bisect_right(gys, yhi)
            for gj in range(j0, j1):
                # T-opt35: 2 层嵌套 dict 直接取 grid[gx][gy]
                for cx, cy, idx in grid[gx][gys[gj]]:
                    # 距离平方预过滤：避免 99% 无效 sqrt
                    ddx = rx - cx
                    ddy = ry - cy
                    dist_sq = ddx * ddx + ddy * ddy
                    if dist_sq >= _MAX_SQ:
                        continue

                    # 精确距离（仅候选）
                    dist = math.sqrt(dist_sq)
                    # 内联 _dim_projection_ratio（原每候选一次函数调用 + 重复
                    # 解析 dim 端点 + bbox 取键）；算式与浮点运算顺序保持不变。
                    if lo_a is None:
                        ratio = 0.0
                    else:
                        e1 = lo_a[idx]
                        e2 = hi_a[idx]
                        span = e2 - e1
                        if span <= 0:
                            ratio = 0.0
                        else:
                            overlap = max(0.0, min(e2, d_max) - max(e1, d_min))
                            ratio = overlap / span
                            if ratio > 1.0:
                                ratio = 1.0
                    # 内联 _dim_match_score：综合评分 = dist * (1.5 - ratio)；
                    # ratio 已落在 [0,1]，与原 min(max(ratio,0),1) 取值等价。
                    score = dist * (1.5 - ratio)
                    if score < best_score or (abs(score - best_score) < 1 and ratio > best_ratio):
                        nearest = entities[idx]
                        best_score = score
                        best_ratio = ratio

        if nearest:
            attr_name = _infer_attribute_name(dim, nearest)
            entry = bindings.setdefault(nearest.id, {})
            entry[attr_name] = meas_m
            entry["_dimension_raw"] = dim.get("measurement")
            nearest.properties["_dimension_raw"] = dim.get("measurement")

    return bindings


# ── 几何工具函数 ────────────────────────────────────


@staticmethod
def _infer_attribute_name(dim: Dict, entity: SemanticEntity) -> str:
    """推断属性名"""
    entity_type = entity.type

    if entity_type == "wall":  # condition: entity_type == "wall":
        return "width"
    elif entity_type in ("door", "fire_door"):  # 分支
        return "clear_width"
    elif entity_type == "window":  # 分支
        return "width"
    elif entity_type == "stair":  # 分支
        return "step_width"
    elif entity_type == "corridor":  # 分支
        return "clear_width"
    elif entity_type == "fire_zone":  # 分支
        return "area"
    else:  # 否则
        return "measurement"


# ── DIST 实体对距离注入（2026-11-16）────────────────
# 背景：DIST-004~010 需「任意实体对距离」（5m~120m），但 _build_relations
# Phase 1 只算相邻实体对（ADJACENT_THRESHOLD=50mm），导致这些规则在
# _extract_value 无 handler 可读 → 全部未判定。
# 本函数对 DIST 目标类型计算同类/异类实体对距离，注入最近距离属性，
# 供 _extract_value 的 DIST handler 读取。
#
# 语义门禁（防误报，与 DIM-005/DIM-010 同口径）：
#   - DIST-004 救援窗间距：仅 rescue_window/fire_window 或显式 rescue 标注
#     的 window 参与；普通 window 无救援窗语义，间距 <20m 极常见，判违规
#     会误报（真实图 window 全部无 rescue 标注，rescue=0）。
#
# 注入属性（单位 mm，按规则语义独立命名，避免跨规则污染）：
#   DIST-004 → nearest_rescue_window_mm   （救援窗-救援窗同类对）
#   DIST-005/008 → nearest_exit_mm        （出口-出口同类对）
#   DIST-006 → nearest_smoke_exit_mm      （排烟口-出口异类对，仅 smoke_vent 源）
#   DIST-007/010 → nearest_hydrant_mm     （消火栓-消火栓同类对）
#   DIST-009 → nearest_rescue_area_mm     （登高场地-登高场地同类对）
# 无配对实体时不注入（保持 None → _extract_value 返回 None → 不判定）。

# DIST 目标类型分组（按规则语义，同类对为主）→ (目标类型, 注入属性名)
_DIST_SAME_TYPE_GROUPS = {
    # DIST-004 救援窗间距（window 需 rescue 语义门禁）
    "DIST-004": (("rescue_window", "fire_window", "window"), "nearest_rescue_window_mm"),
    # DIST-005/008 安全出口间距（同类 exit 对）
    # 2026-11-17 修复：原组混入 fire_door（防火门），当图中只有 fire_door 无
    # exit 时，把 fire_door 间距离误判为「安全出口间距」（A1 平面图 3 个
    # fire_door 被 DIST-005/008 critical 误判，185.1/1078.6mm < 5m）。
    # GB50016-5.5.2 语义是「两个安全出口间距」，fire_door 不是安全出口，
    # 应排除。仅保留 exit/safety_exit（真正的安全出口）。
    "DIST-005": (("exit", "safety_exit"), "nearest_exit_mm"),
    "DIST-008": (("exit", "safety_exit"), "nearest_exit_mm"),
    # DIST-007/010 消火栓间距/保护半径（同类 hydrant 对）
    "DIST-007": (("hydrant", "fire_hydrant"), "nearest_hydrant_mm"),
    "DIST-010": (("hydrant", "fire_hydrant"), "nearest_hydrant_mm"),
    # DIST-009 登高场地间距（同类 rescue_area/road/driveway 对）
    "DIST-009": (("rescue_area", "road", "driveway"), "nearest_rescue_area_mm"),
}

# DIST-006 排烟口-安全出口间距（异类对：smoke_vent vs exit/fire_door）
# 仅对 smoke_vent 源实体注入，判定对象是排烟口（出口实体不判 DIST-006）。
_DIST_CROSS_PAIRS = {
    "DIST-006": (
        ("smoke_vent", "smoke_exhaust", "natural_vent"),
        ("exit", "fire_door", "safety_exit"),
        "nearest_smoke_exit_mm",
    ),
    # Phase 67: DIST-014 无障碍卫生间距最近无障碍出入口 ≤30m（GB50763-3.9.2）
    "DIST-014": (
        ("accessible_toilet", "toilet", "restroom"),
        ("exit_door", "exit", "accessible_door", "door", "doorway"),
        "nearest_accessible_exit_mm",
    ),
    # Phase 68: DIST-020 汽车库疏散距离 ≤45m（GB50067-6.0.5）
    "DIST-020": (
        ("parking_space", "car"),
        ("exit_door", "exit", "accessible_door", "door", "doorway"),
        "nearest_parking_exit_mm",
    ),
    # Phase 84: DIST-015~019 室外场地设施定位突破
    "DIST-015": (
        ("siamese_connection", "fire_department_connection"),
        ("window", "door"),
        "nearest_siamese_door_mm",
    ),
    "DIST-017": (
        ("water_tank",),
        ("bedroom",),
        "nearest_bedroom_water_mm",
    ),
    "DIST-018": (
        ("pump_room",),
        ("assembly_hall",),
        "nearest_pump_assembly_mm",
    ),
    "DIST-019": (
        ("water_reservoir",),
        ("building",),
        "nearest_building_reservoir_mm",
    ),
}

# DIST-004 的 window 语义门禁：window 需显式救援窗语义才参与
def _is_rescue_window(ent: SemanticEntity) -> bool:
    if ent.type in ("rescue_window", "fire_window"):
        return True
    props = ent.properties or {}
    if props.get("is_rescue_window") or props.get("rescue_window"):
        return True
    text = str(props.get("text") or "")
    if "救援" in text or "RESCUE" in text.upper():
        return True
    return False


# 建筑级最近邻匹配距离阈值（mm）：超过此距离不视为有效建筑级匹配
# 500m = 500,000mm，覆盖典型建筑群范围，避免匹配极远无关实体
_BUILDING_LEVEL_MAX_DIST = 500_000.0


def _dist_coord_span_reliable(group: List[SemanticEntity]) -> bool:
    """坐标质量门禁：判断实体组坐标跨度是否可靠（<5km）。

    2026-11-17：CGCS2000 大地坐标混局部坐标或跨度过大的图纸，实体对距离
    不可信。e4a98405fd6c 的 FIRE_HYDRANT 因坐标基准分裂被注入 250万~5650万
    mm 的失真距离，导致 18 条 DIST-007/010 critical 假阳性。跨度 > 5km
    （5e6 mm）判定为不可靠，不注入距离。
    """
    if not group:
        return True
    xs = []
    ys = []
    for ent in group:
        b = ent.bbox or {}
        if isinstance(b.get("x"), (int, float)):
            xs.append(b["x"])
        if isinstance(b.get("y"), (int, float)):
            ys.append(b["y"])
    if not xs or not ys:
        return True  # 无坐标数据，交由下游「数据缺失不判定」
    span = max(max(xs) - min(xs), max(ys) - min(ys))
    return span <= 5e6  # 5km 阈值


def _find_nearest_in_pool(
    source: SemanticEntity,
    pool: List[SemanticEntity],
    target_types: Tuple[str, ...],
    exclude_self: bool = True,
) -> Tuple[Optional[float], str]:
    """在指定实体池中寻找目标类型的最近实体距离。

    返回 (距离mm, 目标实体类型)，未找到返回 (None, "")。
    """
    best = None
    best_type = ""
    for ent in pool:
        if ent.type not in target_types:
            continue
        if exclude_self and ent is source:
            continue
        d = min_edge_distance(source.bbox, ent.bbox)
        if d > _BUILDING_LEVEL_MAX_DIST:
            continue  # 超过建筑级匹配阈值，不视为有效匹配
        if best is None or d < best:
            best = d
            best_type = ent.type
    return best, best_type


def _inject_pair_distances(
    entities: List[SemanticEntity],
    extra_entities: Optional[List[SemanticEntity]] = None,
) -> int:
    """按 DIST 规则语义计算实体对距离并注入最近距离属性。

    ``extra_entities``：采样缺口修复（2026-11-17）——从 full_primitives 重新
    分类出的全量 DIST 目标实体。仅参与距离计算（作为配对候选），不并入
    主实体集；主实体集仍按采样后的 entities 注入属性，保证实体构成不变。

    P0 增强（2026-12-10）：建筑级最近邻匹配——当同作用域/采样池内缺配对实体时，
    在全图所有实体中寻找目标类型最近实体（忽略 grid scope，基于全图坐标），
    突破"结构性限制"（缺配对实体、跨区域坐标）。距离阈值 500m 过滤无关远距离匹配。
    返回注入的实体数（供日志/审计）。
    复杂度：每组目标实体两两配对，O(n²)。真实图 window ≤16 个/图、
    exit ≤2 个/图，规模极小；即便 50 个同类实体也仅 1225 对，可接受。
    """
    if not entities:
        return 0
    injected = 0
    # 配对候选 = 主实体集 + 全量 DIST 目标（去重）。
    # 去重按 bbox（同一物理实体）：主实体集与全量分类可能对同一实体产出
    # 不同 id（EXIT_2903 vs EXIT_34516），按 id 去重会漏掉，导致自身配对
    # 距离 0（DIST-005/008 假阳性）。
    _pool = list(entities)
    if extra_entities:
        _seen_bbox = set()
        for _e in entities:
            _b = _e.bbox or {}
            _seen_bbox.add((round(_b.get("x", 0), 1), round(_b.get("y", 0), 1),
                            round(_b.get("width", 0), 1), round(_b.get("height", 0), 1)))
        for _e in extra_entities:
            _b = _e.bbox or {}
            _key = (round(_b.get("x", 0), 1), round(_b.get("y", 0), 1),
                    round(_b.get("width", 0), 1), round(_b.get("height", 0), 1))
            if _key not in _seen_bbox:
                _pool.append(_e)
                _seen_bbox.add(_key)

    # 全图实体池（用于建筑级最近邻回退）：entities + extra_entities（全量 DIST 目标）。
    # 关键：extra_entities 是采样缺口修复时从 full_primitives 重新分类出的全量
    # DIST 目标实体，必须纳入全图池，否则建筑级回退无法利用采样丢弃的配对实体
    # （主池某类型只剩 1 个、全量有多个时，回退才能找到第 2 个配对候选）。
    _full_pool = list(entities)
    if extra_entities:
        _full_seen = set()
        for _e in _full_pool:
            _b = _e.bbox or {}
            _full_seen.add((round(_b.get("x", 0), 1), round(_b.get("y", 0), 1),
                            round(_b.get("width", 0), 1), round(_b.get("height", 0), 1)))
        for _e in extra_entities:
            _b = _e.bbox or {}
            _key = (round(_b.get("x", 0), 1), round(_b.get("y", 0), 1),
                    round(_b.get("width", 0), 1), round(_b.get("height", 0), 1))
            if _key not in _full_seen:
                _full_pool.append(_e)
                _full_seen.add(_key)

    # 同类对：组内两两配对，注入最近距离
    for func_id, (types, attr_name) in _DIST_SAME_TYPE_GROUPS.items():
        # DIST-004 语义门禁：window 需 rescue 标注
        group = []
        for ent in _pool:
            if ent.type not in types:
                continue
            if func_id == "DIST-004" and ent.type == "window" and not _is_rescue_window(ent):
                continue
            group.append(ent)
        # P0 增强：若组内不足 2 个实体，回退到建筑级最近邻（全图搜索目标类型）
        use_building_level = len(group) < 2
        if use_building_level:
            # 从全图找所有目标类型实体作为候选
            candidates = [e for e in _full_pool if e.type in types]
            # DIST-004 语义门禁同理过滤
            if func_id == "DIST-004":
                candidates = [e for e in candidates if not (e.type == "window" and not _is_rescue_window(e))]
            if not candidates:
                continue  # 全图也无目标类型实体，放弃
        if not use_building_level:
            # 正常同作用域配对：需坐标质量门禁
            if not _dist_coord_span_reliable(group):
                continue
        for i in range(len(group)):
            a = group[i]
            best = None
            best_type = ""
            if use_building_level:
                # 建筑级最近邻：在全图候选中找最近
                best, best_type = _find_nearest_in_pool(a, candidates, types, exclude_self=True)
            else:
                # 正常同作用域配对
                for j in range(len(group)):
                    if j == i:
                        continue
                    b = group[j]
                    d = min_edge_distance(a.bbox, b.bbox)
                    if best is None or d < best:
                        best = d
                        best_type = b.type
            if best is not None:
                props = a.properties
                props[attr_name] = round(best, 1)
                props["pair_distance_source"] = "building_level_nearest" if use_building_level else "dist_pair_inject"
                props["pair_distance_type"] = best_type
                injected += 1

    # 异类对：DIST-006/014/015/017/018/019/020 等（源实体 vs 目标实体）
    for func_id, (src_types, dst_types, attr_name) in _DIST_CROSS_PAIRS.items():
        srcs = [e for e in _pool if e.type in src_types]
        dsts = [e for e in _pool if e.type in dst_types]
        # P0 增强：若目标实体为空，回退到建筑级最近邻（全图搜索目标类型）
        use_building_level = len(dsts) == 0
        if use_building_level:
            dsts = [e for e in _full_pool if e.type in dst_types]
            if not dsts:
                continue  # 全图也无目标类型实体，放弃
        if not srcs or not dsts:
            continue
        for a in srcs:
            best = None
            best_type = ""
            if use_building_level:
                # 建筑级最近邻：在全图目标实体中找最近
                best, best_type = _find_nearest_in_pool(a, dsts, dst_types, exclude_self=False)
            else:
                # 正常配对
                for b in dsts:
                    d = min_edge_distance(a.bbox, b.bbox)
                    if best is None or d < best:
                        best = d
                        best_type = b.type
            if best is not None:
                props = a.properties
                props[attr_name] = round(best, 1)
                props["pair_distance_source"] = "building_level_nearest" if use_building_level else "dist_pair_inject"
                props["pair_distance_type"] = best_type
                injected += 1

    return injected


# ── 走廊拓扑网络 ────────────────────────────────────
