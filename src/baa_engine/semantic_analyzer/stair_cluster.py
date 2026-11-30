"""P5：平行线群聚类识别 stair 踏步 LINE。

背景：layer="0" 单层图纸中，楼梯往往由一组等距排列的 LINE（踏步边）表达，
而没有明确的 CIRCLE 或标注了 "stair" / "MERDVDEN" 等关键词的图层。
本模块通过以下几何特征检测并合成 stair 实体：
  - 平行且同向（角度差 < TOLERANCE_ANGLE_DEG）
  - 长度落在合理踏步宽区间 [MIN_TREAD_MM, MAX_TREAD_MM]
  - 相邻中线投影间距在预期步深范围内
  - 簇内至少包含 MIN_LINES 条线段

输出为追加到语义分析结果中的新增 SemanticEntity，type="stair"。
用法::

    from src.baa_engine.semantic_analyzer.stair_cluster import detect_stair_clusters
    clusters = detect_stair_clusters(primitives)
"""

from __future__ import annotations

import math
from collections import defaultdict
from typing import List, Dict, Tuple

# ── 可调阈值 ───────────────────────────────────────────────────────────────
# 注意：MIN/MAX_TREAD_MM 过滤的是「踏步线长度」即梯段净宽（真实楼梯
# 800~3000mm），不是单步宽。单步宽（步深）由 STEP_DEPTH_RANGE 限定。
MIN_TREAD_MM = 100        # 最小有效踏步线长度（mm）
MAX_TREAD_MM = 3000       # 最大有效踏步线长度（mm）＝梯段净宽上限
STEP_DEPTH_RANGE = (120, 500)   # 单步步深典型范围（mm），即相邻平行线法线间距
STEP_DEPTH_MAX_GAP = 600        # 连续两步间允许的最大累积间距上限
MIN_LINES = 5                   # 构成楼梯最少并行线数（真实楼梯 ≥5 步；
                                # 4 线短簇是窗台/矮墙线，东莞通实测 6 簇全为噪声）
TOLERANCE_ANGLE_DEG = 15        # 角度对齐容忍度（°）
BUCKET_ANGLE_STEP = 30          # 初始分组桶步长（°）
# 横向共线带合并容差（mm）：同一楼梯踏步线沿梯段方向应横向重叠，
# 超过该容差视为不同楼梯（避免横向相距数万毫米的平行线被误并）。
_LATERAL_OVERLAP_TOL = 2000.0
# 踏步线长度一致性下限（min/max 比例）：同一梯段的踏步线长度应相近，
# 低于该比例视为混入装饰线/散线，不作为楼梯簇。
_LENGTH_CONSISTENCY_RATIO = 0.5
# 踏步线长度下限（mm）：楼梯踏步线长度即梯段净宽，真实楼梯 ≥800mm；
# 200mm 等长细线群是窗框百叶/格栅装饰线（东莞通实测 5 簇 6×200mm 线、
# bbox 高 24.6m 全为窗线），须排除。
_MIN_TREAD_LINE_LENGTH_MM = 600.0
# 梯段紧凑性上限（mm）：单跑梯段是紧凑区域，bbox 最大边不超过该值。
# 真实单跑楼梯 ≤ ~5m（东莞通最大合法簇 bbox 长 4545mm）；超限者（如 A23
# P5_STAIR_007348 的 12 条踏步中点横跨 22m）是同角度桶/横向带内混入的
# 远端平行线，非单跑楼梯，判为 over-cluster 拒绝。
MAX_FLIGHT_BBOX_MM = 10000.0


# ── 接口归一 ──────────────────────────────────────────────────────────────
# 生产管线传入的是 drawing_parser.RawPrimitive 对象（dxf_type/properties/bbox
# 属性，LINE 端点在 properties.start_point/end_point），历史 dict mock 用例
# （_length_mm + start/end）也须继续可用。统一在访问器层做鸭子归一，
# 算法主体零改动。此前两侧接口不匹配导致 AttributeError 被 main.py 的
# P5 兜底 except 静默吞掉，P5 在真实图纸上从未产出过实体。


def _line_length(p) -> float:
    """返回 LINE 实体的几何长度（mm），支持 dict / RawPrimitive。"""
    if isinstance(p, dict):
        return p.get("_length_mm") or 0.0
    props = getattr(p, "properties", None) or {}
    length = props.get("length")
    if length is None:
        bbox = getattr(p, "bbox", None) or {}
        length = max(abs(bbox.get("width", 0) or 0), abs(bbox.get("height", 0) or 0))
    try:
        return float(length)
    except (TypeError, ValueError):
        return 0.0


def _line_points(p):
    """LINE 端点 (start_dict, end_dict)；整体缺失时 (None, None)。"""
    if isinstance(p, dict):
        return (p.get("start"), p.get("end"))
    props = getattr(p, "properties", None) or {}
    s = props.get("start_point")
    e = props.get("end_point")
    if s is None and e is None:
        return (None, None)
    return (s or {}, e or {})


def _xy(pt, key: str) -> float:
    if not isinstance(pt, dict):
        return 0.0
    try:
        return float(pt.get(key, 0) or 0)
    except (TypeError, ValueError):
        return 0.0


def _line_midpoint(p):
    s, e = _line_points(p)
    if s is None and e is None:
        # 端点缺失时退化为 bbox 中心（RawPrimitive 恒有 bbox）
        bbox = (p.get("bbox") if isinstance(p, dict) else getattr(p, "bbox", None)) or {}
        return (
            float(bbox.get("x", 0) or 0) + float(bbox.get("width", 0) or 0) / 2.0,
            float(bbox.get("y", 0) or 0) + float(bbox.get("height", 0) or 0) / 2.0,
        )
    return (
        (_xy(s, "x") + _xy(e, "x")) / 2.0,
        (_xy(s, "y") + _xy(e, "y")) / 2.0,
    )


def _line_angle_deg(p) -> float:
    s, e = _line_points(p)
    dx = _xy(e, "x") - _xy(s, "x")
    dy = _xy(e, "y") - _xy(s, "y")
    if dx == 0 and dy == 0:
        # 端点缺失：退回 properties.angle（ezdxf 0~360° 方向角，模 180 归一为线方向）
        if not isinstance(p, dict):
            props = getattr(p, "properties", None) or {}
            angle = props.get("angle")
            if angle is not None:
                try:
                    return float(angle) % 180.0
                except (TypeError, ValueError):
                    pass
        return 0.0
    angle = math.degrees(math.atan2(dy, dx))
    if angle < 0:
        angle += 180.0
    return angle


def _snap_angle(angle: float) -> int:
    """将角度 snap 到 BUCKET_ANGLE_STEP 的整数倍。"""
    return round(angle / BUCKET_ANGLE_STEP) * BUCKET_ANGLE_STEP


def _build_candidates(primitives) -> List[Dict]:
    """过滤出满足长度要求的 LINE 候选对象（dict / RawPrimitive 皆可）。"""
    candidates = []
    for p in primitives:
        if isinstance(p, dict):
            if p.get("dxf_type") != "LINE":
                continue
            handle = p.get("handle")
            layer = p.get("layer", "")
        else:
            if getattr(p, "dxf_type", "") != "LINE":
                continue
            handle = getattr(p, "handle", None)
            layer = getattr(p, "layer", "") or ""
        # 图层守卫（2026-11-29）：非建筑构件层（尺寸标注/符号/装饰/家具等）
        # 的 LINE 不是楼梯踏步线。A23 P5_STAIR_007349 的 5 条线全部在
        # layer=PUB_DIM（公共尺寸标注层），是尺寸标注线而非踏步线。
        # 与 P1 _mark_evacuation_doors_impl 的 _NON_BUILDING_DOOR_KWS 同口径。
        _NON_BUILDING_LAYER_KWS = frozenset({
            "DIM", "DIMENSION", "ANNO", "ANNOTATION", "SYMBOL", "MARKER",
            "HATCH", "FURNITURE", "TEXT", "TITLE", "PUB_", "GRID", "AXIS",
        })
        layer_upper = (layer or "").upper()
        if any(kw in layer_upper for kw in _NON_BUILDING_LAYER_KWS):
            continue
        length = _line_length(p)
        if length < MIN_TREAD_MM or length > MAX_TREAD_MM:
            continue
        mid = _line_midpoint(p)
        angle = _line_angle_deg(p)
        candidates.append({
            "handle": handle,
            "mid": mid,
            "angle": angle,
            "length": length,
            "_raw": p,
        })
    return candidates


def detect_stair_clusters(primitives: List) -> List[Dict]:
    """从原始图元列表中检测 stair 踏步并行线簇（dict / RawPrimitive 皆可）。

    算法：将候选 LINE 按角度分桶 → 对每桶内的线沿**法线方向**投影（步深轴），
    先按横向位置做共线带分组（踏步线必须横向重叠），再滑动窗口寻找连续
    子序列使相邻投影间距落在 STEP_DEPTH_RANGE 内，并做长度一致性守卫。

    注：早期实现把投影轴取为「连线方向」，对竖直踏步线即 x 轴，导致横向
    相距数万毫米的平行线被误认为同一楼梯（东莞通实测产出 64 个噪声簇）。
    法线投影 + 横向带分组 + 长度一致性守卫后，同图噪声簇降为 0~1。
    """
    candidates = _build_candidates(primitives)
    if len(candidates) < MIN_LINES:
        return []

    # ── Step 0: 图纸有效范围（坐标合理性守卫）──
    # A23 P5_STAIR_007349（x=37, y=-2595 靠图框）L=1442 未超 10m 紧凑性阈值，
    # 但 bbox 落在图纸有效范围外（y 为负，远离主体图元），属坐标异常而非
    # 真实楼梯。从**主体图元**（排除候选踏步线自身）bbox 计算图纸有效范围，
    # 簇 bbox 中心落在有效范围外（超出 EDGE_TOL_MM）即拒绝。
    # 排除候选线：候选线本身可能是离群标注线（如 007349 的 PUB_DIM 线），
    # 若计入会撑大有效范围，使坐标守卫失效。与 P1 _inject_implicit_exits
    # 同口径：min/max 跟踪，跳过零维图元。
    _candidate_handles = {c["handle"] for c in candidates if c["handle"] is not None}
    _min_x = _min_y = float("inf")
    _max_x = _max_y = float("-inf")
    _has_extent = False
    for _p in primitives:
        # 排除候选踏步线（其 handle 在候选集合中）——主体图元才是有效范围。
        _ph = getattr(_p, "handle", None) if not isinstance(_p, dict) else _p.get("handle")
        if _ph is not None and _ph in _candidate_handles:
            continue
        # 接口归一：dict mock 无 bbox，用 start/end 端点（与 _line_midpoint 同口径）；
        # RawPrimitive 用 bbox 字段。
        if isinstance(_p, dict):
            _s = _p.get("start") or {}
            _e = _p.get("end") or {}
            _px1 = float(_s.get("x", 0) or 0); _py1 = float(_s.get("y", 0) or 0)
            _px2 = float(_e.get("x", 0) or 0); _py2 = float(_e.get("y", 0) or 0)
            if _px1 == _px2 and _py1 == _py2:
                continue
            if _px1 < _min_x: _min_x = _px1
            if _px2 > _max_x: _max_x = _px2
            if _py1 < _min_y: _min_y = _py1
            if _py2 > _max_y: _max_y = _py2
            _has_extent = True
            continue
        _bb = getattr(_p, "bbox", None) or {}
        _w = _bb.get("width", 0) or 0
        _h = _bb.get("height", 0) or 0
        if _w <= 0 and _h <= 0:
            continue
        _px = _bb.get("x", 0) or 0
        _py = _bb.get("y", 0) or 0
        if _px < _min_x:
            _min_x = _px
        if _px + _w > _max_x:
            _max_x = _px + _w
        if _py < _min_y:
            _min_y = _py
        if _py + _h > _max_y:
            _max_y = _py + _h
        _has_extent = True
    # 无有效范围（全零维图元或全部是候选线）时跳过坐标守卫，交由紧凑性守卫兜底。
    _coord_guard_active = _has_extent and (_max_x - _min_x) > 0 and (_max_y - _min_y) > 0
    # 坐标异常容差（mm）：簇 bbox 中心距图纸有效边界超过该值视为落在有效范围外。
    # 1000mm 与 P1 贴边容差同量级；真实楼梯中心必在图纸主体内，远离边界。
    _COORD_EDGE_TOL_MM = 1000.0

    def _outside_drawing(cx, cy) -> bool:
        """簇 bbox 中心是否落在图纸有效范围外（坐标异常）。"""
        if not _coord_guard_active:
            return False
        if cx < _min_x - _COORD_EDGE_TOL_MM or cx > _max_x + _COORD_EDGE_TOL_MM:
            return True
        if cy < _min_y - _COORD_EDGE_TOL_MM or cy > _max_y + _COORD_EDGE_TOL_MM:
            return True
        return False

    # ── Step 1: 按角度分桶 ──────────────────────────────────────────────────
    buckets: Dict[int, List[Dict]] = defaultdict(list)
    for c in candidates:
        buckets[_snap_angle(c["angle"])].append(c)

    clusters: List[Dict] = []

    for _angle_bin, group in buckets.items():
        if len(group) < MIN_LINES:
            continue

        # 取组内中位角度作为参考方向角
        angles = sorted(c["angle"] for c in group)
        ref_angle = angles[len(angles) // 2]
        ref_rad = math.radians(ref_angle)

        # 方向单位向量（沿 LINE 自身走向）与法线单位向量（步深轴）。
        dir_x = math.cos(ref_rad)
        dir_y = math.sin(ref_rad)
        norm_x = -dir_y
        norm_y = dir_x

        def _depth_proj(c: Dict) -> float:
            """法线投影 = 步深位置（相邻踏步线的间距即步深）。"""
            m = c["mid"]
            return m[0] * norm_x + m[1] * norm_y

        def _lateral_proj(c: Dict) -> float:
            """切向投影 = 横向位置（踏步线沿梯段方向的坐标）。"""
            m = c["mid"]
            return m[0] * dir_x + m[1] * dir_y

        # ── Step 1.5: 横向共线带分组 ──────────────────────────────────────
        # 同一楼梯的踏步线必须横向重叠（沿梯段方向占据相近区间）。按切向
        # 投影排序后贪心合并重叠区间（容差 _LATERAL_OVERLAP_TOL），避免把
        # 横向相距数万毫米的平行线归为同一楼梯。
        group_sorted = sorted(group, key=_lateral_proj)
        bands: List[List[Dict]] = []
        cur: List[Dict] = []
        cur_end = None
        for c in group_sorted:
            lat = _lateral_proj(c)
            if cur and lat > (cur_end + _LATERAL_OVERLAP_TOL):
                bands.append(cur)
                cur = []
            cur.append(c)
            cur_end = lat if cur_end is None else max(cur_end, lat)
        if cur:
            bands.append(cur)

        for band in bands:
            if len(band) < MIN_LINES:
                continue
            ordered = sorted(band, key=_depth_proj)

            # ── Step 2: 滑动窗口扫描连续子序列 ───────────────────────────
            n = len(ordered)
            i = 0
            while i < n:
                j = i + 1
                prev_proj = _depth_proj(ordered[i])
                while j < n:
                    curr_proj = _depth_proj(ordered[j])
                    gap = curr_proj - prev_proj
                    # 允许小范围负值（浮点噪声），但不应为显著反向
                    if -1.0 <= gap <= STEP_DEPTH_MAX_GAP:
                        prev_proj = curr_proj
                        j += 1
                    else:
                        break
                span_len = j - i
                if span_len >= MIN_LINES:
                    # 验证均匀性：相邻步深均应落在步深范围内
                    depths = [_depth_proj(ordered[i + k]) - _depth_proj(ordered[i])
                              for k in range(span_len)]
                    uniform = True
                    for k in range(1, span_len):
                        step = depths[k] - depths[k - 1]
                        if step < STEP_DEPTH_RANGE[0] or step > STEP_DEPTH_RANGE[1]:
                            uniform = False
                            break
                    if uniform:
                        # 长度一致性守卫：踏步线长度应相近（同一梯段），
                        # 避免把长短不一的装饰线/散线误并进楼梯。
                        lens = [ordered[i + k]["length"] for k in range(span_len)]
                        if min(lens) < _LENGTH_CONSISTENCY_RATIO * max(lens):
                            i += 1
                            continue
                        # 踏步线长度下限守卫：踏步线长即梯段净宽，真实楼梯
                        # ≥600mm；细长装饰线群（窗框百叶/格栅）不是楼梯。
                        if min(lens) < _MIN_TREAD_LINE_LENGTH_MM:
                            i += 1
                            continue
                        # 用相邻投影间距的平均值作为步深估计
                        step_depths = [_depth_proj(ordered[i + k]) - _depth_proj(ordered[i + k - 1])
                                       for k in range(1, span_len)]
                        avg_depth = sum(step_depths) / len(step_depths) if step_depths else 0.0
                        # 梯段净宽 = 踏步线长度（中位数）。踏步线垂直于梯段方向，
                        # 其长度即梯段净宽（真实楼梯 800~3000mm），而非步深。
                        # 此前误把 avg_depth（步深 260mm）当 width，导致 DIM-001
                        # 把 P5 楼梯判为 0.22~0.45m 净宽违规（实际 0.26m 是步深）。
                        tread_lens = sorted(lens)
                        tread_width = tread_lens[len(tread_lens) // 2]
                        handles = [ordered[i + k]["handle"] for k in range(span_len)]
                        raw_list = [ordered[i + k]["_raw"] for k in range(span_len)]
                        xs = [ordered[i + k]["mid"][0] for k in range(span_len)]
                        ys = [ordered[i + k]["mid"][1] for k in range(span_len)]
                        bbox_width = max(xs) - min(xs)
                        bbox_height = max(ys) - min(ys)
                        # 梯段紧凑性守卫（2026-11-29）：单跑梯段是紧凑区域，
                        # 12 条踏步线中点横跨 22m（A23 P5_STAIR_007348）必为
                        # 同角度桶/横向带内混入的多处远端平行线，非单跑楼梯。
                        # bbox 最大边 > MAX_FLIGHT_BBOX_MM 即拒绝（真实单跑 ≤ ~5m，
                        # 东莞通最大合法簇 4545mm 不受影响）。
                        if max(bbox_width, bbox_height) > MAX_FLIGHT_BBOX_MM:
                            i += 1
                            continue
                        # 坐标合理性守卫（2026-11-29）：簇 bbox 中心落在图纸有效
                        # 范围外（A23 P5_STAIR_007349 x=37, y=-2595 靠图框）属
                        # 坐标异常而非真实楼梯，拒绝。
                        _cx = (min(xs) + max(xs)) / 2.0
                        _cy = (min(ys) + max(ys)) / 2.0
                        if _outside_drawing(_cx, _cy):
                            i += 1
                            continue
                        clusters.append({
                            "type": "stair",
                            "properties": {
                                "width": round(tread_width, 2),
                                "_tread_depth": round(avg_depth, 2),
                                "_width_source": "stair_tread_length",
                                "_cluster_lines": span_len,
                                "_source_handles": handles,
                            },
                            "bbox": {
                                "x": min(xs),
                                "y": min(ys),
                                "width": bbox_width,
                                "height": bbox_height,
                            },
                            "_raw_prims": raw_list,
                        })
                        i = j
                        continue
                i += 1

    return clusters


# ── P2'：楼层图名检测与 P5 楼梯关联（多视图叠加图纸）──────────────────────
# 背景：A23云计算中心（DWG，188k 图元）单张图面叠加 10 个楼层视图
# （A2首层/地下一层/首层夹层/二~六层/天面层），另有 30 个「楼梯X层平面图」
# 详图图名。P5 聚类识别出的 8 个 P5_STAIR 无任何 floor 属性（P35 的
# _detect_floor_levels 靠楼层分隔线/标高文字，多视图图纸上失效），
# DIM-001 的 8 条违规判定无法说明所属楼层视图。
# 关联口径：每个 P5 楼梯取 20m 内最近的楼层图名（图名 bbox 中心到
# 楼梯 bbox 中心欧氏距离）作为 _floor_view 提示。纯提示属性，不参与
# 任何规则判定（execute 层不消费 _floor_view）。
_FLOOR_TITLE_MAX_LEN = 16      # 图名上限（「A2云计算中心首层平面图」=11 字）
_P2_FLOOR_VIEW_MAX_DIST_MM = 20000.0   # 图名-楼梯 关联距离上限


def _prim_text(p) -> str:
    """取 TEXT/MTEXT 图元文字（兼容 dict mock 与 RawPrimitive）。"""
    if isinstance(p, dict):
        props = p.get("properties") or {}
    else:
        props = getattr(p, "properties", None) or {}
    return str(props.get("text") or "").strip()


def detect_floor_view_titles(primitives) -> List[Dict]:
    """检测楼层视图图名（如「二层平面图」「楼梯负一层平面图」「总平面图」）。

    仅匹配单行、≤16 字、以「平面图」结尾的短文字。多视图图纸（A23）的
    每个视图带这类图名；重复图名（PUB_TITLE 图框 + 0 层 + PUB_TEXT 三层
    各写一遍）按 (文字, x, y) 去重保留全部位置。

    返回 [{"label", "x", "y", "width", "height"}, ...]（bbox 为 dict）。
    """
    import re as _re

    title_re = _re.compile(r"^.{0,12}平面图$")
    out: List[Dict] = []
    seen = set()
    for p in primitives:
        ptype = p.get("dxf_type") if isinstance(p, dict) else getattr(p, "dxf_type", "")
        if ptype not in ("TEXT", "MTEXT"):
            continue
        text = _prim_text(p)
        if not text or "\n" in text or len(text) > _FLOOR_TITLE_MAX_LEN:
            continue
        if not title_re.match(text):
            continue
        bbox = (p.get("bbox") if isinstance(p, dict) else getattr(p, "bbox", None)) or {}
        x = bbox.get("x")
        y = bbox.get("y")
        if x is None or y is None:
            continue
        key = (text, round(x), round(y))
        if key in seen:
            continue
        seen.add(key)
        out.append({
            "label": text,
            "x": float(x),
            "y": float(y),
            "width": float(bbox.get("width") or 0.0),
            "height": float(bbox.get("height") or 0.0),
        })
    return out


def associate_floor_view(
    bbox: Dict,
    titles: List[Dict],
    max_dist_mm: float = _P2_FLOOR_VIEW_MAX_DIST_MM,
):
    """为 P5 楼梯 bbox 关联最近的楼层图名。

    返回 (label, distance_mm)；无 ≤max_dist_mm 的图名时返回 None（宁可
    不提示也不远关联——A23 带 3/4 的楼梯距最近图名 >20m，说明该视图
    无就近图名，乱关联比无关联更误导）。
    """
    cx = bbox.get("x", 0.0) + (bbox.get("width", 0.0) or 0.0) / 2.0
    cy = bbox.get("y", 0.0) + (bbox.get("height", 0.0) or 0.0) / 2.0
    best = None
    for t in titles:
        tx = t["x"] + t["width"] / 2.0
        ty = t["y"] + t["height"] / 2.0
        d = math.hypot(cx - tx, cy - ty)
        if d <= max_dist_mm and (best is None or d < best[1]):
            best = (t["label"], d)
    return best
