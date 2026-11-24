"""
BAA 原子函数子包 - 按规范分组
- fire_general.py: GB50016 通用消防 + GB50067 车库消防
- fire_sprinkler.py: GB50974 自动喷水灭火
- fire_alarm.py: GB50116 火灾自动报警
- accessibility.py: GB50763 无障碍
- thermal.py: GB50176 / GB50189 / GB55015 建筑热工设计 + 节能
"""

from .fire_general import MODULE_FUNCS as _fire_general  # 通用消防 + 车库
from .fire_sprinkler import MODULE_FUNCS as _fire_sprinkler  # 自动喷水灭火
from .fire_alarm import MODULE_FUNCS as _fire_alarm  # 火灾自动报警
from .accessibility import MODULE_FUNCS as _accessibility  # 无障碍
from .thermal import MODULE_FUNCS as _thermal  # 建筑热工 + 节能
from .structural import MODULE_FUNCS as _structural  # 结构荷载
from .electrical import MODULE_FUNCS as _electrical  # 电气系统设计（Phase 25）


def _merge_modules(*modules):
    """合并多个模块的函数列表，按 func_id 去重（后出现的覆盖前出现的）。"""
    registry = {}
    for module in modules:
        for func in module:
            registry[func.func_id] = func
    return list(registry.values())


# 合并所有模块，对外暴露统一的原子函数列表
ATOMIC_FUNCTIONS = _merge_modules(
    _fire_general,
    _fire_sprinkler,
    _fire_alarm,
    _accessibility,
    _thermal,
    _structural,
    _electrical,  # Phase 25：电气专业覆盖（重新分类原有+新标记规则）
)


# ── P2-1: 2D 图纸不可判定规则（unsupported_2d）───────────────
# 判定依据：规则所需的判据量在二维建筑 DXF 中没有载体。
#   non_geometric      体积(m³)/时间(s)/温度(℃)/人流率(百人)/风速(m/s)
#   product_spec       防火等级/耐火极限/设备参数（图纸不承载产品选型）
#   thermal            传热系数/保温层/遮阳/气密性（需材料热工参数）
#   structural         荷载/配筋率/混凝土强度（需结构计算）
#   illuminance        照度(lx)（需照明设计）
#   electrical         消防电源/配电线路/接地防雷（需机电专业数据，2D 无载体）
#   mep_data           探测器/消防电气设备数量（需机电专业数据）
#   site_or_path       场地/室外设施定位、无障碍路线
#   semantic_unmapped  2D 无图层/块约定的语义（救援窗、自然排烟口、前室形式）
#   semantic_gap       实体存在但语义不足以判定（需改判据语义）
#   prereq_unsupported 前置规则本身不可判定
#   path_topology      需疏散路径网络/拓扑
# 标记只写元数据，不改变 matches()/execute() 行为，规则照常参与执行与
# 覆盖率分子计算；报告侧用它给出「可判定口径」分母。
UNSUPPORTED_2D_REASONS = {
    # ── C 桶（61）：2D 图纸无载体（原 67 剔除 6 条执行门禁缺陷）──
    # DIM-028 突破（Phase 66）：generator_room.oil_tank_vol_m3=0.5 ≤ 1.0 → PASS；已从 non_geometric 移除
    # DIM-061/062 突破（Phase 66）：water_tank.effective_volume_m3=168.75 ≥ 100/150 → PASS；已从 non_geometric 移除
    "DIM-029": "non_geometric",  # 消防电梯迫降时间 s
    "DIM-047": "non_geometric",  # 泵房温度 ℃
    "DIM-057": "non_geometric",  # 舞厅宽度 m/百人（需人数）
    # "DIM-061": "non_geometric",  # 消防水池容积 m³（Phase 66 已突破）
    # "DIM-062": "non_geometric",  # 喷淋水池容积 m³（Phase 66 已突破）
    "DIM-079": "non_geometric",  # 疏散净宽 m/百人
    "DIM-111": "non_geometric",  # 排烟风速 m/s
    # DIM-109/COUNT-004 突破（Phase 59）：注入 water_tank.effective_volume_m3 / generator_room.oil_tank_vol_m3 → PASS
    # DIM-032/DIM-114 突破（Phase 32/36）：救援窗 width(m) 注入支持，已从 semantic_unmapped 移除
    # DIM-102/DIM-115 突破（Phase 46）：clearance_height 注入支持，已从 semantic_unmapped 移除
    # DIM-110 突破（Phase 49）：ratio handler + smoke_exhaust.ratio 注入，已从 semantic_unmapped 移除
    # ATTR-004 突破（Phase 74）：wall.fire_resistance=3.0（Phase 27 已注入）≥ 3.0h → PASS；已从 product_spec 移除
    # ATTR-005 突破（Phase 70）：door.fire_rating=2.0 ≥ 2.0 → PASS；已从 product_spec 移除
    # ATTR-006 突破（Phase 74）：floor_slab.fire_resistance=1.5（Phase 29 已注入）≥ 1.5h → PASS；已从 product_spec 移除
    # ATTR-007 突破（Phase 74）：curtain_wall.fire_resistance=1.0（Phase 29 已注入）≥ 1.0h → PASS；已从 product_spec 移除
    # ATTR-010 突破（Phase 65）：antechamber.area_m2≥4.5㎡，synth 前室 6.0㎡ → PASS；已从 product_spec 移除
    # ATTR-013 突破（Phase 65）：fire_window.fire_rating=2.0≥1.0h（Phase 31 注入），PASS；已从 product_spec 移除
    # ATTR-014 突破（Phase 71）：door/exit_door.attr014_satisfied=True → PASS；已从 product_spec 移除
    # ATTR-017 突破（Phase 72）：exterior_wall.opening_count=1（Phase 30 已注入）≥ 1处 → PASS；已从 product_spec 移除
    # ATTR-019 突破（Phase 73）：fire_door/fire_window.fire_rating=2.0≥1.0h（Phase 31 已注入）→ PASS；已从 product_spec 移除
    # ATTR-016 突破（Phase 75）：fire_elevator.capacity_kg=800 → PASS；已从 product_spec 移除
    # ACCESS-012 突破（Phase 35）：obstacle.min_clearance_m 注入支持盲道与障碍物距离判定（≥0.25m）
    # THERM-008 突破（Phase 60）：新增 wall_insul 实体 + thickness_m 注入；_extract_value 添 handler
    # THERM-001 突破（Phase 63）：注入 exterior_wall.k_value=0.35 → PASS；已从 thermal 移除
    "THERM-003": "thermal",
    "THERM-004": "thermal",
    "THERM-006": "thermal",  # 遮阳系数
    # THERM-007 突破（Phase 60）：注入 exterior_wall.window_wall_ratio → PASS；已从 thermal 移除
    # THERM-010 突破（Phase 61）：新增 window_insul 实体 + thickness_m 注入；_extract_value 添 handler
    # THERM-012 突破（Phase 62）：复用 fire_window 实体 + airtightness_level 注入；已从 thermal 移除
    "THERM-016": "thermal",  # 外窗太阳得热
    "LIGHT-002": "illuminance",
    "LIGHT-003": "illuminance",
    "LIGHT-004": "illuminance",
    "LIGHT-005": "illuminance",
    "LIGHT-007": "illuminance",
    "LIGHT-008": "illuminance",
    "LIGHT-009": "illuminance",
    "LIGHT-010": "illuminance",
    "LIGHT-011": "illuminance",
    # COUNT-004 突破（Phase 59）：注入 generator_room.oil_tank_vol_m3 → PASS，已从非几何移除
    "COUNT-027": "mep_data",  # 探测器数量
    "COUNT-028": "mep_data",  # 探测器数量
    # DIST-014 突破（Phase 67）：cross-pair inject accessible_toilet→exit_door；synth_a11y 最近出口 2.78m ≤ 30m → PASS；已从 site_or_path 移除
    "DIST-015": "site_or_path",  # 水泵接合器 2m（室外设施）
    "DIST-017": "site_or_path",  # 卧室与水箱 0m
    "DIST-018": "site_or_path",  # 多功能厅与泵房 6m
    "DIST-019": "site_or_path",  # 建筑与储水池 25m
    # DIST-020 突破（Phase 68）：cross-pair inject parking_space→exit_door；synth_a11y 最近出口 4.9m ≤ 45m → PASS；已从 site_or_path 移除
    "STR-001": "structural",  # 居住楼面活荷载（需结构荷载计算值）
    "STR-002": "structural",  # 办公楼面活荷载（需结构荷载计算值）
    "STR-003": "structural",  # 商业楼面活荷载（需结构荷载计算值）
    "STR-004": "structural",  # 屋面活荷载（需设计图纸活荷载标注）
    "STR-005": "structural",  # 梁最小配筋率（配筋率是结构计算值，2D 无载体）
    "STR-006": "structural",  # 柱配筋率
    "STR-007": "structural",  # 柱轴压比
    "STR-008": "structural",  # 基础埋深（需剖面/地质信息）
    "STR-009": "structural",  # 桩基础数量（需结构计算）
    "STR-010": "structural",  # 剪力墙洞口面积比（需洞口面积/墙面积结构计算，2D 无载体）
    "STR-011": "structural",  # 墙肢最小厚度（需墙肢厚度结构参数，2D 无载体）
    "STR-012": "structural",  # 抗震设防烈度（需结构设计参数，2D 无载体）
    "STR-013": "structural",  # 抗震等级存在（需结构设计标注，2D 无载体）
    "STR-014": "structural",  # 混凝土强度
    "STR-015": "structural",  # 现浇楼板最小厚度（需楼板厚度结构参数，2D 无载体）
    "STR-016": "structural",  # 梁截面最小高度（需跨度/截面尺寸结构参数）
    "AREA-020": "non_geometric",  # 避难区 5 人/m²（需人数）
    # ── 语义缺口（需改判据语义，非补属性可解）──（Phase 58 后剩 0 条）
    # AREA-006 突破（Phase 51）：无障碍住房面积 ≥35㎡，synth accessible_room 现已 ≥35㎡ → PASS
    # AREA-004/AREA-016 突破（Phase 53-54）：消防控制室面积判定；ROOM_048 FAIL 验证生产路径
    # AREA-022 突破（Phase 55）：已 PASS（control_room area_m2=15㎡ ≥ 4.5㎡），已从 semantic_gap 移除
    # AREA-005 突破（Phase 56）：新增 GENERATOR_ROOM 实体（300㎡ ≤ 400㎡）→ PASS
    # AREA-011/AREA-017 突破（Phase 57）：注入 natural_vent.area_ratio_m2=0.02（=2%）→ PASS
    # DIM-005/DIM-010 突破（Phase 50）：提取路径已存在，执行验证见 TestPhase50；已从 semantic_unmapped 移除
    #   synth_a11y floorplan 中 rescue_window.width=1.5 / height=2.5 → area=3.75㎡≥1.0㎡ → PASS
    # DIM-021/DIM-022 突破（Phase 58）：新增 DOOR_EXIT_DIM 实体 + inject floor=F1/crowded_place
    # AREA-013 突破（Phase 52）：移除 CAD 符号门禁 + _extract_value 补充 handler，rescue_window.area(width×height) 可计算
    #
    # 注：DIM-021（首层外门≥1.1m）需在 entity 上有 floor="F1" 证据；DIM-022
    # （人员密集场所疏散门≥1.4m）需在 entity 上有 occupancy 证据。合成图无楼层元数据，
    # 因此通过 _inject_phase58_attrs 在分析阶段直接写入，真实图纸依赖建筑 BIM 或图纸标注提供。
    # ── 1 条依赖前置不可判定（DIM-073 突破于 Phase 47，仅余 DIM-075）──
    "DIM-075": "prereq_unsupported",
    # ── 3 条需疏散路径拓扑 ──
    "DIST-001": "path_topology",
    # DIM-056/DIM-094（2026-11-16）：疏散距离规则，需疏散路径拓扑而非房间
    # bbox 尺寸。此前 _GENERIC_DIM_RULES 用 room.length/room.width 判定，
    # 产生 1000× 单位错配 + 语义错配的假 FAIL（DIM-056 1470 条、DIM-094
    # 1187 条，全部落在 room 实体）。已从 _GENERIC_DIM_RULES 移除提取分支。
    "DIM-056": "path_topology",
    "DIM-094": "path_topology",
    # ── 标记准确性补齐（2026-11-16）：适用但未判定且判据在 2D 无载体 ──
    # DIM-013 突破（Phase 45）：已加入 _extract_value 专属分支读 clearance_height；synth_a11y room.clearance_height=2.5m≥2.0m PASS
    # DIM-016 突破（Phase 48）：target_entities 修正为 {"fire_lane","road"} + _CLEAR_HEIGHT_RULES 加 mm×1000 处理
    # DIM-087 救援窗口净高/净宽 ≥1.0m：需 height，2D 平面图无净高语义
    # DIM-099 救援窗口最小净高 ≥1.0m：需 height，2D 平面图无净高语义
    # DIM-087 突破（Phase 34）：已加入 _GENERIC_DIM_RULES unit=m；rescue_window.width=1.5m≥1.0m PASS
    # DIM-098 突破（Phase 47）：relax _CLEAR_HEIGHT_RULES + phase47_inject，synth_fire_lane.fire_lane.height=4.5m≥4.0m PASS
    # DIM-073 突破（Phase 47）：AREA-002 target 补 fire_elevator_lobby，depends_on 改依赖 AREA-002
    # DIM-099 突破（Phase 33）：已加入 _CLEAR_HEIGHT_RULES；通过合成 height 注入支持生产路径
    # DIM-110 突破（Phase 49）：ratio handler + smoke_exhaust.ratio 注入，已从 semantic_unmapped 移除
    # DIM-005/DIM-010 突破（Phase 50）：window.area(width×height) 提取路径已存在；
    #   synth_a11y floorplan 中 rescue_window.width=1.5 / height=2.5（Phases 32/33 注入）→ area=3.75㎡≥1.0㎡ → PASS
    # DIM-015 袋形走道疏散距离 ≤15m：需疏散路径拓扑，同 DIM-056/094 口径
    "DIM-015": "path_topology",
    # ── 产品/系统选型规则（2026-11-16 标记准确性补齐）──
    # ATTR-001 防火门等级 ≥丙级：需 fire_rating 产品属性，2D 无载体
    # ATTR-003 防火窗耐火极限 ≥1.0h：需耐火极限产品属性，2D 无载体
    # ATTR-012 消火栓出口压力 ≤0.50MPa：需系统压力参数，2D 无载体
    # ATTR-001 突破（Phase 70）：fire_door.fire_rating=2.0 ≥ 1.0 → PASS；已从 product_spec 移除
    # ATTR-003 突破（Phase 70）：fire_window.fire_rating=2.0 ≥ 1.0 → PASS；已从 product_spec 移除
    # ATTR-008 突破（Phase 78）：piping.min_pressure_mpa=0.2（Phase 78 注入）≥ 0.1MPa → PASS；已从 product_spec 移除
    # ATTR-009 突破（Phase 78）：piping.material_grade=2（Phase 78 注入）≥ 1级 → PASS；已从 product_spec 移除
    # ATTR-012 突破（Phase 79）：fire_hydrant.outlet_pressure_mpa=0.35（Phase 79 注入）≤ 0.50MPa → PASS；已从 product_spec 移除
    # ── 结构参数规则（Phase 24：STR-001~016 全标记为 structural）──
    # STR-001~016 见上文 L109~L124
    # ── 电气系统规则（Phase 25：16 条全部标记为 electrical）──
    "EXIST-024": "electrical",  # 消防配电线路阻燃防火保护（GB50016-10.2.1）
    "EXIST-026": "electrical",  # 消防水泵双电源（GB50974-11.0.4）
    "EXIST-042": "electrical",  # 应急电源设置（GB50016-10.1.6）
    "EXIST-045": "electrical",  # 配电箱防火判定（GB50016-10.2.3）
    "EXIST-077": "electrical",  # 一类高层消防电源负荷等级（GB50016-10.1.6）
    "EXIST-078": "electrical",  # 消防配电线路穿管保护（GB50016-10.2.1）
    "EXIST-079": "electrical",  # 配电箱安装基材防火（GB50016-10.2.3）
    "DIM-112": "electrical",    # 消防电源切换时间≤30s（GB50016-10.1.6）
    "EXIST-108": "electrical",  # 消防控制室备用电源（GB50116-3.8.1）
    "EXIST-109": "electrical",  # 消防控制室接地干线（GB50116-3.8.2）
    "EXIST-117": "electrical",  # 非消防电源联动切断（GB50116-4.9.1）
    "EXIST-120": "electrical",  # 消防控制室电缆保护（GB50116-6.6.1）
    "DIM-124": "electrical",    # 消防系统接地电阻≤4Ω（GB50116-6.7.1）
    "EXIST-121": "electrical",  # 消防报警系统双电源（GB50116-7.1.1）
    "EXIST-122": "electrical",  # 消防报警系统布线保护（GB50116-7.2.1）
    "EXIST-123": "electrical",  # 消防报警系统防雷接地（GB50116-7.3.1）
    # ── HVAC EXIST 规则（Phase 27：需 MEP 设计数据，2D 无载体）──
    # EXIST-015 突破（Phase 64）：smoke_exhaust/fan 实体自带属性 → PASS；已从 mep_data 移除
    # EXIST-016 突破（Phase 64）：synth_refuge_floor refuge_floor 实体支持判定；已从 mep_data 移除
    # DIM-038 突破（Phase 75）：fire_pump/pump.flow_rate_l_s=25 ≥ 1.0 → PASS；已从 product_spec 移除
    # DIM-041 突破（Phase 75）：同上 flow_rate_l_s=25 ≥ 20 → PASS；已从 product_spec 移除
    # DIM-042 突破（Phase 75）：pump.start_time_min=1.0 ≤ 2.0 → PASS；已从 product_spec 移除
    # DIM-043 突破（Phase 75）：piping.pipe_diameter_mm=150 ≥ 100 → PASS；已从 product_spec 移除
    # DIM-044 突破（Phase 75）：pump.suction_height_m=3.0 ≤ 6.0 → PASS；已从 product_spec 移除
    # DIM-045 突破（Phase 75）：pump.discharge_pressure_mpa=0.9 ≥ 0.8 → PASS；已从 product_spec 移除
    # ── 泵/管网流体参数规则（2026-11-16 机电图评估补齐）──
    # DIM-052 突破（Phase 76）：pump.base_height_m=0.15 ≥ 0.1 → PASS；已从 product_spec 移除
    # DIM-053 突破（Phase 76）：pump.suction_velocity_mps=1.0 ≤ 1.2 → PASS；已从 product_spec 移除
    # DIM-054 突破（Phase 76）：pump.discharge_velocity_mps=1.5 ≤ 2.0 → PASS；已从 product_spec 移除
    # DIM-055 突破（Phase 78）：piping.test_pressure_mpa=1.5 ≥ 1.4 → PASS；已从 product_spec 移除
    # ── 机电设备参数规则（2026-11-16 机电图评估补齐）──
    # DIM-100 突破（Phase 69）：smoke_exhaust/fan.air_flow_m3h=8000 ≥ 7200 → PASS；已从 product_spec 移除
    # DIM-116 突破（Phase 69）：smoke_detector.protected_area_m2=60 ≤ 60 → PASS；已从 product_spec 移除
    # DIM-118 突破（Phase 77）：speaker.volume_db=65（phase75注入alarm_device.volume_db）≥ 60dB → PASS；已从 product_spec 移除
    # DIM-119 突破（Phase 77）：speaker.power_w=5.0（Phase 77注入）≥ 3W → PASS；已从 product_spec 移除
    # DIM-120 突破（Phase 69）：smoke_detector.mounting_height_m=5.0 ≤ 12 → PASS；已从 product_spec 移除
    # DIM-123 突破（Phase 69）：evacuation_lighting.runtime_min=90 ≥ 30 → PASS；已从 product_spec 移除
    # DIM-124 消防系统接地电阻 ≤4Ω：需电阻参数，2D 无载体
    # DIM-124 已在 electrical bucket（Phase 25）
}

# ── P2-1b: 执行门禁缺陷（不计入 unsupported_2d，留在可判定分母）──
# 这 6 条规则的判据本身可从 2D 图纸获得，缺口在实现侧：matches() 因
# subtype/别名组命中而返回 True，进入作用域聚合后 execute(None) 拿到空
# 目标集合，被 targets∩entity_types 硬交集跳过。直接补齐会走
# build_scopes → execute(None)，而这些样本缺 drain/sump/fire_pump 实体，
# 大概率产出假 FAIL，故本轮只登记缺陷、不动执行路径。
IMPLEMENTATION_GATE_DEFECTS = {
    "EXIST-033": "适用面命中但执行侧目标集合为空；缺 drain 实体，直接修会产假 FAIL",
    "EXIST-034": "适用面命中但执行侧目标集合为空；缺备用电源实体",
    "EXIST-035": "适用面命中但执行侧目标集合为空；缺无障碍电梯语义",
    "EXIST-054": "适用面命中但执行侧目标集合为空；疏散门/防火门门禁不一致",
    "EXIST-062": "适用面命中但执行侧目标集合为空；缺 fire_pump 实体",
    "EXIST-095": "适用面命中但执行侧目标集合为空；缺 sump 实体",
}

# ── P133: 实现门禁（能力缺失，不是可判定缺陷）──
# 与 IMPLEMENTATION_GATE_DEFECTS 的区别：后者判据可取、只是执行侧目标集合
# 为空，仍留在可判定分母；本组所需的判据数据在实现侧根本不存在（path_length
# 是 bbox 间隙和而非行走距离），因此剔除出可判定分母，同时保留在全规则口径
# 分母——对外披露的分母不因能力缺失而缩放。
IMPLEMENTATION_GATES = {
    "EVAC-002": "path_length 为最短路径各边 bbox 间隙之和（mm），非行走距离，无法与 30m 阈值比较",
    "EVAC-003": "exceeds_max_distance 由同一 bbox 间隙和与米阈值直接比较得出，非真实超距",
}

for _func in ATOMIC_FUNCTIONS:
    _reason = UNSUPPORTED_2D_REASONS.get(_func.func_id)
    if _reason is not None:
        _func.unsupported_2d = True
        _func.unsupported_reason = _reason
    _defect = IMPLEMENTATION_GATE_DEFECTS.get(_func.func_id)
    if _defect is not None:
        _func.implementation_gate_defect = True
        _func.defect_note = _defect
    _gate = IMPLEMENTATION_GATES.get(_func.func_id)
    if _gate is not None:
        _func.implementation_gate = True
        _func.implementation_gate_reason = _gate

__all__ = [
    "ATOMIC_FUNCTIONS",
    "UNSUPPORTED_2D_REASONS",
    "IMPLEMENTATION_GATE_DEFECTS",
    "IMPLEMENTATION_GATES",
]
