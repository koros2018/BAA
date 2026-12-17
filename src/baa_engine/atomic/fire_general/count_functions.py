"""
BAA 原子函数 - COUNT 类别
17 条原子函数
"""

from ...atomic_functions import (
    AtomicFunction,
    FuncCategory,
)

MODULE_FUNCS = [
    AtomicFunction(
        "COUNT-001",
        "安全出口数量判定",
        FuncCategory.COUNT,
        "GB50016-5.5.8",
        "安全出口不应少于2个",
        ">=",
        2.0,
        "个",
        target_entities=["fire_zone"],
    ),
    AtomicFunction(
        func_id="COUNT-002",
        name="高层建筑避难层数量判定",
        description="建筑高度大于100m时每50m应设一个避难层（GB50016-5.5.23）",
        category=FuncCategory.COUNT,
        clause_id="GB50016-5.5.23",
        target_entities={"refuge_floor"},
        operator="ge",
        threshold=1.0,
        unit="个",
        depends_on=[],
    ),
    AtomicFunction(
        func_id="COUNT-003",
        name="封闭楼梯间数量判定",
        description="建筑高度不大于21m的住宅建筑可采用敞开楼梯间（GB50016-5.5.25）",
        category=FuncCategory.COUNT,
        clause_id="GB50016-5.5.25",
        target_entities={"staircase", "stair"},
        operator="ge",
        threshold=1.0,
        unit="个",
        depends_on=[],
    ),
    AtomicFunction(
        func_id="COUNT-004",
        name="柴油发电机储油量判定",
        description="柴油发电机房储油间储油量不应大于1m³（GB50016-5.4.15）",
        category=FuncCategory.COUNT,
        clause_id="GB50016-5.4.15",
        target_entities={"generator_room", "oil_room"},
        operator="le",
        threshold=1.0,
        unit="m3",
        depends_on=[],
    ),
    AtomicFunction(
        func_id="COUNT-013",
        name="汽车库疏散出口数量判定",
        description="汽车库每个防火分区安全出口不应少于2个（GB50067-6.0.2）",
        category=FuncCategory.COUNT,
        clause_id="GB50067-6.0.2",
        target_entities={"exit", "door", "fire_door", "garage"},
        operator="ge",
        threshold=2,
        unit="个",
        depends_on=[],
        # 候选 9（2026-12-14）: 汽车库规则（GB50067-6.0.2）需车库场景。
        # 此前无前置，target 含泛化 exit/door 导致 80 张无车库图纸假适用
        # （适用但 0 判定，纯分母污染）。加 garage 前置剔除。
        prerequisite_types={"garage"},
    ),
    AtomicFunction(
        func_id="COUNT-014",
        name="消防电梯数量判定",
        description="高层民用建筑每个防火分区消防电梯不应少于1台（GB50016-7.3.2）",
        category=FuncCategory.COUNT,
        clause_id="GB50016-7.3.2",
        target_entities={"fire_elevator"},
        operator="ge",
        threshold=1,
        unit="台",
        depends_on=[],
    ),
    AtomicFunction(
        func_id="COUNT-015",
        name="疏散楼梯数量判定",
        description="公共建筑每个防火分区安全出口不应少于2个（GB50016-5.5.8）",
        category=FuncCategory.COUNT,
        clause_id="GB50016-5.5.8",
        # 候选 13 D2（2026-12-17）: 加 fire_zone 容器。COUNT-015 语义是
        # 「每个防火分区安全出口 ≥2」，与 COUNT-001/019/025 同口径，判定
        # 载体是 fire_zone 容器的 exit_count（语义层 _inject_zone_exit_counts
        # 注入）。此前 target 仅 exit/safety_exit/staircase，fire_zone 容器
        # 不匹配 → 适用但 0 判定（3 张 fire_zone 图纸）。加 fire_zone 与
        # COUNT-025（target 含 fire_zone）对齐。
        target_entities={"staircase", "exit", "safety_exit", "fire_zone"},
        operator="ge",
        threshold=2,
        unit="个",
        depends_on=[],
        # 候选 9（2026-12-14）: 疏散楼梯数量判定需楼梯场景。此前无前置，
        # target 含泛化 exit 导致 39 张无 staircase 图纸假适用（0 判定）。
        # 加 staircase 前置剔除。
        prerequisite_types={"staircase"},
    ),
    AtomicFunction(
        func_id="COUNT-016",
        name="房间疏散门数量判定",
        description="公共建筑内每个房间疏散门不应少于2个（GB50016-5.5.15）",
        category=FuncCategory.COUNT,
        clause_id="GB50016-5.5.15",
        target_entities={"room", "public_room"},
        operator=">=",
        threshold=2.0,
        unit="个",
        depends_on=[],
    ),
    AtomicFunction(
        func_id="COUNT-017",
        name="住宅安全出口数量判定",
        description="住宅建筑每个单元安全出口不应少于2个（GB50016-5.5.29）",
        category=FuncCategory.COUNT,
        clause_id="GB50016-5.5.29",
        target_entities={"floor", "residential_unit", "fire_zone"},
        operator=">=",
        threshold=2.0,
        unit="个",
        depends_on=[],
        # 候选 9（2026-12-14）: 住宅安全出口规则（GB50016-5.5.29）需住宅/防火
        # 分区场景。此前无前置，target 含泛化 floor 导致 25 张无 fire_zone/
        # residential_unit 图纸假适用（0 判定）。加场景前置剔除。
        prerequisite_types={"fire_zone", "residential_unit"},
    ),
    AtomicFunction(
        func_id="COUNT-019",
        name="防火分区安全出口数量判定",
        description="公共建筑每个防火分区安全出口不应少于2个（GB50016-5.5.8）",
        category=FuncCategory.COUNT,
        clause_id="GB50016-5.5.8",
        target_entities={"exit", "exit_door", "fire_compartment", "room"},
        operator=">=",
        threshold=2.0,
        unit="个",
        depends_on=[],
        # 候选 10（2026-12-15）: 防火分区安全出口规则（GB50016-5.5.8）需防火
        # 分区场景。此前无前置，target 含泛化 exit/room 导致 68 张无防火分区
        # 图纸假适用（0 判定）。场景实体取 fire_compartment ∪ fire_zone（两种
        # 命名），保留有 fire_zone 的 5 张判定图（11e4504ed29b 等）。
        prerequisite_types={"fire_compartment", "fire_zone"},
    ),
    AtomicFunction(
        func_id="COUNT-020",
        name="大房间疏散门数量判定",
        description="面积大于50㎡的房间疏散门数量不应少于2个（GB50016-5.5.15）",
        category=FuncCategory.COUNT,
        clause_id="GB50016-5.5.15",
        target_entities={"room", "hall", "auditorium", "classroom"},
        operator=">=",
        threshold=2.0,
        unit="个",
        depends_on=[],
    ),
    AtomicFunction(
        func_id="COUNT-021",
        name="住宅单元每层安全出口数量判定",
        description="住宅建筑每个单元每层安全出口不应少于2个（GB50016-5.5.25）",
        category=FuncCategory.COUNT,
        clause_id="GB50016-5.5.25",
        target_entities={"exit", "exit_door", "staircase", "stair"},
        operator=">=",
        threshold=2.0,
        unit="个",
        depends_on=[],
        # 候选 10（2026-12-15）: 住宅单元每层安全出口规则（GB50016-5.5.25）
        # 需住宅/楼梯场景。此前无前置，target 含泛化 exit 导致 39 张无
        # staircase/residential_unit 图纸假适用（0 判定）。加场景前置剔除。
        prerequisite_types={"staircase", "residential_unit"},
    ),
    AtomicFunction(
        func_id="COUNT-022",
        name="18层以上住宅安全出口数量判定",
        description="18层以上住宅建筑每个单元每层安全出口不应少于2个（GB50016-5.5.29）",
        category=FuncCategory.COUNT,
        clause_id="GB50016-5.5.29",
        target_entities={"exit", "exit_door", "staircase", "stair"},
        operator=">=",
        threshold=2.0,
        unit="个",
        depends_on=[],
        # 候选 10（2026-12-15）: 18层以上住宅安全出口规则（GB50016-5.5.29）
        # 需住宅/楼梯场景。此前无前置，target 含泛化 exit 导致 39 张无
        # staircase/residential_unit 图纸假适用（0 判定）。加场景前置剔除。
        prerequisite_types={"staircase", "residential_unit"},
    ),
    AtomicFunction(
        func_id="COUNT-023",
        name="防火分区消防电梯数量判定",
        description="每个防火分区消防电梯数量不应少于1台（GB50016-7.3.2）",
        category=FuncCategory.COUNT,
        clause_id="GB50016-7.3.2",
        target_entities={"fire_elevator", "elevator", "lift"},
        operator=">=",
        threshold=1.0,
        unit="台",
        depends_on=[],
    ),
    AtomicFunction(
        func_id="COUNT-024",
        name="高层住宅安全出口数量判定",
        description="高层住宅建筑每个单元安全出口不应少于2个（GB50016-5.5.26）",
        category=FuncCategory.COUNT,
        clause_id="GB50016-5.5.26",
        target_entities={"exit", "safety_exit", "door", "staircase"},
        operator=">=",
        threshold=2.0,
        unit="个",
        depends_on=[],
        # 候选 10（2026-12-15）: 高层住宅安全出口规则（GB50016-5.5.26）需
        # 住宅/楼梯/防火分区场景。此前无前置，target 含泛化 exit/door 导致
        # 72 张无场景图纸假适用（0 判定）。加场景前置剔除。
        prerequisite_types={"fire_zone", "staircase", "residential_unit"},
    ),
    AtomicFunction(
        func_id="COUNT-025",
        name="公共建筑安全出口数量判定",
        description="公共建筑每个防火分区安全出口不应少于2个（GB50016-5.5.15）",
        category=FuncCategory.COUNT,
        clause_id="GB50016-5.5.15",
        target_entities={"exit", "safety_exit", "door", "fire_zone"},
        operator=">=",
        threshold=2.0,
        unit="个",
        depends_on=[],
        # 候选 10（2026-12-15）: 公共建筑安全出口规则（GB50016-5.5.15）需
        # 防火分区场景。此前无前置，target 含泛化 exit/door 导致 76 张无
        # fire_zone 图纸假适用（0 判定）。加场景前置剔除。
        prerequisite_types={"fire_zone"},
    ),
    AtomicFunction(
        func_id="COUNT-026",
        name="房间疏散门数量判定",
        description="建筑面积大于50m²的房间应设不少于2个疏散门（GB50016-5.5.16）",
        category=FuncCategory.COUNT,
        clause_id="GB50016-5.5.16",
        # 判定对象是 room 容器（聚合房间内疏散门数，_inject_container_counts
        # 注入 door_count）；door 类 target 保留兼容旧口径，但 door 实体无
        # door_count 属性 → _extract_value 返回 None → 不判定。
        target_entities={"room", "public_room", "hall", "auditorium", "classroom",
                         "door", "room_door", "exit_door", "evacuation_door"},
        operator=">=",
        threshold=2.0,
        unit="个",
        depends_on=[],
        # 候选 10（2026-12-15）: 房间疏散门规则（GB50016-5.5.16）需房间场景。
        # 此前无前置，target 含泛化 door 导致 10 张无 room 图纸假适用
        # （0 判定）。加 room 前置剔除。
        prerequisite_types={"room"},
    ),
]
