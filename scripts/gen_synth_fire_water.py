"""生成消防水系统合成 DXF（P-A Phase 3 / P-A2）。

产出：synth_fire_water.dxf，包含以下新增实体类型：
  - WATER_TANK           → type=water_tank            （闭合多边形，面积 ≥ 36m²）
  - WATER_RESERVOIR      → type=water_reservoir       （闭合多边形，模拟消防水池）
  - SIAMESE_CONNECTION   → type=siamese_connection    （CIRCLE r=150mm）
  - FIRE_HYDRANT         → type=fire_hydrant          （已有识别通道，用于 no-regression）
  - PUMP_FIRE            → type=fire_pump             （TEXT="消防泵"，COUNT-007 测试用）
  - PUMP_BACKUP          → type=pump                  （TEXT="备用泵"，COUNT-007 测试用）

验收标准（Phase 3 P-A2）：
  - water_tank ≥ 1、siamese_connection ≥ 1、fire_pump ≥ 1、pump ≥ 1
  - DIM-035/036 applicable（effective_volume_m3 属性存在且非零）
  - COUNT-007 applicable（fire_pump/pump 实体存在 count 属性）
  - drawing-52 v5 不产生 water_tank/siamese_connection false positive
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
        effective_volume_m3 = 40.2 × 1.5 = 60.3m³ ≥ 36m³ ✓（DIM-036 PASS）
        < 500m³ ✗（DIM-035 FAIL，真实大型建筑需更大容积）
      - 消防水池：矩形闭合 LWPOLYLINE，8m × 8m = 64m²，effective_volume_m3 = 96m³
      - 水泵接合器：CIRCLE radius=150mm，代表室外结合器符号
      - 消防泵（×2）：CIRCLE r=100mm + TEXT="消防泵"/"备用泵"，满足 COUNT-007 ≥ 2台判定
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

    # ── 消防水泵（FIRE_PUMP 层，×2台）───────────────────────────────
    # GB50974-5.1.6 要求消防水泵不少于2台（主泵+备用泵）
    for cx, cy, label in [(22000, 5000, "消防泵"), (25000, 5000, "备用泵")]:
        msp.add_circle(center=(cx, cy), radius=100, dxfattribs={"layer": "FIRE_PUMP"})
        lbl = msp.add_text(label, height=300, dxfattribs={"layer": "TEXT"})
        lbl.dxf.insert = (cx, cy + 500)

    # ── 参考背景墙体（WALL 层，保证无回归）────────────────────────
    wall_pts = [
        (0, 0), (20000, 0), (20000, 10000), (0, 10000), (0, 0),
    ]
    msp.add_lwpolyline(wall_pts, close=True, dxfattribs={"layer": "WALL"})

    doc.saveas(str(path))
    sz = path.stat().st_size
    print(f"OK: {path.name} ({sz} bytes, 6 种实体图层)")


if __name__ == "__main__":
    _make_synth_fire_water(OUT_DIR / "synth_fire_water.dxf")

