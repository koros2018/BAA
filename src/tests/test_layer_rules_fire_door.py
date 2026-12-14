"""
候选 8（2026-12-14）: DOOR_FIRE 图层识别为 fire_door

图层名含 FIRE+DOOR 语义（天正门库 $DorLib2D$ 块 + DOOR_FIRE 图层），
此前被 "DOOR" 子串误判为普通 door。实测 baa-file-074c9274af1a.dxf
DOOR_FIRE 层 2 个 $DorLib2D$ 门块未识别为 fire_door。
子串匹配按长度降序，"DOOR_FIRE"(9) 优先于 "DOOR"(4) 命中。
"""

import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.baa_engine.semantic_analyzer.classify import _classify_by_layer


class TestDoorFireLayer:
    def test_door_fire_is_fire_door(self):
        """DOOR_FIRE 图层应识别为 fire_door（含 FIRE+DOOR 语义）。"""
        # _classify_by_layer 是实例方法，用 None 作为 self（不使用 self 属性）
        assert _classify_by_layer(None, "DOOR_FIRE") == "fire_door"

    def test_door_fire_variant(self):
        """DOOR_FIRE 变体（DOOR_FIRE_2 / X-DOOR_FIRE）同识别为 fire_door。"""
        assert _classify_by_layer(None, "DOOR_FIRE_2") == "fire_door"
        assert _classify_by_layer(None, "X-DOOR_FIRE") == "fire_door"

    def test_fire_door_still_fire_door(self):
        """FIRE_DOOR 图层保持 fire_door（回归）。"""
        assert _classify_by_layer(None, "FIRE_DOOR") == "fire_door"

    def test_plain_door_unchanged(self):
        """普通 DOOR 图层保持 door（回归）。"""
        assert _classify_by_layer(None, "DOOR") == "door"

    def test_plain_fire_zone_unchanged(self):
        """FIRE_ZONE 图层保持 fire_zone（回归，DOOR_FIRE 不误伤）。"""
        assert _classify_by_layer(None, "FIRE_ZONE") == "fire_zone"

    def test_chinese_fire_door(self):
        """中文「防火门」图层保持 fire_door（回归）。"""
        assert _classify_by_layer(None, "防火门") == "fire_door"
