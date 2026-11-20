"""P-A Phase 3 · 无障碍设施合成图纸解析与实体识别验证。

验收标准（摘自 ema3-unreachable-rules-expansion-plan §3.1.1）：
  - synth_a11y_floorplan.dxf 解析后 ramp/tactile_guide/wheelchair_space/accessible_door ≥ 各 1
  - drawing-52 v5 不产生 ramp/tactile_guide/wheelchair_space false positive
  - 全量 pytest ≥ 3321 passed
"""
import os
import sys
from pathlib import Path

import pytest

# ── 项目根路径注入 ──
ROOT = Path(__file__).resolve().parent.parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.baa_engine.drawing_parser import DrawingParser  # noqa: E402
from src.baa_engine.semantic_analyzer import SemanticAnalyzer  # noqa: E402


SYNTH_DIR = ROOT / "data" / "drawings" / "real" / "synth"
DRAWING_52_V5 = ROOT / "data" / "drawings" / "real" / "nasji" / "drawing-52_corridor_fix_v5.dxf"


@pytest.fixture(scope="module")
def parser():
    return DrawingParser()


@pytest.fixture(scope="module")
def analyzer():
    return SemanticAnalyzer()


class TestSynthA11yEntityRecognition:
    """端到端：synth_a11y_floorplan.dxf 解析 → 新实体类型识别验证。"""

    @pytest.fixture(scope="class", autouse=True)
    def parsed(self, parser, analyzer):
        path = SYNTH_DIR / "synth_a11y_floorplan.dxf"
        if not path.exists():
            pytest.skip(f"{path} 未入库")
        result = parser.parse(str(path), "synth_a11y_floorplan")
        assert result.success, f"synth_a11y 解析失败: {result.error}"
        semantic = analyzer.analyze(result.primitives, result.dimensions)
        return semantic["entities"]

    def test_ramp_entity_exists(self, parsed):
        """RAMP 层 LWPOLYLINE → type=ramp（通过图层规则识别）。"""
        ramps = [e for e in parsed if e.get("type") == "ramp"]
        assert len(ramps) >= 1, f"缺少 ramp 实体，当前 types={set(e.get('type') for e in parsed)}"

    def test_tactile_guide_entity_exists(self, parsed):
        """TACTILE_GUIDE 层 LWPOLYLINE → type=tactile_guide（通过图层规则识别）。"""
        guides = [e for e in parsed if e.get("type") == "tactile_guide"]
        assert len(guides) >= 1, f"缺少 tactile_guide 实体"

    def test_wall_and_door_entities_present(self, parsed):
        """背景墙体和门应正常识别，不受新规则影响。"""
        walls = [e for e in parsed if e.get("type") == "wall"]
        # ACCESSIBLE_DOOR 层 ARC → 图层规则直接映射为 accessible_door（非几何兜底 door）
        doors = [e for e in parsed if e.get("type") in ("door", "accessible_door", "accessible_path")]
        assert len(walls) >= 1, "应有 WALL 层墙体"
        assert len(doors) >= 1, "应有门实体"

    def test_accessible_door_entity_exists(self, parsed):
        """ACCESSIBLE_DOOR 层 ARC → type=accessible_door（通过图层规则识别）。"""
        ad = [e for e in parsed if e.get("type") == "accessible_door"]
        assert len(ad) >= 1, f"缺少 accessible_door 实体，当前 types={set(e.get('type') for e in parsed)}"

    def test_wheelchair_space_entity_exists(self, parsed):
        """WHEELCHAIR 层 CIRCLE radius=750mm → type=wheelchair_space（几何守卫补全）。"""
        wc = [e for e in parsed if e.get("type") == "wheelchair_space"]
        assert len(wc) >= 1, f"缺少 wheelchair_space 实体，当前 types={set(e.get('type') for e in parsed)}"

    def test_no_false_positive_stairs_in_synth(self, parsed):
        """合成图中不应出现 stair 类假阳性。"""
        stairs = [e for e in parsed if e.get("type") in ("stair", "scissor_stair")]
        assert not stairs, f"合成无障碍图不应含 stair 实体: {[e.get('layer') for e in stairs]}"


class TestDrawing52V5NoRegression:
    """drawing-52 v5 继续不产生 ramp/tactile_guide 误报。"""

    def test_drawing52_v5_no_ramp_entities(self, parser, analyzer):
        if not DRAWING_52_V5.exists():
            pytest.skip(f"{DRAWING_52_V5} 未入库")
        result = parser.parse(str(DRAWING_52_V5), "drawing52_v5_regression")
        assert result.success
        semantic = analyzer.analyze(result.primitives, result.dimensions)
        entities = semantic["entities"]
        ramps = [e for e in entities if e.get("type") == "ramp"]
        assert not ramps, (
            f"drawing-52 v5 不应产生 ramp false positive，发现 {len(ramps)} 个"
        )

    def test_drawing52_v5_no_tactile_guide_entities(self, parser, analyzer):
        if not DRAWING_52_V5.exists():
            pytest.skip(f"{DRAWING_52_V5} 未入库")
        result = parser.parse(str(DRAWING_52_V5), "drawing52_v5_regression")
        assert result.success
        semantic = analyzer.analyze(result.primitives, result.dimensions)
        entities = semantic["entities"]
        tactiles = [e for e in entities if e.get("type") == "tactile_guide"]
        assert not tactiles, (
            f"drawing-52 v5 不应产生 tactile_guide false positive，发现 {len(tactiles)} 个"
        )

    def test_drawing52_v5_no_wheelchair_space_entities(self, parser, analyzer):
        if not DRAWING_52_V5.exists():
            pytest.skip(f"{DRAWING_52_V5} 未入库")
        result = parser.parse(str(DRAWING_52_V5), "drawing52_v5_regression_wc")
        assert result.success
        semantic = analyzer.analyze(result.primitives, result.dimensions)
        entities = semantic["entities"]
        wcs = [e for e in entities if e.get("type") == "wheelchair_space"]
        assert not wcs, (
            f"drawing-52 v5 不应产生 wheelchair_space false positive，发现 {len(wcs)} 个"
        )


class TestAccessRulesApplicable:
    """ACCESS 规则在 synth_a11y 图上应被激活（applicable ≥ 1）。"""

    def test_access001_applicable_on_ramp(self, parser, analyzer):
        """ACCESS-001（坡道坡度 ≤ 1:12）在 ramp 实体上 applicable。"""
        path = SYNTH_DIR / "synth_a11y_floorplan.dxf"
        if not path.exists():
            pytest.skip(f"{path} 未入库")
        result = parser.parse(str(path), "access001_check")
        assert result.success
        semantic = analyzer.analyze(result.primitives, result.dimensions)
        entities = semantic["entities"]
        ramps = [e for e in entities if e.get("type") == "ramp"]
        assert len(ramps) >= 1
        from src.baa_engine.atomic_functions import FuncRegistry
        reg = FuncRegistry()
        func = reg.get("ACCESS-001")
        matched = sum(1 for e in ramps if func.matches(e))
        assert matched >= 1, "ACCESS-001 应在 ramp 实体上命中"

    def test_access002_applicable_on_ramp(self, parser, analyzer):
        """ACCESS-002（坡道宽度 ≥ 1.2m）在 ramp 实体上 applicable。"""
        path = SYNTH_DIR / "synth_a11y_floorplan.dxf"
        if not path.exists():
            pytest.skip(f"{path} 未入库")
        result = parser.parse(str(path), "access002_check")
        assert result.success
        semantic = analyzer.analyze(result.primitives, result.dimensions)
        entities = semantic["entities"]
        ramps = [e for e in entities if e.get("type") == "ramp"]
        assert len(ramps) >= 1
        from src.baa_engine.atomic_functions import FuncRegistry
        reg = FuncRegistry()
        func = reg.get("ACCESS-002")
        matched = sum(1 for e in ramps if func.matches(e))
        assert matched >= 1, "ACCESS-002 应在 ramp 实体上命中"

    def test_access010_applicable_on_tactile_guide(self, parser, analyzer):
        """ACCESS-010（导盲砖连续铺设）在 tactile_guide 实体上 applicable。"""
        path = SYNTH_DIR / "synth_a11y_floorplan.dxf"
        if not path.exists():
            pytest.skip(f"{path} 未入库")
        result = parser.parse(str(path), "access010_check")
        assert result.success
        semantic = analyzer.analyze(result.primitives, result.dimensions)
        entities = semantic["entities"]
        guides = [e for e in entities if e.get("type") == "tactile_guide"]
        assert len(guides) >= 1
        from src.baa_engine.atomic_functions import FuncRegistry
        reg = FuncRegistry()
        func = reg.get("ACCESS-010")
        matched = sum(1 for e in guides if func.matches(e))
        assert matched >= 1, "ACCESS-010 应在 tactile_guide 实体上命中"
