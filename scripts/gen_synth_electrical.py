"""生成电气专业合成 DXF（P-C Phase 83）。

产出：synth_electrical.dxf，通过 META 层直接注入电气实体元数据。

覆盖电气规则 target_entities 全集：
  power_supply / emergency_power / generator / battery / ups        → EXIST-026/042/077/108/121
  cable / conduit / wiring / trunking / electrical                 → EXIST-024/078/120/122
  distribution_box / panel / switchboard / distribution_panel      → EXIST-045/079
  grounding / earth / ground_bus                                   → EXIST-109/123/DIM-124
  breaker                                                          → EXIST-117
  lightning_protection                                             → EXIST-123

DIM-112（切换时间≤30s）：power_supply.switch_time_s=5
DIM-124（接地电阻≤4Ω）：grounding.grounding_resistance_ohm=2
其余 EXIST-* 规则：只要实体存在（exists=True 或任意属性非空）即 PASS。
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


def _make_synth_electrical(path: Path) -> None:
    """电气专业合成图纸：模拟 GB50016 / GB50116 示例节点布局。

    所有实体通过 META 层注入，跳过常规图层分类，直接构建 SemanticEntity。
    """
    doc = ezdxf.new("R2010")
    msp = doc.modelspace()

    # ── META 层：结构化元数据实体 ────────────────────────────────────────
    meta_entries = [
        # ── 消防电源 / 应急电源 ───────────────────────────────────────
        # EXIST-026: 消防水泵双电源 target={fire_pump,power_supply,electrical}
        'ENTITY:power_supply|x:1000|y:1000|w:3000|h:2000|exists:True|switch_time_s:5.0',
        # EXIST-042: 应急电源设置 target={emergency_power,power_supply}
        'ENTITY:emergency_power|x:5000|y:1000|w:2000|h:2000|exists:True',
        # EXIST-077: 一类高层消防电源负荷等级 target={power_supply,emergency_power,electrical,generator}
        'ENTITY:generator|x:8000|y:1000|w:2000|h:2000|exists:True',
        # EXIST-108/121: 备用电源/双电源 target={power_supply,emergency_power,battery,ups}
        'ENTITY:battery|x:1000|y:3500|w:2000|h:2000|exists:True',
        'ENTITY:ups|x:3500|y:3500|w:2000|h:2000|exists:True',
        # ── 配电线路 ──────────────────────────────────────────────────
        # EXIST-024/078/120/122: 电缆/穿管保护 target={cable,conduit,electrical,wiring,trunking}
        'ENTITY:cable|x:1000|y:6000|w:4000|h:2000|exists:True',
        'ENTITY:conduit|x:5500|y:6000|w:3000|h:2000|exists:True',
        # ── 配电箱 ────────────────────────────────────────────────────
        # EXIST-045/079: 配电箱防火 target={distribution_box,electrical} 和 {distribution_box,electrical,panel,switchboard}
        'ENTITY:distribution_box|x:1000|y:8500|w:3000|h:2000|exists:True',
        # ── 接地防雷 ──────────────────────────────────────────────────
        # EXIST-109/123: 接地干线/防雷接地 target={grounding,earth,ground_bus,electrical}
        'ENTITY:grounding|x:5000|y:8500|w:3000|h:2000|exists:True|grounding_resistance_ohm:2.0',
        # ── 非消防电源切断 ────────────────────────────────────────────
        # EXIST-117: 非消防电源联动切断 target={power_supply,electrical,distribution_panel,breaker}
        'ENTITY:breaker|x:1000|y:11000|w:3000|h:2000|exists:True',
    ]

    y = 1000
    for entry in meta_entries:
        text = msp.add_text(entry, height=200, dxfattribs={"layer": "META"})
        text.dxf.insert = (100, y)
        y += 3000

    # 文字标注（TEXT 层背景）
    annotations = [
        (50, 13000, "电气专业合成图"),
        (50, 13500, "Phase 83: EXIST-024~123 全部突破测试用"),
    ]
    for x, y, label in annotations:
        txt = msp.add_text(label, height=300, dxfattribs={"layer": "TEXT"})
        txt.dxf.insert = (x, y)

    doc.saveas(str(path))
    sz = path.stat().st_size
    print(f"OK: {path.name} ({sz} bytes, {len(meta_entries)} 种电气实体类型)")


if __name__ == "__main__":
    _make_synth_electrical(OUT_DIR / "synth_electrical.dxf")
