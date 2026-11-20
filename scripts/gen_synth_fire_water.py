"""生成消防水系统合成 DXF（P-A Phase 3 / P-A2）。

产出：synth_fire_water.dxf，包含以下新增实体类型：
  - WATER_TANK        → type=water_tank          （闭合多边形，面积 ≥ 36m²）
  - WATER_RESERVOIR   → type=water_reservoir     （闭合多边形，模拟消防水池）
  - SIAMESE_CONNECTION → type=siamese_connection  （CIRCLE r=150mm）
  - FIRE_HYDRANT      → type=fire_hydrant         （已有识别通道，用于 no-regression）

验收标准（Phase 3 P-A2）：
  解析后 water_tank ≥ 1、siamese_connection ≥ 1；
  drawing-52 v5 不产生 water_tank/siamese_connection false positive。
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


def _make_synth_fire_water(path: Path) -> None:
    """消防水系统合成图纸：模拟 GB50974 示例节点布局。

    布局说明（单位 mm，CAD 图纸默认毫米）：
      - 消防水箱：矩形闭合 LWPOLYLINE，6m × 6.7m ≈ 40.2m²，面积满足 DIM-036≥36m³ 下限
      - 消防水池：矩形闭合 LWPOLYLINE，8m × 8m = 64m²，模拟地下水池
      - 水泵接合器：CIRCLE radius=150mm，代表室外结合器符号
    """
    doc = ezdxf.new("R2010")
    msp = doc.modelspace()

    # ── 消防水箱（WATER_TANK 层）──────────────────────────────────────
    # 高位消防水箱示意轮廓（6.7m×6m，面积≈40.2m²），对应 GB50974-5.2.1 容量要求
    tank_pts = [(0, 0), (6700, 0), (6700, 6000), (0, 6000)]
    msp.add_lwpolyline(tank_pts, close=True, dxfattribs={"layer": "WATER_TANK"})
    tank_lbl = msp.add_text("消防水箱 V=40m³", height=300, dxfattribs={"layer": "TEXT"})
    tank_lbl.dxf.insert = (3350, 6400)

    # ── 消防水池（WATER_RESERVOIR 层）──────────────────────────────
    # 地下消防水池轮廓（8m×8m = 64m² 投影面积）
    pool_pts = [(10000, 0), (18000, 0), (18000, 8000), (10000, 8000)]
    msp.add_lwpolyline(pool_pts, close=True, dxfattribs={"layer": "WATER_RESERVOIR"})
    pool_lbl = msp.add_text("消防水池 V=600m³", height=300, dxfattribs={"layer": "TEXT"})
    pool_lbl.dxf.insert = (14000, 8400)

    # ── 水泵接合器（SIAMESE_CONNECTION 层）───────────────────────
    # 两个接合器 CIRCLE 符号（radius=150mm）
    for cx in (4000, 7000):
        msp.add_circle(center=(cx, 8000), radius=150, dxfattribs={"layer": "SIAMESE_CONNECTION"})
    conn_lbl = msp.add_text("水泵接合器", height=300, dxfattribs={"layer": "TEXT"})
    conn_lbl.dxf.insert = (5500, 8500)

    # ── 参考背景墙体（WALL 层，保证无回归）────────────────────────
    wall_pts = [
        (0, 0), (20000, 0), (20000, 10000), (0, 10000), (0, 0),
    ]
    msp.add_lwpolyline(wall_pts, close=True, dxfattribs={"layer": "WALL"})

    doc.saveas(str(path))
    sz = path.stat().st_size
    print(f"OK: {path.name} ({sz} bytes, 3 种新实体图层)")


if __name__ == "__main__":
    _make_synth_fire_water(OUT_DIR / "synth_fire_water.dxf")
