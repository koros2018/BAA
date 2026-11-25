"""生成 P6 样本集扩充合成图纸（synth_p6_missing_types.dxf）。

激活产品评估报告 §7 P6 提到的 ~20+ 条因 target_entity 缺省而无法命中的规则。
包含以下缺失类型实体（图层规则均已存在，只需合成图纸提供载体）：
  - FIRE_ZONE           → type=fire_zone           （防火分区，8 条规则）
  - ELEVATOR            → type=elevator            （普通电梯，8 条规则）
  - FIRE_WATER_TANK     → type=fire_water_tank     （消防水箱，8 条规则）
  - INSULATION          → type=insulation          （保温材料，8 条规则）
  - GARAGE              → type=garage              （车库，7 条规则）
  - SMOKE_VENT          → type=smoke_vent          （排烟窗，7 条规则）
  - REFUGE_AREA         → type=refuge_area         （避难区，6 条规则）
  - ALARM_BUTTON        → type=alarm_button        （报警按钮，6 条规则）
  - FACADE              → type=facade              （立面，5 条规则）
  - MANUAL_CALL_POINT   → type=manual_call_point   （手动报警，5 条规则）
  - SLAB                → type=slab                （板，5 条规则）
  - OPENING             → type=opening             （洞口，4 条规则）
  - BOILER_ROOM         → type=boiler_room         （锅炉房，1 条规则）
  - OIL_ROOM            → type=oil_room            （油机房，2 条规则）
  - FIRE_POOL           → type=fire_pool           （消防水池，3 条规则）
  - FIRE_DEPT_CONN      → type=fire_department_connection（水泵接合器，3 条规则）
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


def _make_synth_p6(path: Path) -> None:
    doc = ezdxf.new("R2010")
    msp = doc.modelspace()

    def rect(x0, y0, w, h, layer):
        pts = [(x0, y0), (x0 + w, y0), (x0 + w, y0 + h), (x0, y0 + h)]
        msp.add_lwpolyline(pts, close=True, dxfattribs={"layer": layer})

    def circle(cx, cy, r, layer):
        msp.add_circle(center=(cx, cy), radius=r, dxfattribs={"layer": layer})

    def text(x, y, s):
        t = msp.add_text(s, height=200, dxfattribs={"layer": "TEXT"})
        t.dxf.insert = (x, y)

    # ── FIRE_ZONE：防火分区（矩形，≥2500m² 判 DIM-002）──
    rect(0, 0, 30000, 20000, "FIRE_ZONE")
    text(1000, 21000, "防火分区 A")

    # ── ELEVATOR：普通电梯（矩形，EXIST-007/017、COUNT-014）──
    rect(32000, 0, 2500, 2500, "ELEVATOR")
    text(32000, 3000, "电梯 1")

    # ── FIRE_WATER_TANK：消防水箱（DIM-035/036）──
    rect(32000, 5000, 6000, 6000, "FIRE_WATER_TANK")
    text(32000, 11500, "消防水箱")

    # ── INSULATION：保温材料（THERM-003/004/006/016）──
    rect(0, 22000, 8000, 500, "INSULATION")
    text(0, 22800, "外墙保温")

    # ── GARAGE：车库（COUNT-013、DIM-021/022 等）──
    rect(10000, 22000, 12000, 8000, "GARAGE")
    text(10000, 30500, "地下车库")

    # ── SMOKE_VENT：排烟窗（AREA-011/017、DIM-110）──
    rect(25000, 22000, 3000, 1500, "SMOKE_VENT")
    text(25000, 24000, "排烟窗")

    # ── REFUGE_AREA：避难区（AREA-020、DIM-109）──
    rect(30000, 22000, 8000, 6000, "REFUGE_AREA")
    text(30000, 28500, "避难区")

    # ── ALARM_BUTTON：报警按钮（DIM-117/122/125）──
    circle(40000, 0, 100, "ALARM_BUTTON")
    text(40000, 300, "报警按钮")

    # ── FACADE：立面（THERM-007 等）──
    rect(40000, 3000, 6000, 500, "FACADE")
    text(40000, 3800, "立面")

    # ── MANUAL_CALL_POINT：手动报警（DIM-117/122/125）──
    circle(40000, 6000, 100, "MANUAL_CALL_POINT")
    text(40000, 6300, "手动报警")

    # ── SLAB：板（STR-011/015 等）──
    rect(0, 32000, 10000, 2000, "SLAB")
    text(0, 34500, "楼板")

    # ── FLOOR：楼层（THERM-003/004/006 等）──
    rect(0, 37000, 12000, 3000, "FLOOR")
    text(0, 40500, "楼层")

    # ── OPENING：洞口（DIST-015 等）──
    rect(12000, 32000, 2000, 1000, "OPENING")
    text(12000, 33500, "洞口")

    # ── BOILER_ROOM：锅炉房（DIM-028 等）──
    rect(16000, 32000, 6000, 5000, "BOILER_ROOM")
    text(16000, 37500, "锅炉房")

    # ── OIL_ROOM：油机房（DIM-028 等）──
    rect(24000, 32000, 5000, 4000, "OIL_ROOM")
    text(24000, 36500, "油机房")

    # ── FIRE_POOL：消防水池（DIM-035 等）──
    rect(32000, 32000, 8000, 6000, "FIRE_POOL")
    text(32000, 38500, "消防水池")

    # ── FIRE_DEPT_CONN：水泵接合器（COUNT-006/009）──
    circle(42000, 32000, 150, "FIRE_DEPT_CONN")
    text(42000, 32300, "水泵接合器")

    # ── 参考背景墙体（WALL 层，保证无回归）──
    rect(-2000, -2000, 46000, 42000, "WALL")

    doc.saveas(str(path))
    sz = path.stat().st_size
    print(f"OK {path.name} ({sz} bytes)")


if __name__ == "__main__":
    _make_synth_p6(OUT_DIR / "synth_p6_missing_types.dxf")
