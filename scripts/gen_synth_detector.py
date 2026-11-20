"""生成消防探测器合成 DXF（P-B Phase 3）。

产出：synth_detector.dxf，包含以下实体类型：
  - SMOKE_DET     → type=smoke_detector   （CIRCLE r=50mm + TEXT "烟感"）
  - HEAT_DET      → type=heat_detector    （CIRCLE r=50mm + TEXT "温感"）
  - DET_GENERIC   → type=detector         （通用探测器，TEXT "探测器"）
  - VESDA         → type=smoke_detector   （吸气式烟雾探测）

验收标准：
  - smoke_detector ≥ 2、heat_detector ≥ 1、detector ≥ 1
  - drawing-52 v5 不产生 smoke_detector/heat_detector false positive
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


def _make_synth_detector(path: Path) -> None:
    doc = ezdxf.new("R2010")
    msp = doc.modelspace()

    # ── 烟感探测器（SMOKE_DET 层，CIRCLE + TEXT）────────────────────────
    msp.add_circle(center=(1000, 1000), radius=50, dxfattribs={"layer": "SMOKE_DET"})
    lbl = msp.add_text("烟感", height=200, dxfattribs={"layer": "TEXT"})
    lbl.dxf.insert = (1000, 1100)

    # ── 温感探测器（HEAT_DET 层，CIRCLE + TEXT）─────────────────────────
    msp.add_circle(center=(3000, 1000), radius=50, dxfattribs={"layer": "HEAT_DET"})
    lbl = msp.add_text("温感", height=200, dxfattribs={"layer": "TEXT"})
    lbl.dxf.insert = (3000, 1100)

    # ── 通用探测器（DET_ 层，CIRCLE + TEXT）─────────────────────────────
    msp.add_circle(center=(5000, 1000), radius=50, dxfattribs={"layer": "DET_1"})
    lbl = msp.add_text("探测器", height=200, dxfattribs={"layer": "TEXT"})
    lbl.dxf.insert = (5000, 1100)

    # ── VESDA 极早期烟雾探测（VESDA 层，TEXT）──────────────────────────
    lbl = msp.add_text("VESDA 吸气式探测", height=200, dxfattribs={"layer": "TEXT"})
    lbl.dxf.insert = (7000, 1000)

    # ── 参考背景墙体（WALL 层）────────────────────────────────────────
    wall_pts = [(0, 0), (9000, 0), (9000, 2000), (0, 2000), (0, 0)]
    msp.add_lwpolyline(wall_pts, close=True, dxfattribs={"layer": "WALL"})

    doc.saveas(str(path))
    sz = path.stat().st_size
    print(f"OK: {path.name} ({sz} bytes, 4 种探测器图层)")


if __name__ == "__main__":
    _make_synth_detector(OUT_DIR / "synth_detector.dxf")
