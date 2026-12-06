"""P6 · villa-door-width：门宽误报专项修复验证。

三层守卫回归测试：
  W1（classify.py）：Furniture/hatch/v 层 ARC 不得被归为 door
  W2（evacuation.py）：非建筑构件层门不得获得 is_evacuation_door=True
  W3（atomic_functions.py）：clear_width < 300mm 的实体DIM-033/034 静默跳过
验收标准：
  - drawing-52 v5 findings 保持 0
  - villa-details DIM-033/034 FAIL ≤ 5
  - pytest ≥ 3232 passed（全量零回归）
  - 本文件新增用例 ≥ 8 条
"""

import pytest

from src.baa_engine.semantic_analyzer.classify import (
    _is_non_building_door_layer,
    _is_building_door_layer,
    _classify_by_geometry,
)
from src.baa_engine.atomic_functions import FuncRegistry
from src.baa_engine.drawing_parser import RawPrimitive


# ── W1：classify.py 图层守卫 ──────────────────────────────────────────────

@pytest.mark.parametrize(
    "layer,expected_non",
    [
        ("Furniture", True),
        ("furniture", True),   # case insensitive check via upper()
        ("hatch", True),
        ("HATCH", True),
        ("V-", True),
        ("v-", True),
        # 候选 10c：villa v 层（矢量/描线层）裸单字符精确匹配；
        # "VIEW" 等合法子串层名不得误伤。
        ("v", True),
        ("V", True),
        ("VIEW", False),
        ("EVAL", False),
        ("DETAIL", True),
        ("MARKER", True),
        ("SYMBOL", True),
        ("ANNO", True),
        ("ANNOTATION", True),
        ("DIMENSION", True),
        # PUB_DIM v1（2026-11-27）: "DIM" 子串覆盖天正 PUB_DIM 尺寸图层
        ("PUB_DIM", True),
        ("PUB_DIMX", True),
        ("DIM", True),
        # 合法建筑门层应返回 False
        ("DOOR", False),
        ("doors", False),
        ("门", False),
        ("Door", False),
        ("门禁", False),
        ("安全出口", False),
        ("EXIT_DOOR", False),
        ("fire_door", False),
        ("FireDoor", False),
        ("防火门", False),
        ("", False),            # 空层历史兼容
        ("0", False),           # layer "0" 历史兼容
        ("DOOR-A", False),      # 前缀匹配
        ("门-A", False),
    ],
)
def test_is_non_building_door_layer(layer, expected_non):
    """非建筑构件层过滤与建筑门白名单对照验证。"""
    assert _is_non_building_door_layer(layer) is expected_non


@pytest.mark.parametrize(
    "layer,expected_building",
    [
        ("", True),
        ("0", True),
        ("DOOR", True),
        ("doors", True),
        ("门", True),
        ("Door", True),
        ("门禁", True),
        ("安全出口", True),
        ("EXIT_DOOR", True),
        ("fire_door", True),
        ("FireDoor", True),
        ("防火门", True),
        ("DOOR-A", True),       # 前缀命中
        ("door-set", True),     # 前缀命中
        ("家具", False),
        ("FURNITURE", False),
        ("hatch", False),
        ("V-", False),
        ("DETAIL", False),
        ("SYMBOL", False),
    ],
)
def test_is_building_door_layer(layer, expected_building):
    """建筑门专用白名单严格匹配验证。"""
    assert _is_building_door_layer(layer) is expected_building


# ── W3：DIM-033/034 clear_width 物理下限 ───────────────────────────────────

@pytest.fixture
def registry():
    return FuncRegistry()


class TestDim033034ClearWidthLowerBound:
    """W3 单元测试：clear_width < 300mm 的门实体对 DIM-033/034 不产出 FAIL。"""

    def test_small_arc_door_skipped_dim033(self, registry):
        """家具铰链级小ARC（clear_width=0.06m → 60mm）→ DIM-033 静默。"""
        ent = {
            "type": "door",
            "properties": {
                "is_evacuation_door": True,
                "clear_width": 0.06,   # 60mm —— 典型 Furniture 层 ARC 半径
            },
        }
        r = registry.get("DIM-033").execute(ent)
        assert r is None, "clear_width=60mm 应被物理下限守卫静默跳过"

    @pytest.mark.parametrize("width_m", [0.095, 0.105, 0.118, 0.131, 0.25, 0.299])
    def test_sub_300mm_all_skipped(self, registry, width_m):
        """所有 <300mm 的 clear_width 在 DIM-033 下均静默。"""
        ent = {
            "type": "door",
            "properties": {
                "is_evacuation_door": True,
                "clear_width": width_m,
            },
        }
        r = registry.get("DIM-033").execute(ent)
        assert r is None, f"clear_width={width_m}m 应被跳过"

    def test_just_above_threshold_passes(self, registry):
        """clear_width=0.3m（300mm）≥ 下限，正常进入判定（threshold=900mm → FAIL）。"""
        ent = {
            "type": "door",
            "properties": {
                "is_evacuation_door": True,
                "clear_width": 0.3,
            },
        }
        r = registry.get("DIM-033").execute(ent)
        assert r is not None, "clear_width=300mm 刚好触底但仍应被判定"
        assert r.result == "FAIL", "300mm 明显小于 900mm 阈值"

    def test_realistic_door_passes(self, registry):
        """真实疏散门 900mm → DIM-033 PASS。"""
        ent = {
            "type": "door",
            "properties": {
                "is_evacuation_door": True,
                "clear_width": 0.9,
            },
        }
        r = registry.get("DIM-033").execute(ent)
        assert r is not None
        assert r.result == "PASS"
        assert r.actual == pytest.approx(900.0)

    def test_narrow_service_door_fails_not_silent(self, registry):
        """管井窄门 400mm 仍应被判定（FAIL），不应被物理下限漏掉。"""
        ent = {
            "type": "door",
            "properties": {
                "is_evacuation_door": True,
                "clear_width": 0.4,
            },
        }
        r = registry.get("DIM-033").execute(ent)
        assert r is not None
        assert r.result == "FAIL", "400mm 应报 FAIL（不是被静默）"

    def test_dim034_same_guard_applies(self, registry):
        """DIM-034（threshold=850mm）同样受 clear_width 下限保护。"""
        ent = {
            "type": "exit_door",
            "properties": {
                "is_evacuation_door": True,
                "clear_width": 0.06,
            },
        }
        r = registry.get("DIM-034").execute(ent)
        assert r is None, "DIM-034 同样应静默 sub-300mm 门宽"

    def test_normal_exit_door_passes_dim034(self, registry):
        ent = {
            "type": "exit_door",
            "properties": {
                "is_evacuation_door": True,
                "clear_width": 1.0,
            },
        }
        r = registry.get("DIM-034").execute(ent)
        assert r is not None
        assert r.result == "PASS"


# ── PUB_DIM v1（2026-11-27）：LINE 分支图层守卫 ────────────────────────────
# A23 云计算中心图纸中 377 条 PUB_DIM 尺寸线（400-2000mm、短边≈0）与 210 条
# PUB_HATCH 填充线被 LINE 几何兜底误标为 door（其中 DOOR_6175 为 599.8mm
# 尺寸线，触发 DIM-033/034 critical/major）。修复：LINE/2点LWPOLYLINE 分支
# 与 ARC 分支同口径叠加 _is_non_building_door_layer 守卫，"DIM" 关键词覆盖
# 天正 PUB_DIM 尺寸图层。


def _line_prim(layer: str, length_mm: float) -> RawPrimitive:
    """构造垂直 LINE 图元（长 length_mm mm，短边≈0）。"""
    return RawPrimitive(
        "LINE",
        layer,
        f"T_{layer}",
        {"x": 0.0, "y": 0.0, "width": 0.0, "height": length_mm},
        {
            "length": length_mm,
            "start_point": {"x": 0.0, "y": length_mm},
            "end_point": {"x": 0.0, "y": 0.0},
        },
    )


class TestPubDimLineDoorGuard:
    """LINE/2点LWPOLYLINE 短边≈0 且 400-2000mm 长度段的图层守卫。"""

    def test_pub_dim_line_not_door(self):
        """PUB_DIM 尺寸线（599.8mm）不得归为 door。"""
        prim = _line_prim("PUB_DIM", 599.8)
        assert _classify_by_geometry(None, prim) == "other"

    def test_pub_hatch_line_not_door(self):
        """PUB_HATCH 填充轮廓线（700mm）不得归为 door（HATCH 关键词）。"""
        prim = _line_prim("PUB_HATCH", 700.0)
        assert _classify_by_geometry(None, prim) == "other"

    def test_dimension_layer_line_not_door(self):
        """DIMENSION 标注图层线不得归为 door（原有关键词，LINE 分支现生效）。"""
        prim = _line_prim("DIMENSION", 800.0)
        assert _classify_by_geometry(None, prim) == "other"

    def test_layer0_line_still_door(self):
        """门层 "0"（T3 天正门块线）700mm LINE 仍归 door——守卫不误伤。"""
        prim = _line_prim("0", 700.0)
        assert _classify_by_geometry(None, prim) == "door"

    def test_doors_layer_line_still_door(self):
        """doors 图层 900mm LINE 仍归 door。"""
        prim = _line_prim("doors", 900.0)
        assert _classify_by_geometry(None, prim) == "door"

    def test_two_point_lwpolyline_pub_dim_not_door(self):
        """2 点 LWPOLYLINE 与 LINE 等价，PUB_DIM 上同样守卫。"""
        prim = RawPrimitive(
            "LWPOLYLINE",
            "PUB_DIM",
            "T_2PL",
            {"x": 0.0, "y": 0.0, "width": 0.0, "height": 600.0},
            {
                "point_count": 2,
                "length": 600.0,
                "points": [(0.0, 0.0), (0.0, 600.0)],
            },
        )
        assert _classify_by_geometry(None, prim) == "other"
