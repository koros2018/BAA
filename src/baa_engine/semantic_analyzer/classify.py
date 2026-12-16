"""Semantic classifier — layer + geometry + entity-level."""

import math
from typing import Dict, List, Optional
from .layer_rules import LAYER_RULES, SHORT_LAYER_RULES, is_substring_keyword
from .models import SemanticEntity
from .merge import _merge_overlapping
from .meta import _parse_meta_entities
from .room import _is_near_closed
from .block_semantics import BLOCK_FALLBACK_TYPE, attach_block_refs, classify_block_name
from .legend_rules import lookup_legend
from ..drawing_parser import RawPrimitive

# 景观/绿化图层守卫（阶段 B M1 收口 · 分类治理）。
# 真实图纸库 252 张实测：LA-* 景观图层的 INSERT 块（苗木/灯具/铺装小品）
# 块名无模式可穷举（k300/zt1 代号、苗木名、天正库块混杂），未命中规则表
# 即被 wall 兜底污染墙实例——缺失墙 70% 来源。按图层定性归 other。
_LANDSCAPE_LAYER_PREFIXES = ("LA-",)
_LANDSCAPE_LAYER_KEYWORDS = (
    "绿化",
    "园林",
    "景观",
    "种植",
    "苗木",
    "乔木",
    "灌木",
    "铺装",
    # M3 扩面：电气系统图/图框/标注图层的未识别块非建筑构件
    "电气",
    "配电",
    "系统图",
    "图框",
    "标注",
)


def _is_landscape_layer(layer: str) -> bool:
    u = (layer or "").upper()
    return u.startswith(_LANDSCAPE_LAYER_PREFIXES) or any(
        k in (layer or "") for k in _LANDSCAPE_LAYER_KEYWORDS
    )


# ── P6 · villa-door-width：建筑门弧图层白名单 / 反向黑名单 ──────────
# villa-details 复测暴露 62 条 DIM-033/034 FAIL，全来自 Furniture/hatch/v 图层的
# 小型 ARC 几何（铰链、装饰弧）。分类器对 radius ∈ [50, 2000]mm 的 ARC 无条件返回
# "door"，未做任何图层限定；导致非建筑构件被误标为疏散门，再通过
# _mark_evacuation_door_evidence() 扩散标注 is_evacuation_door=True，最终触发
# DIM-033/034 尺寸不足 false positive。
#
# 修复策略：在 ARC 分支内叠加图层守卫——建筑门宽判定只接受以下白名单图层；
# 同时明确拒绝家具/填充/杂项等已知非建筑层（与 _NON_ROOM_LAYER_KEYWORDS 同口径）。
_BUILDING_DOOR_LAYERS = frozenset({
    "", "0",
    "doors", "DOOR", "门", "Door",
    "门禁", "安全出口", "EXIT_DOOR",
    "fire_door", "FireDoor", "防火门",
})
_NON_BUILDING_DOOR_LAYER_KEYWORDS = frozenset({
    # P6·v1: 真实图纸 villa-details 误报来源
    "FURNITURE", "HATCH",
    # P6·v2: 历史 misc/vector 类图层
    "V-", "DETAIL", "MARKER", "SYMBOL", "ANNO", "ANNOTATION", "DIMENSION",
    # PUB_DIM v1（2026-11-27）: 天正/标准 PUB_DIM 尺寸图层。A23 中 377 条
    # PUB_DIM 尺寸线（400-2000mm、短边≈0）被 LINE 几何兜底误标为 door，
    # 其中 DOOR_6175（599.8mm 尺寸线）触发 DIM-033/034 critical/major。
    # "DIM" 子串覆盖 PUB_DIM/PUB_DIMX/DIM/DIMENSION（DIMENSION 已列，保留）。
    "DIM",
    # 候选 7（2026-12-05）: 电气/消防控制/图例说明类图层不是建筑门构件。
    # data/files 新基线归因：E-S-EQPT（电气设备）/E-S-WIRE（布线）层的
    # 890+416 个几何被误标 door（宽度=符号长度 0.5-0.74m）→ EVAC-004 瓶颈
    # 假 FAIL；「防火门监控器」（报警控制器面板）/「设计说明」/「DQBZ」
    # （图例板桩）/TEL_*（电话）层文本符号误标 fire_door → DIM-033/034
    # 尺寸不足假 FAIL（baa-file-288573eb: 86/86 条）。
    "E-S-", "WIRE", "EQPT", "桥架", "TEL_", "监控", "设计说明", "DQBZ",
    # 候选 7b（2026-12-05）: 电气/IT 布线与照明文字层。baa-file-26538347
    # 剩余 30 条 EVAC-004 瓶颈 100% 来自 E-LINE-MODBUS（Modbus 总线）与
    # IBM-SYS 层的 18 个假门（宽 0.59–0.71m=符号长度）；E-LITE-TEXT 照明
    # 文字层同因。词元均为电气/IT 语义，不可能命中真实建筑门图层。
    "E-LINE", "E-LITE", "IBM", "MODBUS",
})


def _is_non_building_door_layer(layer: str) -> bool:
    """判断图层是否属于已知非建筑构件类型（用于门弧过滤）。"""
    if not layer:
        return False
    u = layer.upper()
    # 候选 10c：villa-details 的 v 层（矢量/描线层，P6 注释即 62 条误报源层之一）
    # 裸单字符 "V" 不被 "V-" 子串关键词覆盖（"V-" 只命中 V-xxx 前缀式命名），
    # LINE 门兜底分支漏过 → DOOR_1428/5791（760mm 描线）触发 DIM-033/034。
    # 精确匹配单字符（不做子串，避免误伤 VIEW/EVAL 等合法层名）。
    if u == "V":
        return True
    return any(kw in u for kw in _NON_BUILDING_DOOR_LAYER_KEYWORDS)


def _is_building_door_layer(layer: str) -> bool:
    """判断图层是否命中建筑门专用白名单（含空层兜底保持历史兼容）。"""
    l = (layer or "").strip().lower()
    for kw in _BUILDING_DOOR_LAYERS:
        if kw.strip().lower() == l:
            return True
    # 前缀匹配：如 "DOOR-A" / "DOOR-B" / "门-A"
    return any(l.startswith(kw.lower()) for kw in _BUILDING_DOOR_LAYERS if kw)


# ── 墙方向标注（斜墙/弧形墙识别） ─────────────────────────
# T3 金标准墙段 seg 已有 orientation（h/v）概念；DXF 原生路径补上
# 同口径标注：wall/window 实体在 properties 上写 orientation（h/v/diag），
# 大半径弧墙（radius>=2000）额外写 wall_arc=True。纯属性扩展，
# 不改实体 type/confidence，规则匹配（按 type/subtype）与金标准
# 验收（中心线采样/点匹配）不受影响。
_WALL_DIAGONAL_TOL_DEG = 10.0


def _line_orientation_angle_deg(prim: RawPrimitive) -> Optional[float]:
    """取图元的直线方向角（LINE 直读 angle，LWPOLYLINE 取最长线段）。"""
    if prim.dxf_type == "LINE":
        ang = prim.properties.get("angle")
        if ang is not None:
            return float(ang) % 180.0
    if prim.dxf_type in ("LWPOLYLINE", "POLYLINE"):
        pts = prim.properties.get("points") or []
        if len(pts) >= 2:
            best_a = 0.0
            best_l = -1.0
            for a, b in zip(pts, pts[1:]):
                dx = float(b[0]) - float(a[0])
                dy = float(b[1]) - float(a[1])
                l = abs(dx) + abs(dy)
                if l > best_l:
                    best_l = l
                    best_a = (math.degrees(math.atan2(dy, dx))) % 180.0
            if best_l > 0:
                return best_a
    return None


def _wall_orientation_label(angle_deg: float) -> str:
    """角度 → h / v / diag（10° 容差内视为正交轴）。"""
    a = angle_deg % 180.0
    if a <= _WALL_DIAGONAL_TOL_DEG or a >= 180.0 - _WALL_DIAGONAL_TOL_DEG:
        return "h"
    if abs(a - 90.0) <= _WALL_DIAGONAL_TOL_DEG:
        return "v"
    return "diag"


def _is_wall_arc_radius(radius) -> bool:
    """大半径弧线视为弧形墙（与 ARC 分支 50<=r<2000→door 的边界衔接）。"""
    try:
        return float(radius) >= 2000.0
    except (TypeError, ValueError):
        return False


# 防火分区/防火单元实体最小 bbox 面积（25m²）:
# 真实分区多为数百~数千 m²（底图实测 219~5483m²），25m² 下限仅过滤
# 分隔线/文字/图例块等退化几何，不误杀真实小分区。
_COMPARTMENT_MIN_AREA_MM2 = 25e6

# 闭合多边形不可能是房间的图层关键词（原为 _classify_by_geometry 内每次
# 调用都重建的 36 项 list，提为模块常量避免重复构造）。
_NON_ROOM_LAYER_KEYWORDS = (
    "COLU",
    "视口",
    "洞口",
    "板边",
    "梁边",
    "轴",
    "BASE",
    "梁",
    "吊筋",
    "板层",
    "文字",
    "钢筋",
    "标注",
    "DIM",
    "立面看线",
    "立面",
    "看线",
    "园林",
    "井",
    "电-",
    "电气",
    "照明",
    "插座",
    "弱电",
    "消防",
    "火灾",
    "报警",
    "系统",
    "设备",
    "电缆",
    "WIRE",
    "线槽",
    "DOTLN",
    "DOT",
    "Defpoints",
    # P132-B1：家具 / 填充 / 虚线 / 檐口类图层上的闭合面是构件轮廓，
    # 不是平面房间。villa-details 用这 5 类图层造出 8 个假房间中的 7 个。
    # 注：MERDVDEN（土耳其语楼梯）已迁入 _layer_rules_core.py 作为有效 stair 识别关键词。
    "FURNITURE",
    "HATCH",
    "HIDDEN",
    "FRIZ",
    "CORNICE",
    "檐口",
    "檐",
    "线脚",
)


def _is_compartment_region(prim: RawPrimitive) -> bool:
    """分区实体须为真实区域几何：闭合多边形/HATCH 且 bbox 面积达标。

    防火分区图层（A-FIRE/防火分区）上同时存在边界 LINE、标注 TEXT、
    图例 INSERT 等退化几何，其 bbox 不构成有效作用域，必须滤除，
    否则 scope_aggregator 的分区作用域被污染。
    """
    if prim.dxf_type not in ("LWPOLYLINE", "POLYLINE", "HATCH"):
        return False
    bb = prim.bbox or {}
    try:
        barea = float(bb.get("width", 0) or 0) * float(bb.get("height", 0) or 0)
    except (TypeError, ValueError):
        return False
    return barea >= _COMPARTMENT_MIN_AREA_MM2


# ── P2-3：未识别图元原因标签 ────────────────────────────
# 只做标注：不进入 entities、不参与规则匹配、不改变未识别占比。
# 五项枚举（顺序即 UI 展示优先级）：
#   furniture_fixture  家具/洁具/固定设备
#   pattern_fill       填充图案/渐变/结构填充
#   axis_or_annotation 轴线/网格/标注/详图文字
#   stroke_fragment    碎线/装饰线/微小线元
#   unknown_layer      无足够证据，保持未知
UNCLASSIFIED_REASONS = (
    "furniture_fixture",
    "pattern_fill",
    "axis_or_annotation",
    "stroke_fragment",
    "unknown_layer",
)

# 图层词元 → 原因。ASCII 短词元（≤3 字符）走边界匹配，避免 ax 命中 taxi、
# fur 命中 furniture 之外的无词元层名；长词元与中文词元用子串匹配。
_UNCLASSIFIED_REASON_TOKENS = (
    (
        "furniture_fixture",
        (
            "furniture",
            "furn",
            "fur",
            "friz",
            "sanit",
            "mueble",
            "fixture",
            "equip",
            "appliance",
            "bath",
            "wc",
            "toilet",
            "cornice",
            "gypsum",
            "家具",
            "洁具",
            "卫浴",
            "装饰",
            "窗帘",
            "curtain",
        ),
    ),
    (
        "pattern_fill",
        (
            "hatch",
            "fill",
            "pattern",
            "achurado",
            "arado",
            "bearing",
            "gradient",
            "填充",
            "花色",
            "渐变",
        ),
    ),
    (
        "axis_or_annotation",
        (
            "axis",
            "ax",
            "grid",
            "dim",
            "text",
            "anno",
            "kod",
            "casco",
            "section",
            "标注",
            "轴",
            "网格",
            "详图",
        ),
    ),
)

_UNCLASSIFIED_ANNOTATION_TYPES = frozenset(
    {"TEXT", "MTEXT", "DIMENSION", "LEADER", "MLEADER", "ATTRIB", "ATTDEF"}
)
_UNCLASSIFIED_LINE_TYPES = frozenset(
    {"LINE", "ARC", "LWPOLYLINE", "POLYLINE", "CIRCLE", "ELLIPSE"}
)
# 碎线判据：线状图元占比过半且图层图元中位尺寸 ≤100mm（栏杆/装饰线/短筋）。
_UNCLASSIFIED_STROKE_MEDIAN_MM = 100.0


def _reason_word_char(ch: str) -> bool:
    """短 ASCII 词元边界字符判定（ASCII 字母数字与下划线视为词内）。"""
    return bool(ch) and ch.isascii() and (ch.isalnum() or ch == "_")


def _reason_token_hit(token: str, text_lower: str) -> bool:
    if not token or not text_lower:
        return False
    if not token.isascii() or len(token) > 3:
        return token in text_lower
    idx = text_lower.find(token)
    while idx >= 0:
        before = text_lower[idx - 1] if idx > 0 else ""
        after = (
            text_lower[idx + len(token)]
            if idx + len(token) < len(text_lower)
            else ""
        )
        if not _reason_word_char(before) and not _reason_word_char(after):
            return True
        idx = text_lower.find(token, idx + 1)
    return False


def _layer_unclassified_reason(layer: str, profile: dict) -> str:
    """整层一个原因：先词元，再类型占比，最后线状几何，兜底 unknown_layer。"""
    text_lower = (layer or "").lower()
    for reason, tokens in _UNCLASSIFIED_REASON_TOKENS:
        for token in tokens:
            if _reason_token_hit(token, text_lower):
                return reason
    total = profile.get("total") or 0
    if not total:
        return "unknown_layer"
    if profile.get("annot", 0) / total >= 0.5:
        return "axis_or_annotation"
    if profile.get("hatch", 0) / total >= 0.5:
        return "pattern_fill"
    if (
        profile.get("line", 0) / total >= 0.5
        and profile.get("median", 0.0) <= _UNCLASSIFIED_STROKE_MEDIAN_MM
    ):
        return "stroke_fragment"
    return "unknown_layer"


def _annotate_unclassified_reasons(entities: List[dict]) -> None:
    """原地为未识别图元追加 unclassified_reason；同层同标签以保证一致性。"""
    if not entities:
        return
    profiles: Dict[str, dict] = {}
    for ent in entities:
        layer = ent.get("layer") or ""
        profile = profiles.get(layer)
        if profile is None:
            profile = {"total": 0, "annot": 0, "hatch": 0, "line": 0, "sizes": []}
            profiles[layer] = profile
        profile["total"] += 1
        dxf_type = str((ent.get("properties") or {}).get("dxf_type") or "").upper()
        if dxf_type in _UNCLASSIFIED_ANNOTATION_TYPES:
            profile["annot"] += 1
        elif dxf_type == "HATCH":
            profile["hatch"] += 1
        elif dxf_type in _UNCLASSIFIED_LINE_TYPES:
            profile["line"] += 1
        bbox = ent.get("bbox") or {}
        try:
            width = float(bbox.get("width", 0) or 0)
            height = float(bbox.get("height", 0) or 0)
        except (TypeError, ValueError):
            width = height = 0.0
        profile["sizes"].append(max(width, height))

    layer_reason: Dict[str, str] = {}
    for layer, profile in profiles.items():
        sizes = sorted(profile.pop("sizes"))
        mid = len(sizes) // 2
        if not sizes:
            median = 0.0
        elif len(sizes) % 2:
            median = sizes[mid]
        else:
            median = (sizes[mid - 1] + sizes[mid]) / 2.0
        profile["median"] = median
        layer_reason[layer] = _layer_unclassified_reason(layer, profile)

    for ent in entities:
        ent["unclassified_reason"] = layer_reason.get(
            ent.get("layer") or "", "unknown_layer"
        )


def summarize_unclassified_reasons(entities: List[dict]) -> Dict[str, int]:
    """按原因汇总未识别图元数（只统计已标注的 unclassified 集合）。"""
    counts: Dict[str, int] = {}
    for ent in entities or []:
        reason = (ent or {}).get("unclassified_reason") or "unknown_layer"
        counts[reason] = counts.get(reason, 0) + 1
    return {reason: counts[reason] for reason in sorted(counts, key=lambda r: (-counts[r], r))}


def _classify_entities(
    self,
    primitives: List[RawPrimitive],
    block_refs: Optional[List[Dict]] = None,
    frame_primitives: Optional[List[RawPrimitive]] = None,
) -> List[SemanticEntity]:
    """图元分类归并"""
    # 优先解析 META 图层（合成图纸结构化数据）
    meta_entities = _parse_meta_entities(self, primitives)
    if meta_entities:
        return meta_entities

    # G7：块引用语义接入。DrawingParser 产出的结构化块引用（块名/ATTRIB/
    # 旋转/缩放）此前被丢弃——attach_block_refs 已实现但从未被调用，块引用
    # 属性（block_attribs/block_rotation/block_x_scale/block_y_scale）不落库，
    # 分类时无法用块属性做图例兜底/语义增强。接入后 INSERT 图元携带块引用
    # 属性，供 classify_block_name 图例兜底与后续属性抽取（G9）消费。
    if block_refs:
        attach_block_refs(primitives, block_refs)

    # ── 窗框双线判据：空间索引（grid）─────────────────────────────
    # 真实窗有平行的窗框双线（窗框内外线，间距 50~150mm、长度相近、
    # 重叠>80%）。判据需扫描所有 LINE 找候选平行线，O(n²) 不可行，
    # 用 grid 索引（cell 200mm）加速邻域查询。索引用 frame_primitives
    # （全量）而非采样后的 primitives——随机采样会破坏窗框双线
    # （东莞通 34748 图元采样到 10000 后双线被截断，判据几乎不触发）。
    # 索引用全量，分类仍用采样后的 primitives。
    _frame_src = frame_primitives if frame_primitives is not None else primitives
    self._window_frame_grid = _build_window_frame_grid(_frame_src)
    # 密度守卫需计数所有 LINE（含墙线/短线），grid 只索引 400~2000mm
    # 会低估密度（WINDOW_3743 实际 334 vs grid 44）。单独建全量密度 grid。
    self._window_frame_density_grid = _build_density_grid(_frame_src)

    entities = []

    # 未分类率统计：total 为进入循环的图元数。
    # unclassified = 被丢弃的 unknown；block_default = INSERT 块语义未覆盖回退 wall。
    # other = 几何分类无法归入已知类型的图元（短 LINE、微小多边形等）。
    if not hasattr(self, "_classify_total"):
        self._classify_total = 0
        self._classify_unclassified = 0
        self._classify_block_default = 0
        self._classify_other = 0
    if not hasattr(self, "_t3_window_seen"):
        self._t3_window_seen = set()
    if not hasattr(self, "_t3_wall_seen"):
        self._t3_wall_seen = set()
    if not hasattr(self, "_t3_wall_segs"):
        self._t3_wall_segs = {}
    # unclassified 实体保留（T5 后续）：unknown 图元不再静默丢弃，
    # 以独立集合留存用于数据质量统计。必须与 entities 隔离——
    # 规则侧（matches/execute/build_scopes/WidthContext）只消费 entities，
    # 因此保留不会改变任何 evaluated/applicable/findings。
    if not hasattr(self, "_unclassified_entities"):
        self._unclassified_entities = []
        self._unclassified_layers = {}
        self._unclassified_counter = 0

    # P0-2 优化（2026-11-04）：layer→type 缓存。同层名只调一次
    # _classify_by_layer（遍历 149+90=239 条规则）。48K primitives 通常
    # 只有数百个 unique layer，避免 48K×239 的重复子串匹配。
    _layer_type_cache: Dict[str, str] = {}

    def _cached_classify_by_layer(layer: str) -> str:
        if layer in _layer_type_cache:
            return _layer_type_cache[layer]
        result = _classify_by_layer(self, layer)
        _layer_type_cache[layer] = result
        return result

    for prim in primitives:
        self._classify_total += 1
        # properties 是本循环最热的取键对象（每图元 5+ 次），先取一次局部变量。
        props = prim.properties
        # P101: PDF 源数据预过滤——来自 pdf_parser 的线条全在 "lines" 层，
        # 大量短装饰线（<300mm）和短斜线（标注线/文字笔画）混入。
        # 这些线段对建筑审查无意义，直接跳过可消除 60% 噪声。
        # 长斜线（>=2000mm）保留——可能是真实斜墙。
        if prim.layer == "lines":
            bbox = prim.bbox
            length = max(bbox.get("width", 0), bbox.get("height", 0))
            if length < 300:
                continue
            if length < 2000:
                angle = abs(props.get("angle", 0) or 0) % 180
                if 5 < angle < 85 or 95 < angle < 175:
                    continue

        # P127-T3: 天正原生识别结果覆盖图层规则。
        # 真实 T3 形态：门 = WINDOW 层上的 $DorLib2D 库块（图层规则会错分为 window）；
        # 柱 = COLUMN 层上的 _FZH 块；窗 = 四线符号或 WINLIB 块，四线需按 gid 合并；
        # 墙 = WALL 层双线，按识别器实例 gid 合并为单墙（中心线+厚度），
        # 否则两个面各产一个墙实体、无厚度/长度实例语义。
        t3_native = props.get("_t3_native")
        t3_gid = props.get("_t3_window_gid")
        t3_wall_gid = props.get("_t3_wall_gid")
        # 全量墙实例 seg（含共享面线的其他共线实例），供循环后回填
        t3_wall_segs = props.get("_t3_wall_segs")
        if t3_wall_segs:
            self._t3_wall_segs.update(t3_wall_segs)
        bbox_override = None
        if t3_wall_gid is not None:
            if t3_wall_gid in self._t3_wall_seen:
                continue
            self._t3_wall_seen.add(t3_wall_gid)
            entity_type = "wall"
            seg = props.get("_t3_wall_seg")
            if seg:
                t = seg.get("thickness") or 0.0
                s = min(seg["start"], seg["end"])
                e = max(seg["start"], seg["end"])
                if seg.get("orientation") == "h":
                    bbox_override = {
                        "x": s,
                        "y": seg["pos"] - t / 2.0,
                        "width": e - s,
                        "height": max(t, 1.0),
                    }
                else:
                    bbox_override = {
                        "x": seg["pos"] - t / 2.0,
                        "y": s,
                        "width": max(t, 1.0),
                        "height": e - s,
                    }
        elif t3_native in ("door", "column", "window"):
            if t3_gid is not None:
                if t3_gid in self._t3_window_seen:
                    continue
                self._t3_window_seen.add(t3_gid)
                bbox_override = props.get("_t3_window_bbox")
            entity_type = t3_native if t3_gid is None else "window"
        else:
            entity_type = None

        if entity_type is None:
            entity_type = _cached_classify_by_layer(prim.layer)
        # P80+P82 修复：图层规则返回"other"时，让几何分类兜底为wall，
        # 否则闭合多边形（如 DOTE 层实线围合区域）被误判为非建筑实体，
        # 导致 _merge_line_chains_to_rooms 无法找到 room，疏散分析返回空。
        # 但仅接受 "wall"：PUB_HATCH 等填充图案层的 LINE（~550mm）会被
        # 几何误判为 door（宽度线），产生大量假门（2210个）导致 EVAC 假阳性。
        if (
            entity_type == "unknown" or entity_type == "other"
        ):  # condition: entity_type == "unknown" or entity_type == "other"
            geo_type = _classify_by_geometry(self, prim)
            if (
                geo_type != "unknown" and geo_type != "other"
            ):  # P80: 几何兜底接受所有有效类型（wall/door/window等），
                # PUB_HATCH 等填充层已由 LAYER_RULES 正确返回 "other" 被过滤，
                # 真实 DOOR_FIRE/SLAB/窗图层返回 "unknown" 走几何兜底保留 door/window
                entity_type = geo_type
                # P7：几何兜底 corridor/room 闭合性回填——几何分类确认
                # 闭合多边形（area>0 或 point_count>=3）时，将 closed=True 写入
                # props，使 DIM-004/DIM-012/ACCESS-004（走廊净宽）可判定。
                # 原几何兜底不设 closed 标志，导致几何兜底 corridor 全部
                # closed=None，被净宽门禁拦截（drawing-52 真实走廊全拦截）。
                if entity_type in ("corridor", "room"):
                    _pc = props.get("point_count", 0)
                    _pa = props.get("area", 0)
                    if _pa > 0 or _pc >= 3:
                        props["closed"] = True

        # 防火分区/防火单元类型守卫（T-B2 遗留治理）：
        # 无论来自图层规则（A-FIRE/防火分区）还是块名命中（防火分区图例块），
        # 仅接受真实区域几何；边界线/文字/图例块等退化几何归 other，
        # 不产生分区实体，避免 scope_aggregator 作用域被退化 bbox 污染。
        if entity_type in ("fire_compartment", "fire_zone") and not _is_compartment_region(prim):
            entity_type = "other"

        if props.get("_block_default"):
            self._classify_block_default += 1

        if entity_type == "unknown":  # condition: entity_type == "unknown":
            # T5 后续：unknown 图元保留为 unclassified 实体（可计数/可统计
            # 图层来源/可提示"该图层未被识别"），但**不进入** entities——
            # 规则侧看不到它，因此不参与匹配/适用面/判定。
            # 用轻量 dict（与 entities 的 to_dict 同构），不复制全部 properties，
            # 避免为未识别图元付出与已分类实体相同的对象/序列化成本。
            self._classify_unclassified += 1
            self._unclassified_counter += 1
            self._unclassified_entities.append(
                {
                    "id": f"UNCLASSIFIED_{self._unclassified_counter:05d}",
                    "type": "unclassified",
                    "subtype": "",
                    "bbox": prim.bbox,
                    "layer": prim.layer,
                    "confidence": 0.5,
                    "properties": {"dxf_type": prim.dxf_type},
                }
            )
            self._unclassified_layers[prim.layer] = (
                self._unclassified_layers.get(prim.layer, 0) + 1
            )
            continue  # 继续循环

        if entity_type == "other":
            self._classify_other += 1

        self._entity_counter += 1
        # 过滤 NaN properties（NaN 是唯一满足 v != v 的 float，等价于
        # 原 isinstance(float) + math.isnan，且免去循环内 import math）
        cleaned_props = {
            pk: pv for pk, pv in props.items() if not (isinstance(pv, float) and pv != pv)
        }
        # 墙方向标注（斜墙/弧形墙识别）：wall 直线/多边形墙写 orientation
        # （h/v/diag）；大半径 ARC 走 window 通道且半径>=2000 时标 wall_arc
        # 弧墙。纯属性扩展，不影响 type/confidence/规则匹配/金标准验收。
        if entity_type == "wall":
            _oang = _line_orientation_angle_deg(prim)
            if _oang is not None:
                cleaned_props.setdefault("orientation", _wall_orientation_label(_oang))
        if entity_type in ("wall", "window") and prim.dxf_type == "ARC":
            if _is_wall_arc_radius(props.get("radius")):
                cleaned_props.setdefault("wall_arc", True)
        entity = SemanticEntity(
            entity_id=f"{entity_type.upper()}_{self._entity_counter:03d}",
            entity_type=entity_type,
            bbox=bbox_override or prim.bbox,  # P127-T3: 窗线合并后用整窗 bbox
            layer=prim.layer,
            confidence=0.9 if entity_type != "unknown" else 0.5,  # compare: inequality
            properties=cleaned_props,
        )  # code
        entities.append(entity)  # append: add to list

    # 未识别图元原因标注（P2-3）：只加标签，不改 entities/规则/占比
    _annotate_unclassified_reasons(self._unclassified_entities)

    # P127-T3 墙实例回填：一根面线被多个共线墙实例复用时（二次配对长面复用），
    # 图元只携带主 gid 走上述循环；其余共享面线的实例 gid 在此补齐为独立墙实体，
    # 否则「面线全部被共享」的墙段（如 d3 x=7031540 中段 5.4m）在输出中整段丢失。
    for wgid, seg in self._t3_wall_segs.items():  # 循环
        if wgid in self._t3_wall_seen:  # condition: membership test
            continue  # 已有实体（主 gid 路径产出）
        self._t3_wall_seen.add(wgid)
        t = seg.get("thickness") or 0.0
        s = min(seg["start"], seg["end"])
        e = max(seg["start"], seg["end"])
        if seg.get("orientation") == "h":  # condition: 水平墙
            bbox = {"x": s, "y": seg["pos"] - t / 2.0, "width": e - s, "height": max(t, 1.0)}
        else:  # 垂直墙
            bbox = {"x": seg["pos"] - t / 2.0, "y": s, "width": max(t, 1.0), "height": e - s}
        self._entity_counter += 1
        entities.append(
            SemanticEntity(
                entity_id=f"WALL_{self._entity_counter:03d}",
                entity_type="wall",
                bbox=bbox,
                layer="WALL",
                confidence=0.9,
                properties={"_t3_wall_gid": wgid, "_t3_wall_seg": seg, "_t3_backfill": True},
            )
        )

    # 归并同类重叠图元
    # 大图纸保护：实体数 > 2000 时使用空间哈希，否则 O(n²)
    # 超过 15000 时发出警告（merge 耗时可能超过 30s）
    if len(entities) > 15000:
        warn_msg = f"实体数 {len(entities):,} 超过 15000，merge 操作可能耗时较长"
        import warnings
        warnings.warn(warn_msg, RuntimeWarning, stacklevel=2)
        # 同时记录到 analyzer 的 warnings 列表（供结果返回）
        if hasattr(self, '_warnings'):
            self._warnings.append({
                "type": "merge_entity_count_warning",
                "count": len(entities),
                "limit": 15000,
                "message": warn_msg,
            })
    entities = _merge_overlapping(self, entities)

    # 过滤过小的走廊实体（LINE 类型容易被误识别为走廊）
    # 走廊宽度 < 500mm 且 bbox 短边 < 500mm 的实体可能是微小图元误标
    filtered = []
    for e in entities:  # 循环
        if e.type == "corridor":  # check: OR condition
            bb = e.bbox
            bw = bb.get("width", 0)
            bh = bb.get("height", 0)
            short_edge = min(bw, bh) if bw > 0 and bh > 0 else max(bw, bh)
            if short_edge < 500:  # 短边 < 500mm 不可能是走廊
                continue  # 继续循环
        filtered.append(e)  # append: add to list
    entities = filtered

    return entities


def _classify_by_layer(self, layer: str) -> str:
    """图层规则归类

    长关键字（≥3字符）：子串匹配
    短关键字（1-2字符）：全词匹配（前后是_或边界），防止误匹配
    """
    if not layer:  # check: negated condition
        return "unknown"
    layer_upper = layer.upper()

    # P0-1 特化优先：楼梯间/前室等特化图层必须先于泛化 "STAIR"/"FLOOR" 匹配，
    # 否则 STAIRCASE 图层命中 "STAIR"（子串）→ stair 而非 staircase。
    # 子串匹配按 dict 插入顺序，STAIR 先于 STAIRCASE 插入，导致误标。
    _SPECIALIZED_FIRST = (
        ("STAIRCASE_LOBBY", "staircase_lobby"),
        ("STAIRCASE", "staircase"),
        ("SCISSOR_STAIR_LOBBY", "scissor_stair_lobby"),
        ("SCISSOR_STAIRCASE", "scissor_staircase"),
        ("SCISSOR_STAIR", "scissor_stair"),
        ("SMOKE_PROOF_STAIR", "smoke_proof_stair"),
        ("SMOKE_PROOF_LOBBY", "smoke_proof_lobby"),
        ("EXTERNAL_STAIR", "external_stair"),
        ("OUTDOOR_STAIR", "outdoor_stair"),
        ("ESCAPE_STAIR", "escape_stair"),
        ("FIRE_ELEV_LOBBY", "fire_elevator_lobby"),
        ("EXIT_PASSAGEWAY", "exit_passageway"),
        ("REFUGE_PASSAGE", "refuge_passage"),
        ("REFUGE_FLOOR", "refuge_floor"),
        ("REFUGE_ROOM", "refuge_room"),
        ("REFUGE_AREA", "refuge_area"),
    )
    for kw, etype in _SPECIALIZED_FIRST:
        if kw in layer_upper:
            return etype

    # 长关键字：子串匹配，按长度降序排列（最长优先），避免短词先命中长层名。
    # 例：若 "DOOR" 排在 "ACCESSIBLE_DOOR" 之前，则 "ACCESSIBLE_DOOR" 层会被误判为 door。
    # ASCII 关键字须 ≥3 字符（1–2 字符短词一律走短表全词匹配）；中文关键字不受长度限制。
    _sorted_long_rules = sorted(
        ((k, v) for k, v in LAYER_RULES.items() if is_substring_keyword(k)),
        key=lambda kv: len(kv[0]),
        reverse=True,
    )
    for keyword, entity_type in _sorted_long_rules:
        if keyword in layer_upper:
            return entity_type

    # 短关键字：全词匹配（含 1–2 字符 ASCII 代码与中文短词）
    for keyword, entity_type in SHORT_LAYER_RULES.items():  # 循环
        if keyword in layer_upper:  # check: membership test
            # 检查全词边界
            idx = layer_upper.find(keyword)
            while idx >= 0:  # 循环
                pre_ok = idx == 0 or layer_upper[idx - 1] == "_"  # compare: equality
                post_ok = (
                    idx + len(keyword) >= len(layer_upper) or layer_upper[idx + len(keyword)] == "_"
                )  # compare: equality
                if pre_ok and post_ok:  # check: AND condition
                    return entity_type
                idx = layer_upper.find(keyword, idx + 1)

    return "unknown"


# ── 窗框双线判据（2026-11-28 · §21.27 落地）────────────────────────
# 真实窗有平行的窗框双线（窗框内外线），门无此特征。判据：目标 LINE
# （400~2000mm、近水平/垂直）两侧对称存在平行 LINE（间距 50~150mm、
# 长度差<20%、重叠>80%）。实测东莞通 120 条窗候选，96.7% 无真实门弧，
# 视觉核对全部显示窗框双线（§21.27）。
_WINDOW_FRAME_GAP_MM = (50.0, 150.0)   # 窗框双线间距（窗框厚度）
_WINDOW_FRAME_LEN_RATIO = 0.2          # 长度差上限（±20%）
_WINDOW_FRAME_OVERLAP_MIN = 0.8        # 投影重叠下限
_WINDOW_FRAME_GRID_CELL_MM = 200.0     # grid cell 尺寸
_WINDOW_FRAME_ANGLE_TOL_DEG = 10.0     # 平行角度容差
# 密度守卫：周围 500mm 内 LINE 数上限。实测东莞通 40 个 window 中 5 个
# 高密度（94~353）为密集装饰区误判，35 个低密度（4~15）为真窗候选，
# 阈值 50 清晰分离（15 vs 94）。
_WINDOW_FRAME_DENSITY_MAX = 50
_WINDOW_FRAME_DENSITY_RADIUS_CELLS = 3  # 500mm ≈ 3 cell（200mm）


def _window_frame_density(grid: Dict, cell: tuple) -> int:
    """目标 LINE 周围 500mm 内 LINE 数量（grid 邻域计数，常数时间）。

    grid 为密度 grid（cell→count，所有 LINE），累加邻域 cell 计数。
    """
    total = 0
    for dx in range(-_WINDOW_FRAME_DENSITY_RADIUS_CELLS,
                    _WINDOW_FRAME_DENSITY_RADIUS_CELLS + 1):
        for dy in range(-_WINDOW_FRAME_DENSITY_RADIUS_CELLS,
                        _WINDOW_FRAME_DENSITY_RADIUS_CELLS + 1):
            total += grid.get((cell[0] + dx, cell[1] + dy), 0)
    return total


def _build_window_frame_grid(primitives: List[RawPrimitive]) -> Dict:
    """构建 LINE 空间索引（grid），供窗框双线判据邻域查询。

    只索引近水平/垂直的 LINE（窗/门/墙线均为 hv 线），cell 200mm。
    返回 {cell_key: [line_rec]}，line_rec = (sp, ep, length, handle)。
    """
    grid: Dict = {}
    for prim in primitives:
        if prim.dxf_type != "LINE":
            continue
        props = prim.properties
        length = props.get("length", 0)
        try:
            length = float(length)
        except (TypeError, ValueError):
            continue
        if length < 400 or length >= 2000:
            continue
        sp = props.get("start_point") or {}
        ep = props.get("end_point") or {}
        sx, sy = float(sp.get("x", 0)), float(sp.get("y", 0))
        ex, ey = float(ep.get("x", 0)), float(ep.get("y", 0))
        # 近水平/垂直（短边 <50mm）
        if min(abs(ex - sx), abs(ey - sy)) >= 50:
            continue
        rec = ((sx, sy), (ex, ey), length, getattr(prim, "handle", ""))
        # 索引中点所在 cell（窗框双线间距 ≤150mm，中点必在相邻 cell）
        mx, my = (sx + ex) / 2, (sy + ey) / 2
        key = (int(mx // _WINDOW_FRAME_GRID_CELL_MM), int(my // _WINDOW_FRAME_GRID_CELL_MM))
        grid.setdefault(key, []).append(rec)
    return grid


def _build_density_grid(primitives: List[RawPrimitive]) -> Dict:
    """构建所有 LINE 的空间索引（grid），供密度守卫计数。

    密度守卫需计数目标 LINE 周围 500mm 内**所有** LINE（含墙线/短线），
    窗框双线 grid 只索引 400~2000mm 会低估密度（WINDOW_3743 实际 334 vs
    grid 44）。此 grid 索引全部 LINE（不限长度），只存计数。
    """
    grid: Dict = {}
    for prim in primitives:
        if prim.dxf_type != "LINE":
            continue
        props = prim.properties
        sp = props.get("start_point") or {}
        ep = props.get("end_point") or {}
        sx, sy = float(sp.get("x", 0)), float(sp.get("y", 0))
        ex, ey = float(ep.get("x", 0)), float(ep.get("y", 0))
        mx, my = (sx + ex) / 2, (sy + ey) / 2
        key = (int(mx // _WINDOW_FRAME_GRID_CELL_MM), int(my // _WINDOW_FRAME_GRID_CELL_MM))
        grid[key] = grid.get(key, 0) + 1
    return grid


def _window_frame_line_angle(sp, ep) -> float:
    """LINE 方向角（0~180°）。"""
    return math.degrees(math.atan2(ep[1] - sp[1], ep[0] - sp[0])) % 180.0


def _window_frame_parallel(ang1: float, ang2: float) -> bool:
    """两方向角是否平行（±10° 容差）。"""
    d = abs(ang1 - ang2) % 180.0
    return min(d, 180.0 - d) <= _WINDOW_FRAME_ANGLE_TOL_DEG


def _window_frame_line_dist(sp, ep, wsp, wep) -> float:
    """目标线中点到候选线的垂直距离（两平行线间距）。"""
    dx = wep[0] - wsp[0]
    dy = wep[1] - wsp[1]
    lw = math.hypot(dx, dy)
    if lw == 0:
        return None
    mx = (sp[0] + ep[0]) / 2
    my = (sp[1] + ep[1]) / 2
    return abs((mx - wsp[0]) * dy - (my - wsp[1]) * dx) / lw


def _window_frame_overlap(sp, ep, wsp, wep) -> float:
    """两平行线沿候选线方向的投影重叠比例（0~1）。"""
    dx = wep[0] - wsp[0]
    dy = wep[1] - wsp[1]
    lw = math.hypot(dx, dy)
    if lw == 0:
        return 0.0
    ux, uy = dx / lw, dy / lw
    d1 = (sp[0] - wsp[0]) * ux + (sp[1] - wsp[1]) * uy
    d2 = (ep[0] - wsp[0]) * ux + (ep[1] - wsp[1]) * uy
    dmin, dmax = min(d1, d2), max(d1, d2)
    ov = min(dmax, lw) - max(dmin, 0.0)
    return max(0.0, ov) / lw


def _has_window_frame_double_line(self, prim: RawPrimitive) -> bool:
    """判断 LINE 是否两侧对称存在窗框双线（→ window）。

    判据：目标 LINE（400~2000mm、近水平/垂直）两侧对称存在平行 LINE
    （间距 50~150mm、长度差<20%、重叠>80%）。无空间索引（测试直接调用
    self=None）时返回 False，不影响函数级单元测试。
    """
    grid = getattr(self, "_window_frame_grid", None)
    if not grid:
        return False
    props = prim.properties
    length = props.get("length", 0)
    try:
        length = float(length)
    except (TypeError, ValueError):
        return False
    if length < 400 or length >= 2000:
        return False
    sp = props.get("start_point") or {}
    ep = props.get("end_point") or {}
    sx, sy = float(sp.get("x", 0)), float(sp.get("y", 0))
    ex, ey = float(ep.get("x", 0)), float(ep.get("y", 0))
    if min(abs(ex - sx), abs(ey - sy)) >= 50:
        return False
    ang = _window_frame_line_angle((sx, sy), (ex, ey))
    mx, my = (sx + ex) / 2, (sy + ey) / 2
    cell = (int(mx // _WINDOW_FRAME_GRID_CELL_MM), int(my // _WINDOW_FRAME_GRID_CELL_MM))

    # ── 密度守卫（§21.29）：排除密集装饰区误判 ──────────────────────
    # 窗框双线判据在密集装饰区（X 符号/填充线/家具线）误判——这些区域
    # 的平行线是装饰线而非窗框。实测东莞通：40 个 window 中 5 个高密度
    # （周围 500mm 内 LINE 数 94~353）全部为密集装饰区误判（WINDOW_3743/
    # 4449 视觉确认），35 个低密度（4~15）全部真窗候选（窗框双线清晰）。
    # 阈值 50 清晰分离（15 vs 94）。用全量密度 grid 计数（含墙线/短线）。
    density_grid = getattr(self, "_window_frame_density_grid", None)
    if density_grid is not None:
        if _window_frame_density(density_grid, cell) > _WINDOW_FRAME_DENSITY_MAX:
            return False

    sides = set()
    # 查询中点所在 cell 及 8 邻域（间距 ≤150mm，候选线中点必在邻域内）
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            for rec in grid.get((cell[0] + dx, cell[1] + dy), ()):
                wsp, wep, wlen, wh = rec
                if wlen < 0.8 * length or wlen > 1.2 * length:
                    continue
                if not _window_frame_parallel(ang, _window_frame_line_angle(wsp, wep)):
                    continue
                d = _window_frame_line_dist((sx, sy), (ex, ey), wsp, wep)
                if d is None or not (_WINDOW_FRAME_GAP_MM[0] <= d <= _WINDOW_FRAME_GAP_MM[1]):
                    continue
                if _window_frame_overlap((sx, sy), (ex, ey), wsp, wep) < _WINDOW_FRAME_OVERLAP_MIN:
                    continue
                # 判断在目标线哪侧（法线方向）
                dxl = ex - sx
                dyl = ey - sy
                ll = math.hypot(dxl, dyl)
                if ll == 0:
                    continue
                nx, ny = -dyl / ll, dxl / ll
                wmx = (wsp[0] + wep[0]) / 2
                wmy = (wsp[1] + wep[1]) / 2
                side = (wmx - mx) * nx + (wmy - my) * ny
                sides.add(1 if side > 0 else -1)
                if len(sides) >= 2:
                    return True
    return False


def _classify_by_geometry(self, prim: RawPrimitive) -> str:
    """几何特征兜底归类（V2深度升级版）

    新增规则：
    - 短 LINE 且靠近 DIMENSION 标注的 defpoint → door
    - 小面积闭合多边形（门打开轨迹）→ door
    - 靠近门的 ARC → door
    - 狭长闭合多边形 → corridor
    - 大尺寸 CIRCLE（>3000mm）→ stair
    """
    dxf_type = prim.dxf_type
    bbox = prim.bbox
    bw = bbox.get("width", 0)
    bh = bbox.get("height", 0)
    area = bw * bh
    props = prim.properties
    length = props.get("length", 0) or max(bw, bh)
    short_edge = min(bw, bh) if bw > 0 and bh > 0 else length

    if dxf_type == "LINE":  # condition: dxf_type == "LINE":
        if length >= 2000:  # P84-E: 东莞通中有 54 条恰好 2000.0mm 的 hv LINE
            # 是墙线，不是门，>= 确保边界情况归为 wall
            return "wall"
        # P84-E fix: LINE 是 1D 对象，hv 线的 bbox short_edge 错误回退到 length
        # 用端点坐标计算真实短边 = min(|dx|, |dy|)
        sp = props.get("start_point", {})
        ep = props.get("end_point", {})
        if sp and ep:
            real_se = min(
                abs(ep.get("x", 0) - sp.get("x", 0)),
                abs(ep.get("y", 0) - sp.get("y", 0)),
            )  # 赋值
        else:
            real_se = short_edge
        # P84-E: 建筑门宽 ≥400mm 是下限（设备间/管井窄门可达 400mm）；
        # 400-500mm 段比原 500mm 阈值多回收约 900 条实体，降低 other 占比。
        # E6-T5-A: 从 500mm 降至 400mm，回收短门宽 LINE/LWPOLYLINE（降低 other 占比）
        # PUB_DIM v1（2026-11-27）: 尺寸/填充/杂项图层的短 LINE（尺寸线、填充轮廓）
        # 不构成门构件，与 ARC 分支（L819）同口径守卫，避免 PUB_DIM 尺寸线被兜底
        # 归为 door 触发 DIM-033/034 误报（A23 DOOR_6175 即 599.8mm 尺寸线）。
        if _is_non_building_door_layer(prim.layer):  # check: non-building layer
            return "other"
        if 400 <= length + 1 < 2000 and real_se < 50:  # check: numeric comparison
            # 窗框双线判据（§21.27）：两侧对称平行双线 → window。
            # 真实窗有窗框内外双线（间距 50~150mm），门无此特征。
            if _has_window_frame_double_line(self, prim):
                return "window"
            return "door"
        # 短 LINE（<400mm）：填充图案/标注线/引线 → other
        return "other"

    if dxf_type in ("LWPOLYLINE", "POLYLINE"):  # check: membership test
        pts_count = props.get("point_count", 0)
        if pts_count == 2:  # condition: pts_count == 2:
            # 2 点 LWPOLYLINE：视为 LINE 等价
            if length > 2000:  # check: numeric comparison
                return "wall"
            # P84-E fix: 同样用端点坐标算真实短边
            pts = props.get("points", [])
            if len(pts) >= 2:
                real_se = min(
                    abs(pts[1][0] - pts[0][0]),
                    abs(pts[1][1] - pts[0][1]),
                )  # 赋值
            else:
                real_se = short_edge
            # P84-E: 建筑门宽 ≥400mm（E6-T5-A 从 500mm 降至 400mm），短 LINE 归为 other
            # P84 fix: 门宽 400mm 是下限边界，同样用 +1mm 浮点容差
            # PUB_DIM v1（2026-11-27）: 2 点 LWPOLYLINE 与 LINE 等价，同口径图层守卫
            if _is_non_building_door_layer(prim.layer):  # check: non-building layer
                return "other"
            if 400 <= length + 1 < 2000 and real_se < 50:  # check: numeric comparison
                return "door"
            return "other"

        # 闭合多边形判断（含缺口补全）
        is_closed = props.get("area", 0) > 0 or (pts_count >= 3)
        if not is_closed and pts_count >= 3:  # check: numeric comparison
            is_closed = _is_near_closed(self, prim, gap_threshold_mm=500.0)
        if is_closed:  # condition: is_closed:
            aspect_ratio = max(bw, bh) / max(short_edge, 1)
            # P77：area=0 的闭合多边形（stair 2 点 LWPOLYLINE 等退化几何）
            # 不是真正的房间，跳过 room 判定
            if area == 0 and pts_count == 2:  # check: numeric comparison
                return "other"
            # 图层排除：非建筑图层上的闭合多边形不可能是房间
            if any(kw in prim.layer.upper() for kw in _NON_ROOM_LAYER_KEYWORDS):  # check: membership test
                if aspect_ratio > 3:  # check: numeric comparison
                    return "other"
                return "wall"
            # 默认图层（0/00）上的闭合多边形：电气图中大量线槽/表格轮廓在此
            # P84-E fix: 原规则面积<10m² OR aspect>3 即拒绝，过于激进——
            # 东莞通中 45.5% 的真实小房间（1~10m²）被误杀。
            # 改为：面积<5m² AND aspect>5 才拒绝（两者必须同时满足）
            if prim.layer.strip() in ("0", "00", ""):  # check: membership test
                if area < 5000000 and aspect_ratio > 5:  # < 5m² 且极狭长
                    return "other"
            # room 最小面积 1m²（1,000,000mm²），过滤小框/文字标注
            # room 最大面积 500m²（500,000,000mm²），过滤图纸边界框/标题栏框
            if area > 500000000:  # > 500m² → 图纸边界/标题栏，不是房间
                return "other"
            # P7 走廊拓扑优化：狭长闭合多边形的短边守卫。
            # 真实走廊净宽 ≥ 800mm（疏散走道最小净宽），而双线墙薄片/墙间隙
            # 的短边是墙厚（≤300mm，剪力墙可达 400mm）。drawing-52 复测：
            # fino/medio 墙线上的 7 条"走廊"全部由短边 46~187mm 的墙薄片
            # 合并而来，bbox 短边 0.63~1.09m 是墙片段空间跨度而非净宽，
            # 导致 DIM-004/DIM-012/ACCESS-004 对墙片段误判 FAIL。
            # 短边 < 400mm 的狭长闭合多边形一律判 wall（墙片段），不判 corridor。
            if aspect_ratio > 4 and short_edge < 400:
                return "wall"
            if area > 1000000:  # > 1m²
                # E6-T5-B: 从 5 降至 4，回收 aspect_ratio∈(4,5] 的狭长多边形为走廊
                # （东莞通中 aspect_ratio∈(3,5] 有 ~72 个候选）
                if aspect_ratio > 4:  # check: numeric comparison
                    # 狭长 → 走廊
                    if length > 3000:  # check: numeric comparison
                        return "wall"
                    return "corridor"
                return "room"
            elif area > 50000:  # 大面积但 < 1m²
                # E6-T5-B: 同上，从 5 降至 4
                if aspect_ratio > 4:  # check: numeric comparison
                    if length > 3000:  # check: numeric comparison
                        return "wall"
                    return "corridor"
                return "wall"
            elif area > 50000:  # 条件分支
                # 中等面积（0.05~1m²）：可能是小房间或设备间
                if aspect_ratio > 4:  # check: numeric comparison
                    return "corridor"
                return "room"
            elif area > 5000:  # 条件分支
                # 小面积（0.005~0.05m²）：通常是文字框/图例框/标注框，不是房间
                return "other"
            else:  # 否则
                # 小面积闭合多边形（500~5000mm²）→ door 或 window
                if aspect_ratio > 3:  # check: numeric comparison
                    # 狭长小面积 → 门的开合轨迹
                    return "door"
                elif aspect_ratio < 1.5:  # 条件分支
                    # 接近正方形的小面积 → column
                    return "column"
                return "door"
        return "corridor"

    # ARC：门弧或弧形窗。单段 ARC 不构成闭合房间——原「大半径 + 跨度>90°
    # 判 room」在真实图上产生假房间（东莞通 ROOM_6412、villa ROOM_3524 等 7 个），
    # 删除该分支；大半径弧线统一按弧形窗处理。
    if dxf_type == "ARC":  # condition: dxf_type == "ARC":
        radius = props.get("radius", 0)
        # E6-T3: 装饰性微小弧线（hatch 填充轮廓等）→ other，避免误标为 window
        if radius < 50:  # check: numeric comparison
            return "other"
        # P6·v1：非建筑构件层上的小型 ARC（家具铰链、填充轮廓、矢量符号）一律归 other。
        # villa-details 复测：Furniture/hatch/v 层 62 条 ARC 半径 60–430mm，全被误判为 door
        # → is_evacuation_door=True → DIM-033/034 FAIL。与直线段门宽守卫保持同口径。
        if _is_non_building_door_layer(prim.layer):
            return "other"
        if 50 <= radius < 2000:  # check: numeric comparison
            return "door"
        # 大半径 ARC（radius>=2000）是弧形墙段/装饰弧，不是窗。实测东莞通
        # 69 个 ARC>=2000（半径 2439~12059mm）中 41 个跨度<30°（几乎直线
        # 墙段），全部被误判为 window（bbox 4877~24118mm，远超真实窗宽
        # ≤2000mm）。归为 wall（弧形墙，wall_arc 标注在 L601 生效），
        # 与 _is_wall_arc_radius 语义一致。
        return "wall"

    if dxf_type == "CIRCLE":  # condition: dxf_type == "CIRCLE":
        radius = props.get("radius", 0)
        # P-A Phase 3: WHEELCHAIR 层无论半径均识别为轮椅回转空间（无障碍设计规范 GB/T 50763）
        if "WHEELCHAIR" in prim.layer.upper() or "无障碍车位" in prim.layer:
            return "wheelchair_space"
        if radius > 3000:  # check: numeric comparison
            return "stair"
        elif radius > 1000:  # 条件分支
            return "stair"
        elif radius > 300:  # 条件分支
            return "column"
        # P34: 小半径 CIRCLE 可能是消防设备
        if 50 <= radius <= 300:  # check: numeric comparison
            # 结合图层判断
            layer = prim.layer.upper()
            if any(
                kw in layer for kw in ["消防", "FIRE", "FAS", "报警", "ALARM", "喷淋", "SPRINKLER"]
            ):  # check: membership test
                return "sprinkler"
            if any(
                kw in layer for kw in ["设备", "EQUIP", "电-", "电气", "ELEC"]
            ):  # check: membership test
                return "equipment"
            if any(
                kw in layer for kw in ["照明", "LIGHT", "应急", "EVAC"]
            ):  # check: membership test
                return "evacuation_lighting"
            return "column"
        # E6-T3: 装饰性微小圆形（<50mm）→ other，避免误标为 column
        return "other"

    # P34: SOLID/HATCH 实体可能是消防设备填充
    if dxf_type == "SOLID":  # condition: dxf_type == "SOLID":
        layer = prim.layer.upper()
        if any(
            kw in layer for kw in ["消防", "FIRE", "喷淋", "SPRINKLER", "消火栓", "HYDRANT"]
        ):  # check: membership test
            return "sprinkler"
        if any(
            kw in layer for kw in ["设备", "EQUIP", "电-", "电气", "ELEC"]
        ):  # check: membership test
            return "equipment"
        return "other"

    if dxf_type == "HATCH":  # condition: dxf_type == "HATCH":
        layer = prim.layer.upper()
        if any(
            kw in layer for kw in ["消防", "FIRE", "喷淋", "SPRINKLER"]
        ):  # check: membership test
            return "sprinkler"
        return "other"

    if dxf_type == "TEXT":  # condition: dxf_type == "TEXT":
        text = props.get("text", "")
        if not text:  # check: negated condition
            return "text"
        text_upper = text.upper()
        # P0-1 避难走道特化关键词须在泛化 "EXIT"（→exit）之前，
        # 否则 EXIT_PASSAGEWAY/REFUGE_PASSAGE 被误标为 exit。
        if "EXIT_PASSAGEWAY" in text_upper or "REFUGE_PASSAGE" in text_upper or "避难走道" in text:
            return "refuge_passage"
        # 说明文字排除（2026-11-17）：TEXT 含「疏散距离」「两个安全出口」
        # 等说明关键词时是图例/说明文字，非门标注。A4 平面图
        # EXIT_6729（"疏散距离：位于两个安全出口之间的≤40米"）被误标为
        # exit（假阳性）。说明文字不识别为 exit。
        if (
            "疏散距离" in text
            or "两个安全出口" in text
            or "安全出口之间" in text
            or "指示灯" in text
            or "做法" in text
            or "试验" in text
            or "水簸箕" in text
            or "安装" in text
            or "参见" in text
        ):
            return "text"
        if "出口" in text or "EXIT" in text_upper:  # check: membership test
            return "exit"
        # 必须在 "楼梯" 之前检查更具体的关键词，否则 "楼梯间" 会被误标为 "stair"
        # 注意："楼梯间前室" 包含 "楼梯间"，需优先检查
        if "楼梯间前室" in text or "STAIRCASE_LOBBY" in text_upper:
            return "staircase_lobby"
        if "楼梯间" in text or "STAIRCASE" in text_upper or "STAIR_CASE" in text_upper:
            return "staircase"
        # P0-1 特化楼梯：剪刀/室外/疏散楼梯须在泛化 "STAIR"（→stair）之前，
        # 否则 SCISSOR_STAIR/EXTERNAL_STAIR/ESCAPE_STAIR 被误标为 stair。
        if "SCISSOR_STAIR" in text_upper or "剪刀楼梯" in text:
            return "scissor_stair"
        if "EXTERNAL_STAIR" in text_upper or "室外楼梯" in text or "OUTDOOR_STAIR" in text_upper:
            return "external_stair"
        if "ESCAPE_STAIR" in text_upper or "疏散楼梯" in text:
            return "escape_stair"
        if "楼梯" in text or "STAIR" in text_upper:  # check: membership test
            return "stair"
        # "防火" 关键词需配合 "门" 或 "窗" 才能归类，避免文本描述被误标
        # 候选 7：非建筑构件层（监控器/设计说明/图例板桩等）上的「防火门」
        # 文本是设备标注/图例说明，不是门构件，保持 TEXT 不触发 fire_door。
        if (
            ("防火门" in text or ("FIRE" in text_upper and "DOOR" in text_upper))
            and not _is_non_building_door_layer(prim.layer)
        ):  # check: membership test
            return "fire_door"
        if "防火窗" in text or (
            "FIRE" in text_upper and "WINDOW" in text_upper
        ):  # check: membership test
            return "fire_window"
        # ── 消防设施/系统关键词（用于真实图纸 TEXT 辅助识别） ──
        if "消火栓" in text or "HYDRANT" in text_upper:  # check: membership test
            return "fire_hydrant"
        if "喷淋" in text or "洒水" in text or "SPRINKLER" in text_upper:  # check: membership test
            return "sprinkler"
        if "灭火器" in text or "灭火" in text:  # check: membership test
            return "fire_extinguisher"
        # P0-1: 防烟楼梯间/防烟前室特化关键词须在泛化 "SMOKE"（→smoke_detector）之前，
        # 否则 SMOKE_PROOF_STAIR / SMOKE_PROOF_LOBBY 被误标为 smoke_detector。
        if "SMOKE_PROOF_STAIR" in text_upper or "防烟楼梯" in text:
            return "smoke_proof_stair"
        if "SMOKE_PROOF_LOBBY" in text_upper or "防烟前室" in text:
            return "smoke_proof_lobby"
        if (
            "烟感" in text or "烟雾探测" in text or "探测器" in text or "SMOKE" in text_upper
        ):  # check: membership test
            return "smoke_detector"
        if "温感" in text or "热探测" in text or "THERMAL" in text_upper:  # P-B: heat detector
            return "heat_detector"
        if "报警" in text or "ALARM" in text_upper:  # check: membership test
            return "fire_alarm"
        # PUB_DIM v1 关联（2026-11-27）: 泛化 "水箱"/"水池" 关键词须排除 HVAC/
        # 生活给排水负语境。1号厂房图纸批注"屋面增设成品不锈钢空调补水箱"
        # （bbox 2.25km、位于 240km 偏移坐标）被误识别为 water_tank，触发
        # DIM-037 major（1.5m<2.0m）。"空调/补水/生活/热水/冷水" 语境下的
        # 水箱/水池属 HVAC 或给排水设备，非消防设施，不得归为水罐判定目标。
        if "水箱" in text or "水池" in text:  # check: membership test
            if any(neg in text for neg in ("空调", "补水", "生活", "热水", "冷水")):
                return "other"
            return "water_tank" if "水箱" in text else "water_reservoir"
        if "广播" in text or "音箱" in text or "SPEAKER" in text_upper:  # check: membership test
            return "emergency_broadcast"
        if "应急照明" in text or "EVAC" in text_upper:  # check: membership test
            return "evacuation_lighting"
        if "卷帘" in text or "CURTAIN" in text_upper:  # check: membership test
            return "fire_curtain"
        # P0-1: 消防电梯前室特化关键词须在泛化 "FIRE_ELEV"（→fire_elevator）之前，
        # 否则 FIRE_ELEV_LOBBY 被误标为 fire_elevator。
        if "FIRE_ELEV_LOBBY" in text_upper or "消防电梯前室" in text:
            return "fire_elevator_lobby"
        if "消防电梯" in text or "FIRE_ELEV" in text_upper:  # check: membership test
            return "fire_elevator"
        if "声光" in text:  # check: membership test
            return "fire_alarm"
        # ── P70 消防泵/水泵接合器/启泵按钮 TEXT 识别 ──
        # P0-1: PUMP_ROOM 须在通用 "PUMP" 之前匹配，否则合成图
        # TEXT=PUMP_ROOM 被误标为 fire_pump（PUMP 子串命中）。
        if "PUMP_ROOM" in text_upper or "泵房" in text:
            return "pump_room"
        if (
            "消防泵" in text
            or "喷淋泵" in text
            or "稳压泵" in text
            or "消火栓泵" in text
            or "PUMP" in text_upper
        ):
            return "fire_pump"
        if "水泵接合器" in text or "接合器" in text or "SIAMESE" in text_upper:
            return "siamese_connection"
        if "启泵按钮" in text or "消火栓按钮" in text or "CALL_POINT" in text_upper:
            return "hydrant_call_button"
        if "泵控制柜" in text or "启泵柜" in text or "PUMP_CTRL" in text_upper:
            return "pump_controller"
        # ── P70 高频缺口 TEXT 识别 ──
        if "探测器" in text or "detector" in text_upper or "DET" in text_upper:
            return "detector"
        # P0-1: 避难间/避难层/避难区特化关键词须在泛化 "FLOOR"/"层"（→floor）之前，
        # 否则 REFUGE_FLOOR 被误标为 floor、REFUGE_ROOM 被误标为 room。
        if "REFUGE_FLOOR" in text_upper or "避难层" in text:
            return "refuge_floor"
        if "REFUGE_ROOM" in text_upper or "避难间" in text:
            return "refuge_room"
        if "REFUGE_AREA" in text_upper or "避难区" in text:
            return "refuge_area"
        if "楼层" in text or "FLOOR" in text_upper or "层" in text:
            return "floor"
        if "泵房" in text or "PUMP_ROOM" in text_upper:
            return "pump_room"
        if "防火墙" in text or "FIRE_WALL" in text_upper:
            return "fire_wall"
        if "防火卷帘" in text or "FIRE_SHUTTER" in text_upper:
            return "fire_shutter"
        if (
            "控制室" in text
            or "FIRE_CONTROL" in text_upper
            or "消防控制" in text
            or "CONTROL_ROOM" in text_upper  # P0-1: 合成图 TEXT=room_type.value.upper()
        ):
            return "control_room"
        if "救援窗" in text or "RESCUE_WIN" in text_upper or "救援口" in text:
            return "rescue_window"
        if "扬声器" in text or "SPEAKER" in text_upper or "喇叭" in text:
            return "speaker"
        if "道路" in text or "ROAD" in text_upper or "消防车道" in text:
            return "road"
        if "车道" in text or "DRIVE" in text_upper:
            return "driveway"
        if "电源" in text or "POWER_SUPPLY" in text_upper:
            return "power_supply"
        # ── P70 高频缺口 TEXT 识别（第2批） ──
        # 候选 13 B3（2026-12-16）: 外门 TEXT 识别——「外门」「直通室外」
        # 「EXTERNAL_DOOR」「疏散外门」→ external_door 类型。须在 exit（L1213）
        # 之前检查，避免「外门」被误标为 exit。external_door 类型供
        # DIM-021/084 外门证据守卫消费。
        if any(kw in text for kw in ("外门", "直通室外", "疏散外门")) or "EXTERNAL_DOOR" in text_upper:
            return "external_door"
        if "出口门" in text or "EXIT_DOOR" in text_upper or "安全出口门" in text:
            return "exit_door"
        if (
            "泵" in text
            and "消防泵" not in text
            and "喷淋泵" not in text
            and "消火栓泵" not in text
            # 候选 8b（2026-12-06）: 监控/控制柜/通讯接口等描述句与设备位号说明
            # 不是泵符号。COUNT-007×68 归因（26538 设计说明句、H-ACPI-CHWR
            # 通讯接口、E-LITE-TEXT 位号控制说明、0877bb TEL_TEXT 变频控制柜）。
            and not any(
                kw in text
                for kw in (
                    "控制",
                    "状态",
                    "故障",
                    "通讯",
                    "手自动",
                    "启停",
                    "启动",
                    "关机",
                    "监测",
                    "包括",
                    "包含",
                )
            )
        ):
            return "pump"
        if "避难层" in text or "REFUGE_FLOOR" in text_upper:
            return "refuge_floor"
        # ── 设备空间识别（专家复核 2026-11-02 根因 2）──
        # 设备空间（机房/配电间/管井/风井等）不是建筑疏散空间，
        # 应优先识别为 equipment_room，避免被误判为 ante chamber。
        if any(
            kw in text
            for kw in [
                "设备间",
                "设备房",
                "机房",
                "配电间",
                "配电房",
                "管井",
                "风井",
                "水泵房",
                "风机房",
                "加压送风机房",
                "电梯机房",
                "弱电机房",
                "强电机房",
            ]
        ) or any(
            kw in text_upper for kw in ["EQ_ROOM", "EQUIPMENT_ROOM", "MACHINE_ROOM", "UTILITY_ROOM"]
        ):
            return "equipment_room"
        if "前室" in text or "ANTEROOM" in text_upper:
            return "antechamber"
        # P0-1: 合成图 TEXT=room_type.value.upper() 的 FIRE_LOBBY → smoke_proof_lobby
        if "FIRE_LOBBY" in text_upper or "SMOKE_PROOF_LOBBY" in text_upper:
            return "smoke_proof_lobby"
        if "消防车道" in text and "road" not in text_lower:
            return "fire_lane"
        # P0-1: 合成图 TEXT=room_type.value.upper() 的英文关键词
        if "FIRE_LANE" in text_upper or "FIRE_ACCESS" in text_upper:
            return "fire_lane"
        if "GENERATOR_ROOM" in text_upper or "发电机房" in text:
            return "generator_room"
        if "FIRE_HYDRANT" in text_upper:
            return "fire_hydrant"
        if "PUMP_ROOM" in text_upper:
            return "pump_room"
        if "消防水箱" in text or "FIRE_WATER_TANK" in text_upper:
            return "fire_water_tank"
        if "室内消火栓" in text or "INDOOR_HYDRANT" in text_upper:
            return "indoor_hydrant"
        if "避难区" in text or "REFUGE_AREA" in text_upper:
            return "refuge_area"
        if "避难间" in text or "REFUGE_ROOM" in text_upper:
            return "refuge_room"
        if "消防广播" in text or "FIRE_BROADCAST" in text_upper:
            return "fire_broadcast"
        # ── P47 无障碍 TEXT 识别 ──
        if "坡道" in text or "RAMP" in text_upper:
            return "ramp"
        if "扶手" in text or "HANDRAIL" in text_upper:
            return "handrail"
        if "盲道" in text or "TACTILE" in text_upper:
            return "tactile_guide"
        if "无障碍卫生间" in text or "无障碍厕所" in text:
            return "accessible_toilet"
        if "无障碍电梯" in text or "ACCESSIBLE_ELEV" in text_upper:
            return "accessible_elevator"
        if (
            "无障碍出入口" in text
            or "ACCESSIBLE_DOOR" in text_upper
            or "残疾人入口" in text
            or "无障碍入口" in text
        ):
            return "accessible_door"
        if "轮椅" in text or "WHEELCHAIR" in text_upper:
            return "wheelchair_space"
        if "无障碍车位" in text or "无障碍停车" in text:
            return "parking_space"
        if "无障碍" in text or "ACCESSIBLE" in text_upper:
            return "accessible_path"
        return "text"

    # INSERT 块：从块名推断实体类型（规则表见 block_semantics）
    if dxf_type == "INSERT":  # condition: dxf_type == "INSERT":
        block_name = props.get("block_name", "")
        hit = classify_block_name(block_name)
        if hit:
            return hit
        # 图例兜底：块属性（ATTRIB）文本命中图例表
        for v in (props.get("block_attribs") or {}).values():
            lg = lookup_legend(str(v))
            if lg:
                return lg
        # 图例学习命中（Step 0.9 预扫描本图图例行学得的映射，优先于守卫/兜底）
        learned = getattr(self, "_legend_learned", None)
        if learned:
            hit_type = learned.get(block_name)
            if hit_type:
                return hit_type
        # 景观/绿化图层的未识别块不是建筑构件（苗木/灯具/铺装小品），
        # 归 other，不走 wall 兜底（防墙实例污染，见文件头守卫说明）。
        if _is_landscape_layer(prim.layer):
            return "other"
        # 块名/图例均未命中 → 语义回退。标记供未分类率统计（T-A2）单独计量：
        # INSERT 兜底为 wall 属于「块语义未覆盖」，不应计入已分类。
        props["_block_default"] = True
        return BLOCK_FALLBACK_TYPE

    return "unknown"
