"""Generate synthetic entertainment venue DXF for non_geometric rule breakthroughs."""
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


def _make_synth_entertainment(path: Path) -> None:
    """歌舞娱乐场所合成图：DIM-057（舞厅疏散宽度）测试用。

    META 层：entertainment_venue 实体，带有 width_m 和 people_count 属性。
    """
    doc = ezdxf.new("R2010")
    msp = doc.modelspace()

    meta_entries = [
        # DIM-057: 歌舞娱乐场所宽度 ≥ 1.0m/百人
        # width_m=12.0, people_count=50 → ratio = 12/(50/100)=24 ≥ 1.0 → PASS
        'ENTITY:entertainment_venue|x:100|y:100|w:6000|h:2000|width_m:12.0|people_count:50',
        # DIM-079 也匹配 room，此处额外标注 subtype=entertainment 以触发 ENT 匹配
        'ENTITY:ktv|x:100|y:3000|w:4000|h:2000|width_m:8.0|people_count:40',
    ]

    y = 100
    for entry in meta_entries:
        text = msp.add_text(entry, height=200, dxfattribs={"layer": "META"})
        text.dxf.insert = (50, y)
        y += 3500

    annotations = [(50, 7500, "娱乐场合成图"), (50, 7900, "Phase 84: DIM-057/079 突破测试用")]
    for x, y, label in annotations:
        txt = msp.add_text(label, height=300, dxfattribs={"layer": "TEXT"})
        txt.dxf.insert = (x, y)

    doc.saveas(str(path))
    sz = path.stat().st_size
    print(f"OK: {path.name} ({sz} bytes, {len(meta_entries)} 种娱乐实体类型)")


if __name__ == "__main__":
    _make_synth_entertainment(OUT_DIR / "synth_entertainment.dxf")
