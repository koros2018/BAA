"""
墙/门/窗/楼梯/走廊/防火分区/尺寸/出口/防火门/消防电梯/设备
"""

LAYER_RULES_CORE = {
    "WALL": "wall",
    "墙体": "wall",
    "墙": "wall",  # 字段
    "BEAM": "wall",  # 结构梁图层（real: BEAM, BEAM_SE, beam-line）
    "COLUMN": "column",  # 柱图层（real: column-line, COLUMN-hatch；T-A3 前误映为 wall，柱网被并入墙）
    "DOOR": "door",
    "门": "door",  # 字段
    "SB": "door",  # 水消防设备层门标记
    "WINDOW": "window",
    "窗": "window",
    "WIND": "window",  # 字段
    "STAIR": "stair",
    "楼梯": "stair",
    "STAIRS": "stair",  # 字段
    "MERDIVEN": "stair",  # 土耳其语"楼梯"，real: villa-details merdiven 图层
    "ESCALERA": "stair",  # 西班牙语"楼梯"（含 escalinata）
    "ESCALINATA": "stair",  # 意大利语"阶梯"
    "CORRIDOR": "corridor",
    "走道": "corridor",
    "走廊": "corridor",  # 字段
    "FIRE_ZONE": "fire_zone",
    "防火分区": "fire_zone",  # 字段
    "DIM": "dimension",
    "标注": "dimension",
    "尺寸": "dimension",  # 字段
    "DIMENSION": "dimension",  # 字段
    "DIM_": "dimension",  # real: DIM_ELEV, DIM_SYMB, AXIS_DIM
    "EXIT": "exit",
    "出口": "exit",
    "安全出口": "exit",  # 字段
    "FIRE_DOOR": "fire_door",
    "DOOR_FIRE": "fire_door",  # 候选 8（2026-12-14）: 图层名含 FIRE+DOOR 语义（天正门库
    # $DorLib2D$ 块 + DOOR_FIRE 图层），此前被 "DOOR" 子串误判为普通 door。
    # 实测 baa-file-074c9274af1a.dxf DOOR_FIRE 层 2 个 $DorLib2D$ 门块未识别为
    # fire_door。子串匹配按长度降序，"DOOR_FIRE"(9) 优先于 "DOOR"(4) 命中。
    "防火门": "fire_door",  # 字段
    # 候选 7（2026-12-05）: 「防火门监控器」= 火灾报警控制器面板（宽 0.5m 设备），
    # 非门构件。baa-file-288573eb 实测 96 个 fire_door 中 82 个来自该层，
    # 「防火门」子串命中 → DIM-033/034 尺寸不足假 FAIL。
    # 长表按关键字长度降序匹配，"防火门监控器"(5) 先于 "防火门"(3) 命中。
    "防火门监控器": "equipment",
    "监控器": "equipment",  # 消防监控器/控制器面板类设备层
    "FIRE_ELEV": "fire_elevator",
    "消防电梯": "fire_elevator",  # 字段
    "电-": "equipment",  # 电气设备图层（real: 电-系统-设备）
    "设备": "equipment",  # 设备
    "GCD": "equipment",  # 供电设备（real）
    "NET": "equipment",  # 网络设备（real）
    "气体": "equipment",  # 气体灭火设备
    "通风": "equipment",  # 通风设备
    # P-A Phase 2 · 无障碍设施（ACCESS-001~003, 006, 009~011 激活所需实体类型）
    "RAMP": "ramp",
    "坡道": "ramp",
    "ACCESSIBLE_DOOR": "accessible_door",
    "无障碍门": "accessible_door",
    "TACTILE_GUIDE": "tactile_guide",
    "导盲砖": "tactile_guide",
    "WHEELCHAIR": "wheelchair_space",
    "无障碍车位": "wheelchair_space",
    # P-A Phase 3 (P-A2) · 消防水系统（EXIST-008/014, DIM-035~037, COUNT-006 激活所需）
    "WATER_TANK": "water_tank",           # 高位消防水箱轮廓层
    "WATER_RESERVOIR": "water_reservoir",  # 消防水池轮廓层
    "SIAMESE_CONNECTION": "siamese_connection",  # 水泵接合器层
    # P-B Phase 4 · 探测器子类型 + 应急广播 + 通风（DIST-024~029/EXIST-104 激活所需）
    "LSD": "detector",          # Lateral Smoke Detector（侧向烟感）
    "HSD": "heat_detector",     # Heat Smoke Detector（温感烟感复合型）
    "FAS": "detector",          # Fire Alarm System（火灾报警系统层，归入通用探测器）
    "VENTILATION": "vent",      # 通风设备层
    "VENT": "vent",             # 通风缩写层
    "送风": "vent",             # 送风口/送风管层 → vent（DIST-027 需空调出口实体）
    # P-B Phase 5 · 其他探测器子类 + 报警设备（EXIST-102/103/DIST-028/031 激活所需）
    "SOUNDER": "sounder",           # 警笛/声响报警器（短词，走 SHORT_LAYER_RULES；核心层名保留）
}
