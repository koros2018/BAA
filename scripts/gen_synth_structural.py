"""生成结构专业合成 DXF（P-C Phase 82）。

产出：synth_structural.dxf，包含以下新增实体类型（通过 META 层注入）：
  - BEAM        → type=beam           （梁，配筋率+深度跨度比）
  - COLUMN      → type=column         （柱，配筋率）
  - FOUNDATION  → type=foundation     （基础，埋深）
  - PILE        → type=pile           （桩，桩基数量）
  - STRUCTURE   → type=structure      （建筑结构整体，抗震烈度/等级）
  - SHEAR_WALL  → type=shear_wall     （剪力墙，洞口面积比）
  - SLAB_STRUCT → type=slab           （楼板，混凝土强度等级）

所有实体通过 META 层直接构建 SemanticEntity，跳过常规图层分类。
属性注入由 _inject_phase82_attrs 在 analyze() 中补充（若实体已含该属性则不覆盖）。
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


def _make_synth_structural(path: Path) -> None:
    """结构专业合成图纸：模拟典型框架-剪力墙结构平面图示例节点。

    META 层语法：ENTITY:<type>|x:<x>|y:<y>|w:<w>|h:<h>|key:value|...
    用于 P-C Phase 82 结构规则生产路径突破测试。
    """
    doc = ezdxf.new("R2010")
    msp = doc.modelspace()

    # ── META 图层：结构化元数据实体 ──────────────────────────────────────
    meta_entries = [
        # 梁（BEAM）：配筋率 0.6%，深度跨度比 0.1（≥ 1/12 ≈ 0.0833）
        'ENTITY:beam|x:1000|y:1000|w:5000|h:500|rebar_ratio_pct:0.6|depth_to_span_ratio:0.1',
        # 柱（COLUMN）：配筋率 0.6%（满足 ≥0.55% 下限且 ≤5.0% 上限）
        'ENTITY:column|x:2000|y:2000|w:500|h:500|rebar_ratio_pct:0.6',
        # 基础（FOUNDATION）：埋深 1.0m（≥ 0.5m）
        'ENTITY:foundation|x:3000|y:1000|w:2000|h:2000|embedment_depth_m:1.0',
        # 桩基（PILE）：4根桩（≥ 2/3 根要求）
        'ENTITY:pile|x:3500|y:4000|w:1000|h:1000|pile_count:4',
        # 建筑结构整体（STRUCTURE）：设防烈度 8度（≥6度），有抗震等级
        'ENTITY:structure|x:5000|y:1000|w:3000|h:3000|seismic_intensity_deg:8.0|has_seismic_grade:1.0',
        # 剪力墙（SHEAR_WALL）：洞口面积比 0.3（≤ 50%）
        'ENTITY:shear_wall|x:1000|y:4000|w:4000|h:3000|opening_ratio:0.3',
        # 楼板（SLAB）：混凝土强度 C30=30MPa（≥ C20=20MPa）
        'ENTITY:slab|x:3000|y:4000|w:3000|h:2000|concrete_grade_mp:30.0',
    ]

    for i, entry in enumerate(meta_entries):
        y = 1000 + i * 600
        text = msp.add_text(entry, height=200, dxfattribs={"layer": "META"})
        text.dxf.insert = (100, y)

    # 文字标注（TEXT 层背景，保证不回归）
    annotations = [
        (50, 500, "结构专业合成图"),
        (50, 4200, "STR-001~016 全部突破测试用"),
    ]
    for x, y, label in annotations:
        txt = msp.add_text(label, height=300, dxfattribs={"layer": "TEXT"})
        txt.dxf.insert = (x, y)

    doc.saveas(str(path))
    sz = path.stat().st_size
    print(f"OK: {path.name} ({sz} bytes, {len(meta_entries)} 种结构实体类型)")


if __name__ == "__main__":
    _make_synth_structural(OUT_DIR / "synth_structural.dxf")
