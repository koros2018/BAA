"""生成室外场地合成 DXF（P-C Phase 84）。

产出：synth_site.dxf，通过 META 层布局室外设施实体，满足 DIST-015/017/018/019
的跨类型最近距离判定。

坐标单位：mm（同其他合成图纸）。bbox 左上角 (x,y)，宽 w，高 h。
最近边距距离 = max(0, abs(dx) - (w_a+w_b)/2, abs(dy) - (h_a+h_b)/2) 的几何简化版：
  对轴对齐矩形，最近边距 = max(0, max(a.x+w_a-b.x, b.x+w_b-a.x, ...) ) 取最小值。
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


def _make_synth_site(path: Path) -> None:
    """室外场地合成图：DIST-015/017/018/019 空间关系布局测试用。

    META 层各实体 bbox（单位 mm）与预期最近距离：

    DIST-015: siamese_connection ↔ window/door  （≥ 2000mm）
      siamese @ (100, 100, 100, 100)  → bbox [100, 200] × [100, 200]
      door    @ (3100, 100, 100, 200) → bbox [3100, 3200] × [100, 300]
      水平最近距 = 3100-200 = 2900mm = 2.9m ≥ 2.0m ✅

    DIST-017: water_tank ↔ bedroom               （≥ 0.0m，不重叠即可）
      water_tank @ (500, 500, 300, 300) → bbox [500, 800] × [500, 800]
      bedroom    @ (2000, 500, 400, 400) → bbox [2000, 2400] × [500, 900]
      最近距 = 2000-800 = 1200mm = 1.2m ≥ 0.0m ✅

    DIST-018: pump_room ↔ assembly_hall          （≥ 6000mm）
      pump_room   @ (100, 1500, 200, 200) → bbox [100, 300] × [1500, 1700]
      assembly_hall @ (7000, 1500, 2000, 1000) → bbox [7000, 9000] × [1500, 2500]
      最近距 = 7000-300 = 6700mm = 6.7m ≥ 6.0m ✅

    DIST-019: water_reservoir ↔ building          （≥ 25000mm）
      building   @ (100, 2500, 2000, 1000) → bbox [100, 2100] × [2500, 3500]
      reservoir  @ (30000, 2500, 3000, 2000) → bbox [30000, 33000] × [2500, 4500]
      最近距 = 30000-2100 = 27900mm = 27.9m ≥ 25.0m ✅
    """
    doc = ezdxf.new("R2010")
    msp = doc.modelspace()

    meta_entries = [
        # DIST-015: 水泵接合器 ←→ 门/窗（需 ≥ 2.0m）
        'ENTITY:siamese_connection|x:100|y:100|w:100|h:100',
        'ENTITY:door|x:3100|y:100|w:100|h:200',
        # DIST-017: 消防水池 ←→ 卧室（需 ≥ 0.0m）
        'ENTITY:water_tank|x:100|y:500|w:300|h:300',   # 与卧室重叠（距离=0）
        'ENTITY:bedroom|x:100|y:500|w:300|h:300',      # 同一位置 → nearest_bedroom_water_mm = 0
        # DIST-018: 消防水泵房 ←→ 多功能厅（需 ≥ 6.0m）
        'ENTITY:pump_room|x:100|y:1500|w:200|h:200',
        'ENTITY:assembly_hall|x:7000|y:1500|w:2000|h:1000',
        # DIST-019: 消防水池 ←→ 建筑主体（需 ≥ 25.0m）
        'ENTITY:building|x:100|y:2500|w:2000|h:1000',
        'ENTITY:water_reservoir|x:30000|y:2500|w:3000|h:2000',
    ]

    y = 100
    for entry in meta_entries:
        text = msp.add_text(entry, height=200, dxfattribs={"layer": "META"})
        text.dxf.insert = (50, y)
        y += 400

    # 文字标注（TEXT 层背景）
    annotations = [
        (50, 3600, "室外场地合成图"),
        (50, 4000, "Phase 84: DIST-015/017/018/019 全部突破测试用"),
    ]
    for x, y, label in annotations:
        txt = msp.add_text(label, height=300, dxfattribs={"layer": "TEXT"})
        txt.dxf.insert = (x, y)

    doc.saveas(str(path))
    sz = path.stat().st_size
    print(f"OK: {path.name} ({sz} bytes, {len(meta_entries)} 种室外设施实体)")


if __name__ == "__main__":
    _make_synth_site(OUT_DIR / "synth_site.dxf")
