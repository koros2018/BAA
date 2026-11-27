"""水罐/水池 TEXT 关键词 HVAC/生活负语境守卫（2026-11-27）回归测试。

背景
----
1号厂房图纸批注"屋面增设成品不锈钢空调补水箱"（bbox 2.25km、位于 240km
偏移坐标）被 classify.py 的 TEXT 泛化关键词 "水箱" → water_tank 误识别，
触发 DIM-037 major（消防水箱有效水位 1.5m < 2.0m，1号厂房图纸 1 条）。
该批注描述 HVAC 空调补水箱（非消防设施），且几何上仅是批注文本块。

修复
----
classify.py TEXT 分支 "水箱"/"水池" 关键词增加负语境守卫：文本含
"空调/补水/生活/热水/冷水" 时归 "other"（HVAC/给排水设备，非消防判定目标）。
"消防水箱" 等消防语境与几何水罐识别不受影响。
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.baa_engine.drawing_parser import RawPrimitive
from src.baa_engine.semantic_analyzer.classify import _classify_by_geometry


def _text_prim(text: str) -> RawPrimitive:
    return RawPrimitive(
        "TEXT", "0", "T1", {"x": 0.0, "y": 0.0, "width": 100.0, "height": 10.0},
        {"text": text},
    )


class TestWaterTankTextGuard:
    """TEXT "水箱"/"水池" 关键词的负语境守卫。"""

    def test_hvac_annotation_not_water_tank(self):
        """1号厂房真实批注：空调补水箱（HVAC 设备）不得归 water_tank。"""
        prim = _text_prim("批注：屋面增设成品不锈钢空调补水箱")
        assert _classify_by_geometry(None, prim) == "other"

    def test_life_water_tank_not_water_tank(self):
        """生活水箱（给排水设备，非消防）不得归 water_tank。"""
        prim = _text_prim("生活水箱")
        assert _classify_by_geometry(None, prim) == "other"

    def test_hot_water_pool_not_water_reservoir(self):
        """热水水池不得归 water_reservoir。"""
        prim = _text_prim("热水水池")
        assert _classify_by_geometry(None, prim) == "other"

    def test_fire_water_tank_still_water_tank(self):
        """消防水箱（消防语境）仍归 water_tank。"""
        prim = _text_prim("消防水箱")
        assert _classify_by_geometry(None, prim) == "water_tank"

    def test_plain_water_tank_still_water_tank(self):
        """无负语境的 "水箱" 仍归 water_tank。"""
        prim = _text_prim("水箱")
        assert _classify_by_geometry(None, prim) == "water_tank"

    def test_plain_pool_still_water_reservoir(self):
        """无负语境的 "水池" 仍归 water_reservoir。"""
        prim = _text_prim("水池")
        assert _classify_by_geometry(None, prim) == "water_reservoir"

    def test_fire_pool_still_water_reservoir(self):
        """消防水池仍归 water_reservoir。"""
        prim = _text_prim("消防水池")
        assert _classify_by_geometry(None, prim) == "water_reservoir"
