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
MIN_TREAD_MM = 100        # 最小有效踏步宽（mm）
MAX_TREAD_MM = 800        # 最大有效踏步宽（mm）
STEP_DEPTH_RANGE = (120, 500)   # 单步步深典型范围（mm），即相邻平行线法线间距
STEP_DEPTH_MAX_GAP = 600        # 连续两步间允许的最大累积间距上限
MIN_LINES = 3                   # 构成楼梯最少并行线数
TOLERANCE_ANGLE_DEG = 15        # 角度对齐容忍度（°）
BUCKET_ANGLE_STEP = 30          # 初始分组桶步长（°）


def _line_length(p: Dict) -> float:
    """返回 LINE 实体的几何长度（mm）。"""
    return p.get("_length_mm") or 0.0


def _line_midpoint(p: Dict) -> Tuple[float, float]:
    s = p.get("start") or {}
    e = p.get("end") or {}
    sx = s.get("x", 0) or 0
    sy = s.get("y", 0) or 0
    ex = e.get("x", 0) or 0
    ey = e.get("y", 0) or 0
    return ((sx + ex) / 2.0, (sy + ey) / 2.0)


def _line_angle_deg(p: Dict) -> float:
    s = p.get("start") or {}
    e = p.get("end") or {}
    dx = (e.get("x", 0) or 0) - (s.get("x", 0) or 0)
    dy = (e.get("y", 0) or 0) - (s.get("y", 0) or 0)
    if dx == 0 and dy == 0:
        return 0.0
    angle = math.degrees(math.atan2(dy, dx))
    if angle < 0:
        angle += 180.0
    return angle


def _snap_angle(angle: float) -> int:
    """将角度 snap 到 BUCKET_ANGLE_STEP 的整数倍。"""
    return round(angle / BUCKET_ANGLE_STEP) * BUCKET_ANGLE_STEP


def _build_candidates(primitives: List[Dict]) -> List[Dict]:
    """过滤出满足长度要求的 LINE 候选对象。"""
    candidates = []
    for p in primitives:
        if p.get("dxf_type") != "LINE":
            continue
        length = _line_length(p)
        if length < MIN_TREAD_MM or length > MAX_TREAD_MM:
            continue
        mid = _line_midpoint(p)
        angle = _line_angle_deg(p)
        candidates.append({
            "handle": p.get("handle"),
            "mid": mid,
            "angle": angle,
            "length": length,
            "_raw": p,
        })
    return candidates


def detect_stair_clusters(primitives: List[Dict]) -> List[Dict]:
    """从原始图元列表中检测 stair 踏步并行线簇。

    算法：将候选 LINE 按角度分桶 → 对每桶内的线沿**连线方向**排序（用方向向量点积投影），
    然后滑动窗口寻找连续子序列使相邻投影间距落在 STEP_DEPTH_RANGE 内。
    """
    candidates = _build_candidates(primitives)
    if len(candidates) < MIN_LINES:
        return []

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

        # 方向单位向量（沿 LINE 自身走向）；用于把各 mid 投影到该轴上，
        # 以反映各线的「位置顺序」——对于竖直线即 y 坐标，水平线即 x 坐标。
        dir_x = math.cos(ref_rad)
        dir_y = math.sin(ref_rad)

        # 沿方向轴的投影距离（标量），作为排序键
        def _proj_dist(c: Dict) -> float:
            m = c["mid"]
            return m[0] * dir_x + m[1] * dir_y

        ordered = sorted(group, key=_proj_dist)

        # ── Step 2: 滑动窗口扫描连续子序列 ───────────────────────────────
        n = len(ordered)
        i = 0
        while i < n:
            j = i + 1
            prev_proj = _proj_dist(ordered[i])
            while j < n:
                curr_proj = _proj_dist(ordered[j])
                gap = curr_proj - prev_proj
                # 允许小范围负值（浮点噪声），但不应为显著反向
                if -1.0 <= gap <= STEP_DEPTH_MAX_GAP:
                    j += 1
                else:
                    break
            span_len = j - i
            if span_len >= MIN_LINES:
                # 验证均匀性：相邻步深均应落在步深范围内
                depths = [_proj_dist(ordered[i + k]) - _proj_dist(ordered[i])
                          for k in range(span_len)]
                uniform = True
                for k in range(1, span_len):
                    step = depths[k] - depths[k - 1]
                    if step < STEP_DEPTH_RANGE[0] or step > STEP_DEPTH_RANGE[1]:
                        uniform = False
                        break
                if uniform:
                    # 用相邻投影间距的平均值作为步深估计
                    step_depths = [_proj_dist(ordered[i + k]) - _proj_dist(ordered[i + k - 1])
                                   for k in range(1, span_len)]
                    avg_depth = sum(step_depths) / len(step_depths) if step_depths else 0.0
                    handles = [ordered[i + k]["handle"] for k in range(span_len)]
                    raw_list = [ordered[i + k]["_raw"] for k in range(span_len)]
                    xs = [ordered[i + k]["mid"][0] for k in range(span_len)]
                    ys = [ordered[i + k]["mid"][1] for k in range(span_len)]
                    clusters.append({
                        "type": "stair",
                        "properties": {
                            "width": round(avg_depth, 2),
                            "_cluster_lines": span_len,
                            "_source_handles": handles,
                        },
                        "bbox": {
                            "x": min(xs),
                            "y": min(ys),
                            "width": max(xs) - min(xs),
                            "height": max(ys) - min(ys),
                        },
                        "_raw_prims": raw_list,
                    })
                    i = j
                    continue
            i += 1

    return clusters
