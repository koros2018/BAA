"""生成消防探测器合成 DXF（P-B Phase 4 扩展）。

产出：synth_detector.dxf，覆盖全部探测器类实体及通风/应急广播层：
  - SMOKE_DET   → type=smoke_detector   （CIRCLE r=50mm + TEXT "烟感"）
  - HEAT_DET    → type=heat_detector    （CIRCLE r=50mm + TEXT "温感"）
  - DET_1       → type=detector         （通用探测器 CIRCLE）
  - VESDA       → type=smoke_detector   （TEXT "VESDA"，已回归保护）
  - LSD         → type=detector         （侧向烟感，Phase 4 新增）
  - HSD         → type=heat_detector    （复合型探测器，Phase 4 新增）
  - FAS         → type=detector         （火灾报警系统层，Phase 4 新增）
  - SPEAKER     → type=emergency_broadcast（应急广播扬声器，Phase 4 新增）
  - VENT        → type=vent             （通风口，DIST-027 判定所需，Phase 4 新增）

验收标准：
  - smoke_detector ≥ 2、heat_detector ≥ 2、detector ≥ 3、emergency_broadcast ≥ 1、vent ≥ 1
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

    # ── 1. 烟感（SMOKE_DET，已有，保持不变）───────────────────────────────
    msp.add_circle(center=(1000, 1000), radius=50, dxfattribs={"layer": "SMOKE_DET"})
    lbl = msp.add_text("烟感", height=200, dxfattribs={"layer": "TEXT"})
    lbl.dxf.insert = (1000, 1100)

    # ── 2. 温感（HEAT_DET，已有）─────────────────────────────────────────
    msp.add_circle(center=(3000, 1000), radius=50, dxfattribs={"layer": "HEAT_DET"})
    lbl = msp.add_text("温感", height=200, dxfattribs={"layer": "TEXT"})
    lbl.dxf.insert = (3000, 1100)

    # ── 3. 通用探测器（DET_1，已有）───────────────────────────────────────
    msp.add_circle(center=(5000, 1000), radius=50, dxfattribs={"layer": "DET_1"})
    lbl = msp.add_text("探测器", height=200, dxfattribs={"layer": "TEXT"})
    lbl.dxf.insert = (5000, 1100)

    # ── 4. VESDA（已有，回归保护）────────────────────────────────────────
    lbl = msp.add_text("VESDA 吸气式探测", height=200, dxfattribs={"layer": "TEXT"})
    lbl.dxf.insert = (7000, 1000)

    # ── 5. LSD — 侧向烟雾探测器（P-B Phase 4 新增）────────────────────────
    msp.add_circle(center=(1000, 2500), radius=50, dxfattribs={"layer": "LSD"})
    lbl = msp.add_text("侧向烟感", height=200, dxfattribs={"layer": "TEXT"})
    lbl.dxf.insert = (1000, 2600)

    # ── 6. HSD — 复合感温/感烟探测器（P-B Phase 4 新增）────────────────────
    msp.add_circle(center=(3000, 2500), radius=50, dxfattribs={"layer": "HSD"})
    lbl = msp.add_text("温感烟感复合型", height=200, dxfattribs={"layer": "TEXT"})
    lbl.dxf.insert = (3000, 2600)

    # ── 7. FAS — 火灾报警系统层（P-B Phase 4 新增）────────────────────────
    # FAS 层通常含多个子设备符号；用单个 CIRCLE 表示代表符号
    msp.add_circle(center=(5000, 2500), radius=50, dxfattribs={"layer": "FAS"})
    lbl = msp.add_text("FAS 报警系统", height=200, dxfattribs={"layer": "TEXT"})
    lbl.dxf.insert = (5000, 2600)

    # ── 8. SPEAKER — 应急广播扬声器（P-B Phase 4 新增）────────────────────
    msp.add_circle(center=(7000, 2500), radius=50, dxfattribs={"layer": "SPEAKER"})
    lbl = msp.add_text("应急广播扬声器", height=200, dxfattribs={"layer": "TEXT"})
    lbl.dxf.insert = (7000, 2600)

    # ── 9. VENT — 通风口（Phase 4，DIST-027 需空调出口实体）───────────────────
    # 用矩形多段线模拟送风口符号
    vent_pts = [(1500, 2500), (2500, 2500), (2500, 2700), (1500, 2700), (1500, 2500)]
    msp.add_lwpolyline(vent_pts, close=True, dxfattribs={"layer": "VENT"})
    lbl = msp.add_text("送风风口", height=200, dxfattribs={"layer": "TEXT"})
    lbl.dxf.insert = (1500, 2750)

    # ── Row 2: Phase 5 新实体 ──────────────────────────────────────────────
    # 10. SMOKE_SENSOR — 烟感传感器（EXIST-100, DIST-029 所需）
    msp.add_circle(center=(1000, 4000), radius=50, dxfattribs={"layer": "SMOKE_SENSOR"})
    lbl = msp.add_text("烟感传感器", height=200, dxfattribs={"layer": "TEXT"})
    lbl.dxf.insert = (1000, 4100)

    # 11. LIGHT_ALARM — 声光报警器（EXIST-103, DIST-031 所需）
    msp.add_circle(center=(3000, 4000), radius=50, dxfattribs={"layer": "LIGHT_ALARM"})
    lbl = msp.add_text("声光报警器", height=200, dxfattribs={"layer": "TEXT"})
    lbl.dxf.insert = (3000, 4100)

    # 12. ALARM_DEVICE — 报警装置（EXIST-102, DIST-031 所需）
    msp.add_circle(center=(5000, 4000), radius=50, dxfattribs={"layer": "ALARM_DEVICE"})
    lbl = msp.add_text("报警装置", height=200, dxfattribs={"layer": "TEXT"})
    lbl.dxf.insert = (5000, 4100)

    # 13. SOUNDER — 警笛（DIST-031 所需，p70_tail 已有映射 → sounder）
    msp.add_circle(center=(7000, 4000), radius=50, dxfattribs={"layer": "SOUNDER"})
    lbl = msp.add_text("警笛", height=200, dxfattribs={"layer": "TEXT"})
    lbl.dxf.insert = (7000, 4100)

    # ── 参考背景墙体（WALL 层）─────────────────────────────────────────────
    wall_pts = [(0, 0), (9000, 0), (9000, 4500), (0, 4500), (0, 0)]
    msp.add_lwpolyline(wall_pts, close=True, dxfattribs={"layer": "WALL"})

    doc.saveas(str(path))
    sz = path.stat().st_size
    print(f"OK: {path.name} ({sz} bytes, 13 种实体图层)")


if __name__ == "__main__":
    _make_synth_detector(OUT_DIR / "synth_detector.dxf")

