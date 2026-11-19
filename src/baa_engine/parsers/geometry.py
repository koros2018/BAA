"""
几何计算子模块 — 边界框、属性提取、多边形面积

从 drawing_parser.py 拆分出来，消除 1556 行单文件的技术债。
"""

from pathlib import Path
from typing import Any, Dict, Optional, Tuple


def compute_bbox(entity) -> Optional[Dict[str, float]]:
    """计算图元边界框

    多层兜底策略，支持 ezdwg 手动重建的图元（无标准 bbox 方法）。
    同时处理 ezdxf 原生图元：LWPOLYLINE.vertices() 返回 (x,y) 元组而非
    Vec2 对象；LINE/CIRCLE/ARC 无 bbox() 方法。
    P77 修复：泵房/配电房 stair bbox 全零根因——vertices() 点坐标是
    numpy 标量元组，无 .x/.y 属性，原实现静默吞异常后掉到 {0,0,0,0} 兜底。
    """
    from ezdxf.math import Vec2

    dxf_type = entity.dxftype() if hasattr(entity, "dxftype") else None

    # ── 1. LINE: 用 start/end 直接算包围盒 ──
    if dxf_type == "LINE":
        try:
            s = Vec2(entity.dxf.start)
            en = Vec2(entity.dxf.end)
            x1, x2 = sorted([s.x, en.x])
            y1, y2 = sorted([s.y, en.y])
            return {"x": x1, "y": y1, "width": x2 - x1, "height": y2 - y1}
        except Exception as _e:
            logger.debug("[P120] LINE bbox 失败: %s: %s", type(_e).__name__, _e)

    # ── 2. CIRCLE: 圆心 ± 半径 ──
    if dxf_type == "CIRCLE":
        try:
            c = Vec2(entity.dxf.center)
            r = float(entity.dxf.radius)
            return {"x": c.x - r, "y": c.y - r, "width": 2 * r, "height": 2 * r}
        except Exception as _e:
            logger.debug("[P120] CIRCLE bbox 失败: %s: %s", type(_e).__name__, _e)

    # ── 3. ARC: 圆心 ± 半径（近似包围盒，比实际略大但安全） ──
    if dxf_type == "ARC":
        try:
            c = Vec2(entity.dxf.center)
            r = float(entity.dxf.radius)
            return {"x": c.x - r, "y": c.y - r, "width": 2 * r, "height": 2 * r}
        except Exception as _e:
            logger.debug("[P120] ARC bbox 失败: %s: %s", type(_e).__name__, _e)

    # ── 4. TEXT: 插入点 ± 文字高度 ──
    # ── 4b. MTEXT: 插入点 ± 字高（ezdxf MTEXT 无 bbox() 方法，需估算）
    #      P128: MTEXT 字高属性名为 char_height（无 height）；plain_text() 去格式
    if dxf_type in ("TEXT", "MTEXT"):
        try:
            p = Vec2(entity.dxf.insert)
            h = float(entity.dxf.height if dxf_type == "TEXT" else entity.dxf.char_height)
            # MTEXT 可能多行，宽度按 4 字高估算（TEXT 单行按 1.5 字高）
            width_factor = 4.0 if dxf_type == "MTEXT" else 1.5
            return {"x": p.x, "y": p.y, "width": h * width_factor, "height": h}
        except Exception as _e:
            logger.debug("[P120] %s bbox 失败: %s: %s", dxf_type, type(_e).__name__, _e)

    # ── 5. LWPOLYLINE / POLYLINE / SPLINE: 从 vertices() 聚合 ──
    if dxf_type in ("LWPOLYLINE", "POLYLINE", "SPLINE"):
        try:
            points = list(entity.vertices())
            if points:
                xs = []
                ys = []
                for p in points:
                    try:
                        # Vec2 对象
                        if hasattr(p, "x") and hasattr(p, "y"):
                            xs.append(float(p.x))
                            ys.append(float(p.y))
                        # tuple/ndarray: (x, y) 或 (x, y, z)
                        elif isinstance(p, (tuple, list)) and len(p) >= 2:
                            xs.append(float(p[0]))
                            ys.append(float(p[1]))
                    except Exception as _e:
                        logger.debug("[P120] 顶点坐标转换失败: %s: %s", type(_e).__name__, _e)
                if xs and ys:
                    w = max(xs) - min(xs)
                    h = max(ys) - min(ys)
                    return {"x": min(xs), "y": min(ys), "width": w, "height": h}
        except Exception as _e:
            logger.debug("[P120] LWPOLYLINE bbox 失败: %s: %s", type(_e).__name__, _e)

    # 6. ezdxf 原生 bbox 方法（INSERT / 3DSOLID 等支持 bbox() 的图元）
    try:
        if hasattr(entity, "bbox"):
            bbox = entity.bbox()
            if bbox and bbox.extmin is not None and bbox.extmax is not None:
                w = bbox.extmax[0] - bbox.extmin[0]
                h = bbox.extmax[1] - bbox.extmin[1]
                if w > 0 or h > 0:
                    return {
                        "x": bbox.extmin[0],
                        "y": bbox.extmin[1],
                        "width": w,
                        "height": h,
                    }
    except Exception as _e:
        logger.debug("[P120] bbox() 方法失败: %s: %s", type(_e).__name__, _e)

    # 7. 从 insert 属性计算（INSERT 块引用）
    try:
        if hasattr(entity, "dxf") and hasattr(entity.dxf, "insert"):
            ins = entity.dxf.insert
            if hasattr(ins, "__getitem__"):
                return {
                    "x": float(ins[0]),
                    "y": float(ins[1]),
                    "width": 0,
                    "height": 0,
                }
    except Exception as _e:
        logger.debug("[P120] insert 属性计算失败: %s: %s", type(_e).__name__, _e)

    # 兜底：返回 0 边界框
    return {"x": 0, "y": 0, "width": 0, "height": 0}


def extract_properties(entity) -> Dict[str, Any]:
    """提取几何属性"""
    from ezdxf.math import Vec2

    props = {}

    try:
        if entity.dxftype() == "LINE":
            start = entity.dxf.start
            end = entity.dxf.end
            props["length"] = Vec2(start).distance(Vec2(end))
            props["angle"] = Vec2(end - start).angle_deg
            # P84-E fix: 必须存储端点坐标，否则 LINE 链合并和空间分析全部失效
            props["start_point"] = {"x": float(start.x), "y": float(start.y)}
            props["end_point"] = {"x": float(end.x), "y": float(end.y)}

        elif entity.dxftype() == "CIRCLE":
            props["radius"] = entity.dxf.radius
            props["diameter"] = entity.dxf.radius * 2
            # P3: 补充中心点坐标，下游几何推理（聚类、邻接分析）依赖该字段
            try:
                cx, cy = entity.dxf.center.x, entity.dxf.center.y
                props["center"] = {"x": float(cx), "y": float(cy)}
            except AttributeError:
                pass  # 部分 ezdxf 版本 center 属性不可用，保持向后兼容

        elif entity.dxftype() == "LWPOLYLINE":
            if hasattr(entity, "length"):
                props["length"] = entity.length
            # P84 fix: 不仅依赖 DXF closed flag（真实图纸极少设置），
            # 还要检测几何闭合（首尾点重合）来计算面积
            pts_list = []
            try:
                pts_list = list(entity.vertices())
            except Exception as _e:
                logger.debug("[P120] vertices() 读取失败: %s: %s", type(_e).__name__, _e)
            geo_closed = bool(entity.closed) or (
                len(pts_list) >= 3
                and abs(pts_list[0][0] - pts_list[-1][0]) < 0.01
                and abs(pts_list[0][1] - pts_list[-1][1]) < 0.01
            )
            if geo_closed:
                props["area"] = compute_polygon_area(entity)
            # P84 fix: 对所有有 >=3 顶点的 LWPOLYLINE 计算面积
            # classify 阶段对 >=3 顶点即视为闭合，必须保证 area 可用
            if len(pts_list) >= 3 and not geo_closed:
                try:
                    area = compute_polygon_area(entity)
                    props["area"] = area
                except Exception as _e:
                    logger.debug("[P120] 面积计算失败: %s: %s", type(_e).__name__, _e)
            if pts_list:
                # P84 fix: 同时存储 points，供 room.py 的 LINE 链合并使用
                props["points"] = [(float(p[0]), float(p[1])) for p in pts_list]
                props["point_count"] = len(pts_list)
            # 记录是否几何闭合（classify 阶段可能用到）
            props["closed"] = geo_closed

        elif entity.dxftype() == "ARC":
            props["radius"] = entity.dxf.radius
            props["start_angle"] = entity.dxf.start_angle
            props["end_angle"] = entity.dxf.end_angle

        elif entity.dxftype() in ("TEXT", "MTEXT"):
            # P128: MTEXT 用 plain_text() 去格式符（如 %%P→±），字高属性名为 char_height
            if entity.dxftype() == "MTEXT":
                try:
                    props["text"] = entity.plain_text()
                except Exception:
                    props["text"] = entity.dxf.text
                props["height"] = entity.dxf.char_height
            else:
                props["text"] = entity.dxf.text
                props["height"] = entity.dxf.height

        elif entity.dxftype() == "INSERT":
            try:
                block_name = entity.dxf.name if hasattr(entity.dxf, "name") else ""
                props["block_name"] = block_name or ""
                ins = entity.dxf.insert if hasattr(entity.dxf, "insert") else None
                if ins:
                    props["insert_x"] = ins[0] if hasattr(ins, "__getitem__") else ins.x
                    props["insert_y"] = ins[1] if hasattr(ins, "__getitem__") else ins.y
            except Exception as _e:
                logger.debug("[P120] INSERT 属性提取失败: %s: %s", type(_e).__name__, _e)

        # DIMENSION
        elif entity.dxftype() == "DIMENSION":
            try:
                props["measured_length"] = (
                    float(entity.measure) if hasattr(entity, "measure") else None
                )
            except Exception as _e:
                logger.debug("[P120] ATTRIB 提取失败: %s: %s", type(_e).__name__, _e)

        # DIM 实体
        elif entity.dxftype() == "DIMENSION" or (hasattr(entity, "measure")):
            pass

    except Exception as _e:
        logger.debug("[P120] DIMENSION 提取失败: %s: %s", type(_e).__name__, _e)

    return props


def compute_polygon_area(entity) -> float:
    """计算多边形面积

    使用鞋带公式（shoelace formula），支持 LWPOLYLINE、POLYLINE、CIRCLE 等闭合图形。
    P77 修复：vertices() 返回 tuple 而非 Vec2，必须用索引访问而非 .x/.y。
    """
    from ezdxf.math import Vec2
    import math

    def _extract_points(entity):
        """提取顶点坐标，兼容 Vec2 对象和 tuple"""
        try:
            points = list(entity.vertices())
            if not points:
                return [], []
            xs, ys = [], []
            for p in points:
                try:
                    if hasattr(p, "x") and hasattr(p, "y"):
                        xs.append(float(p.x))
                        ys.append(float(p.y))
                    elif isinstance(p, (tuple, list)) and len(p) >= 2:
                        xs.append(float(p[0]))
                        ys.append(float(p[1]))
                except Exception as _e:
                    logger.debug("[P120] 顶点坐标转换失败: %s: %s", type(_e).__name__, _e)
            return xs, ys
        except Exception:
            return [], []

    try:
        # LWPOLYLINE / POLYLINE
        if entity.dxftype() in ("LWPOLYLINE", "POLYLINE"):
            xs, ys = _extract_points(entity)
            if len(xs) >= 3:
                area = 0.0
                n = len(xs)
                for i in range(n):
                    j = (i + 1) % n
                    area += xs[i] * ys[j] - xs[j] * ys[i]
                return abs(area) / 2.0

        # CIRCLE
        if hasattr(entity, "dxf") and hasattr(entity.dxf, "radius"):
            r = entity.dxf.radius
            return math.pi * r * r

    except Exception as _e:
        logger.debug("[P120] 面积计算失败: %s: %s", type(_e).__name__, _e)

    return 0.0


def transform_point(
    p: Tuple[float, float],
    base_x: float,
    base_y: float,
    scale: float,
    rotation: float,
) -> Tuple[float, float]:
    """旋转+缩放坐标变换

    用于 INSERT 块展开时的坐标转换。
    """
    import math

    cos_r = math.cos(math.radians(rotation))
    sin_r = math.sin(math.radians(rotation))
    dx = (p[0] - base_x) * scale
    dy = (p[1] - base_y) * scale
    rx = dx * cos_r - dy * sin_r + base_x
    ry = dx * sin_r + dy * cos_r + base_y
    return (rx, ry)


__all__ = ["compute_bbox", "extract_properties", "compute_polygon_area", "transform_point"]
