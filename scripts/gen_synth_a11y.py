"""生成无障碍设施合成 DXF（P-A Phase 3）。

产出：synth_a11y_floorplan.dxf，包含以下新增实体类型：
  - RAMP         → type=ramp        （坡道 LWPOLYLINE）
  - ACCESSIBLE_DOOR → type=accessible_door  （无障碍门 ARC）
  - TACTILE_GUIDE → type=tactile_guide  （导盲砖 LINE/LWPOLYLINE 区域）
  - WHEELCHAIR    → type=wheelchair_space  （轮椅回转空间 CIRCLE）

验收标准（Phase 3）：
  解析后 ramp ≥ 1、accessible_door ≥ 1、tactile_guide ≥ 1、wheelchair_space ≥ 1。
  drawing-52 v5 不产生 ramp/tactile_guide false positive。
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "data" / "drawings" / "real" / "synth"
OUT_DIR.mkdir(parents=True, exist_ok=True)

try:
    import ezdxf
except ImportError:
    print("SKIP: ezdxf not available", file=sys.stderr)
    sys.exit(0)


def _make_synth_a11y(path: Path) -> None:
    """无障碍楼层平面合成图纸：含坡道、无障碍门、导盲砖、轮椅回转空间。

    模拟 GB/T 50763-2012《无障碍设计规范》示例节点布局：
      - 入口坡道（RAMP 层，闭合多边形 30m×1.8m，坡度约 5%）
      - 无障碍门（ACCESSIBLE_DOOR 层，半径 900mm 圆弧）
      - 导盲砖区域（TACTILE_GUIDE 层，矩形填充区）
      - 轮椅回转空间（WHEELCHAIR 层，直径 1.5m 圆形）
    """
    doc = ezdxf.new("R2010")
    msp = doc.modelspace()

    # ── 坡道（RAMP 层）──────────────────────────────────────────────
    # 坡道轮廓：30m 长 × 1.8m 宽闭合多边形（毫米单位）
    ramp_pts = [(0, 0), (30000, 0), (30000, 1800), (0, 1800)]
    msp.add_lwpolyline(ramp_pts, close=True, dxfattribs={"layer": "RAMP"})
    # 坡度标注 TEXT
    slope_txt = msp.add_text("坡度1:20", height=400, dxfattribs={"layer": "TEXT"})
    slope_txt.dxf.insert = (15000, 900)

    # ── 无障碍门（ACCESSIBLE_DOOR 层）──────────────────────────
    # 门弧：ARC radius=900mm（符合无障碍门最小宽度要求 900mm）
    arc = msp.add_arc(
        center=(32000, 900),
        radius=900,
        start_angle=0,
        end_angle=90,
        dxfattribs={"layer": "ACCESSIBLE_DOOR"},
    )
    # 门框连线
    msp.add_line((32000, 0), (32000, 900), dxfattribs={"layer": "ACCESSIBLE_DOOR"})
    msp.add_line((32000, 900), (32900, 900), dxfattribs={"layer": "ACCESSIBLE_DOOR"})

    # ── 导盲砖区域（TACTILE_GUIDE 层）───────────────────────────
    # 矩形区域表示导盲砖铺设范围（2m × 3m）
    tactile_rect = [(32000, 1800), (35000, 1800), (35000, 2100), (32000, 2100)]
    msp.add_lwpolyline(tactile_rect, close=True, dxfattribs={"layer": "TACTILE_GUIDE"})
    tactile_lbl = msp.add_text("导盲砖", height=300, dxfattribs={"layer": "TEXT"})
    tactile_lbl.dxf.insert = (33100, 1880)

    # ── 轮椅回转空间（WHEELCHAIR 层）────────────────────────────
    # 圆形代表轮椅回转直径 1.5m（radius=750mm）
    wheel_circ = msp.add_circle(
        center=(33500, 3500),
        radius=750,
        dxfattribs={"layer": "WHEELCHAIR"},
    )
    wc_lbl = msp.add_text("回转径φ1500", height=300, dxfattribs={"layer": "TEXT"})
    wc_lbl.dxf.insert = (33500, 4400)

    # ── 参考背景墙体（WALL 层，模拟真实场景不引入误报）────────────
    wall_pts = [
        (0, 0), (35000, 0), (35000, 5000), (0, 5000), (0, 0),
    ]
    msp.add_lwpolyline(wall_pts, close=True, dxfattribs={"layer": "WALL"})

    doc.saveas(str(path))
    sz = path.stat().st_size
    print(f"OK: {path.name} ({sz} bytes, 4 种新实体图层)")


if __name__ == "__main__":
    _make_synth_a11y(OUT_DIR / "synth_a11y_floorplan.dxf")
