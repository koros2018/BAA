"""生成无障碍设施合成 DXF（P-A Phase 3 / P-C Phase 2 / P-C Phase 3）。

产出：synth_a11y_floorplan.dxf，包含以下实体类型：
  Row 1（Phase 3 已有）：
    - RAMP         → type=ramp        （坡道 LWPOLYLINE）
    - ACCESSIBLE_DOOR → type=accessible_door  （无障碍门 ARC）
    - TACTILE_GUIDE → type=tactile_guide  （导盲砖 LINE/LWPOLYLINE 区域）
    - WHEELCHAIR    → type=wheelchair_space  （轮椅回转空间 CIRCLE）
  Row 2（Phase 2，激活新规则）：
    - ELEVATOR     → type=accessible_elevator （ACCESS-006/EXIST-035）
    - TOILET       → type=accessible_toilet   （DIST-014 unsupported，仅实体识别验证）
    - PARKING      → type=parking_space       （COUNT-008）
    - HANDRAIL     → type=handrail            （EXIST-028）
    - EMERGENCY_CALL → type=emergency_call    （EXIST-036 与 TOILET 配对）
    - SIDEWALK     → type=sidewalk            （p70_tail 映射，实体识别验证）
  Row 3（Phase 3，新增）：
    - ACCESSIBLE_PATH → type=accessible_path （LWPOLYLINE 通道，激活 ACCESS-004）
    - TACTILE_PAVING  → type=tactile_paving  （LWPOLYLINE 宽≥0.3m，激活 ACCESS-011）
    - ACCESSIBLE_ROOM → type=accessible_room （LWPOLYLINE ≥ 7×5m=35㎡，激活 AREA-006/AREA-008）
  Row 4（Phase 5，新增）：
    - LANDING         → type=landing          （休息平台 LWPOLYLINE 1500×1500mm，激活 ACCESS-013）
    - CURB_RAMP       → type=curb_ramp        （缘石坡道 LWPOLYLINE 5000×1800mm，激活 ACCESS-018）
    - ACCESSIBLE_SIGN → type=accessible_sign  （CIRCLE r=100mm 标志符号，激活 EXIST-029）
  Row 5（Phase 7，新增）：
    - STAIRCASE       → type=staircase        （楼梯 LWPOLYLINE，激活 ACCESS-014/015/EXIST-028 prerequisite）
    - HOTEL_ROOM      → type=hotel_room       （LWPOLYLINE ≥ 9㎡，激活 ACCESS-016）

验收标准：
  Phase 3（已有）：ramp ≥ 1、accessible_door ≥ 1、tactile_guide ≥ 1、wheelchair_space ≥ 1。
  Phase 2：accessible_elevator ≥ 1、accessible_toilet ≥ 1、parking_space ≥ 1、
           handrail ≥ 1、emergency_call ≥ 1、sidewalk ≥ 1。
  Phase 3（新增）：accessible_path ≥ 1、tactile_paving ≥ 1、accessible_room ≥ 1。
  Phase 4：wheelchair_space diameter 属性存在且 ≥ 1000mm；accessible_toilet ≥ 1。
  Phase 5：landing ≥ 1、curb_ramp ≥ 1、accessible_sign ≥ 1。
  Phase 7：staircase ≥ 1（支持 ACCESS-014/015 applicable）、hotel_room ≥ 1（支持 ACCESS-016 applicable）。
  Phase 10：step ≥ 1（激活 ACCESS-005 prerequisite ramp+step；ACCESS-005 execute PASS）、
            auditorium ≥ 1（激活 ACCESS-017 applicable）、seat ≥ 1（同 ACCESS-017）。
  drawing-52 v5 不产生 ramp/tactile_guide false positive。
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


def _make_synth_a11y(path: Path) -> None:
    """无障碍楼层平面合成图纸：含坡道、无障碍门、导盲砖、轮椅回转空间及扩展实体。

    模拟 GB/T 50763-2012《无障碍设计规范》示例节点布局：
      Row 1（已有）：入口坡道、无障碍门、导盲砖、轮椅回转空间
      Row 2（Phase 2 新增）：无障碍电梯、无障碍卫生间、无障碍车位、扶手、紧急呼叫按钮、人行道
      Row 3（Phase 3 新增）：无障碍通道(ACCESSIBLE_PATH)、盲道砖(TACTILE_PAVING)、无障碍房间(ACCESSIBLE_ROOM)
      Row 4（Phase 5 新增）：休息平台(LANDING)、缘石坡道(CURB_RAMP)、无障碍标识(ACCESSIBLE_SIGN)
      Row 5（Phase 7 新增）：楼梯(STAIRCASE)、酒店客房(HOTEL_ROOM)
      Row 6（Phase 10 新增）：台阶(STEP)、观众厅(AUDITORIUM)
      Row 7（Phase 13 新增）：消防控制室(CONTROL_ROOM / FIRE_CONTROL 层)
    """
    doc = ezdxf.new("R2010")
    msp = doc.modelspace()

    # ── Row 1：Phase 3 已有实体 ──────────────────────────────────────
    # ── 坡道（RAMP 层）──────────────────────────────────────────────
    ramp_pts = [(0, 0), (30000, 0), (30000, 1800), (0, 1800)]
    msp.add_lwpolyline(ramp_pts, close=True, dxfattribs={"layer": "RAMP"})
    slope_txt = msp.add_text("坡度1:20", height=400, dxfattribs={"layer": "TEXT"})
    slope_txt.dxf.insert = (15000, 900)

    # ── 无障碍门（ACCESSIBLE_DOOR 层）──────────────────────────
    arc = msp.add_arc(
        center=(32000, 900), radius=900,
        start_angle=0, end_angle=90,
        dxfattribs={"layer": "ACCESSIBLE_DOOR"},
    )
    msp.add_line((32000, 0), (32000, 900), dxfattribs={"layer": "ACCESSIBLE_DOOR"})
    msp.add_line((32000, 900), (32900, 900), dxfattribs={"layer": "ACCESSIBLE_DOOR"})

    # ── 导盲砖区域（TACTILE_GUIDE 层）───────────────────────────
    tactile_rect = [(32000, 1800), (35000, 1800), (35000, 2100), (32000, 2100)]
    msp.add_lwpolyline(tactile_rect, close=True, dxfattribs={"layer": "TACTILE_GUIDE"})
    tactile_lbl = msp.add_text("导盲砖", height=300, dxfattribs={"layer": "TEXT"})
    tactile_lbl.dxf.insert = (33100, 1880)

    # ── 轮椅回转空间（WHEELCHAIR 层）────────────────────────────
    wheel_circ = msp.add_circle(
        center=(33500, 3500), radius=750,
        dxfattribs={"layer": "WHEELCHAIR"},
    )
    wc_lbl = msp.add_text("回转径φ1500", height=300, dxfattribs={"layer": "TEXT"})
    wc_lbl.dxf.insert = (33500, 4400)

    # ── Row 2：Phase 2 新增实体 ──────────────────────────────────────
    # 1. WHEEL → accessible_elevator（ACCESS-006 / EXIST-035）
    # 用矩形表示轿厢轮廓（1500mm×1500mm，符合最小深度要求）
    # P6 修复：无障碍电梯用专门图层 WHEEL（p74 已定义），
    # 普通 ELEVATOR 图层识别为 elevator（p70_freq），不再泛化为 accessible_elevator。
    elev_pts = [(0, 6000), (1500, 6000), (1500, 7500), (0, 7500)]
    msp.add_lwpolyline(elev_pts, close=True, dxfattribs={"layer": "WHEEL"})
    lbl = msp.add_text("无障碍电梯", height=300, dxfattribs={"layer": "TEXT"})
    lbl.dxf.insert = (300, 6300)

    # 2. TOILET → accessible_toilet（EXIST-036 通过 alarm_button/emergency_call 配对）
    toilet_pts = [(2000, 6000), (3500, 6000), (3500, 7500), (2000, 7500)]
    msp.add_lwpolyline(toilet_pts, close=True, dxfattribs={"layer": "TOILET"})
    lbl = msp.add_text("无障碍卫生间", height=300, dxfattribs={"layer": "TEXT"})
    lbl.dxf.insert = (2400, 6300)

    # 3. EMERGENCY_CALL → emergency_call（EXIST-036，在 TOILET 旁放置紧急呼叫按钮符号）
    msp.add_circle(center=(4000, 6750), radius=150, dxfattribs={"layer": "EMERGENCY_CALL"})
    lbl = msp.add_text("紧急呼叫", height=250, dxfattribs={"layer": "TEXT"})
    lbl.dxf.insert = (4000, 7000)

    # 4. PARKING → parking_space（COUNT-008，无障碍停车位用虚线框标识）
    park_pts = [(0, 8500), (5000, 8500), (5000, 10000), (0, 10000)]
    msp.add_lwpolyline(park_pts, close=True, dxfattribs={"layer": "PARKING"})
    lbl = msp.add_text("无障碍车位", height=300, dxfattribs={"layer": "TEXT"})
    lbl.dxf.insert = (1500, 8800)

    # 5. HANDRAIL → handrail（EXIST-028，沿坡道一侧设置扶手）
    # 用平行双线模拟扶手截面
    msp.add_line((31000, 2200), (31000, 5000), dxfattribs={"layer": "HANDRAIL"})
    msp.add_line((31200, 2200), (31200, 5000), dxfattribs={"layer": "HANDRAIL"})
    lbl = msp.add_text("扶手", height=250, dxfattribs={"layer": "TEXT"})
    lbl.dxf.insert = (31000, 5200)

    # 6. SIDEWALK → sidewalk（p70_tail 映射，仅做实体识别验证）
    msp.add_line((2000, 8200), (5000, 8200), dxfattribs={"layer": "SIDEWALK"})
    lbl = msp.add_text("人行道", height=250, dxfattribs={"layer": "TEXT"})
    lbl.dxf.insert = (2500, 8050)

    # ── Row 3：Phase 3 新增实体 ──────────────────────────────────────
    # 1. ACCESSIBLE_PATH → accessible_path（LWPOLYLINE 通道，宽≥1.2m）
    #    用于激活 ACCESS-004（通道净宽 ≥ 1.2m）
    path_pts = [(6000, 600), (34000, 600), (34000, 2000), (6000, 2000)]
    msp.add_lwpolyline(path_pts, close=True, dxfattribs={"layer": "ACCESSIBLE_PATH"})
    lbl = msp.add_text("无障碍通道", height=300, dxfattribs={"layer": "TEXT"})
    lbl.dxf.insert = (15000, 1400)

    # 2. TACTILE_PAVING → tactile_paving（LWPOLYLINE 盲道砖区域，宽≥0.3m）
    #    用于激活 ACCESS-011（盲道宽度 ≥ 0.3m）
    paving_pts = [(6000, 2500), (20000, 2500), (20000, 3000), (6000, 3000)]
    msp.add_lwpolyline(paving_pts, close=True, dxfattribs={"layer": "TACTILE_PAVING"})
    lbl = msp.add_text("盲道砖", height=300, dxfattribs={"layer": "TEXT"})
    lbl.dxf.insert = (11000, 2300)

    # 3. ACCESSIBLE_ROOM → accessible_room（LWPOLYLINE 闭合集，面积 ≥ 35㎡）
    #    用于激活 AREA-006（无障碍住房套内使用面积 ≥ 35㎡）+ AREA-008（≥ 9㎡）
    room_pts = [(22000, 2500), (29000, 2500), (29000, 7500), (22000, 7500)]
    msp.add_lwpolyline(room_pts, close=True, dxfattribs={"layer": "ACCESSIBLE_ROOM"})
    lbl = msp.add_text("无障碍房间", height=300, dxfattribs={"layer": "TEXT"})
    lbl.dxf.insert = (23000, 7800)

    # ── Row 4：Phase 5 新增实体 ──────────────────────────────────────
    # 1. LANDING → landing（休息平台 LWPOLYLINE，深度 1500mm）
    #    用于激活 ACCESS-013（休息平台深度 ≥ 1.5m）
    land_pts = [(6000, 6500), (7500, 6500), (7500, 8000), (6000, 8000)]
    msp.add_lwpolyline(land_pts, close=True, dxfattribs={"layer": "LANDING"})
    lbl = msp.add_text("休息平台", height=300, dxfattribs={"layer": "TEXT"})
    lbl.dxf.insert = (6300, 8200)

    # 2. CURB_RAMP → curb_ramp（缘石坡道 LWPOLYLINE，宽度 1800mm）
    #    用于激活 ACCESS-018（缘石坡道宽度 ≥ 1.2m）
    curb_pts = [(8000, 6500), (13000, 6500), (13000, 8300), (8000, 8300)]
    msp.add_lwpolyline(curb_pts, close=True, dxfattribs={"layer": "CURB_RAMP"})
    lbl = msp.add_text("缘石坡道", height=300, dxfattribs={"layer": "TEXT"})
    lbl.dxf.insert = (9500, 8500)

    # 3. ACCESSIBLE_SIGN → accessible_sign（CIRCLE r=100mm 标志符号）
    #    用于激活 EXIST-029（应设无障碍标识）
    msp.add_circle(center=(10000, 9000), radius=100, dxfattribs={"layer": "ACCESSIBLE_SIGN"})
    lbl = msp.add_text("无障碍标志", height=250, dxfattribs={"layer": "TEXT"})
    lbl.dxf.insert = (9800, 9300)

    # ── Row 5：Phase 7 新增实体 ──────────────────────────────────────
    # 1. STAIRCASE → staircase（LWPOLYLINE 楼梯，宽 1500mm × 深 3000mm）
    #    用于激活 ACCESS-014（踏步宽≥0.28m）、ACCESS-015（踏步高≤0.17m），
    #    并为 ACCESS-005 prerequisite_types=["ramp","step"] 补充 step 实体。
    stair_pts = [(14000, 6500), (15500, 6500), (15500, 9500), (14000, 9500)]
    msp.add_lwpolyline(stair_pts, close=True, dxfattribs={"layer": "STAIRCASE"})
    lbl = msp.add_text("楼梯间", height=300, dxfattribs={"layer": "TEXT"})
    lbl.dxf.insert = (14200, 9700)

    # 2. HOTEL_ROOM → hotel_room（LWPOLYLINE 闭合集，面积 30×30m ≥ 9㎡）
    #    用于激活 ACCESS-016（无障碍客房数量判定）
    hotel_pts = [(16000, 6500), (19000, 6500), (19000, 9500), (16000, 9500)]
    msp.add_lwpolyline(hotel_pts, close=True, dxfattribs={"layer": "HOTEL_ROOM"})
    lbl = msp.add_text("酒店客房", height=300, dxfattribs={"layer": "TEXT"})
    lbl.dxf.insert = (17000, 9700)

    # ── Row 6：Phase 10 新增实体 ─────────────────────────────────────
    # 1. STEP → type=step（CIRCLE r=150mm 代表台阶立面，共 6 个）
    #    用于激活 ACCESS-005 prerequisite_types=["ramp","step"] 中的 step 部分，
    #    使 ACCESS-005 从 blocked 变为 pass_on_applicable。
    for i in range(6):
        cx = 20500 + i * 350
        msp.add_circle(center=(cx, 7800), radius=150, dxfattribs={"layer": "STEP"})
    lbl = msp.add_text("台阶", height=300, dxfattribs={"layer": "TEXT"})
    lbl.dxf.insert = (20300, 8000)

    # 2. AUDITORIUM → type=auditorium（LWPOLYLINE 闭合集，面积≥9㎡）
    #    用于激活 ACCESS-017（无障碍观众席数量判定）
    audit_pts = [(20500, 2000), (24500, 2000), (24500, 5500), (20500, 5500)]
    msp.add_lwpolyline(audit_pts, close=True, dxfattribs={"layer": "AUDITORIUM"})
    lbl = msp.add_text("观众厅", height=300, dxfattribs={"layer": "TEXT"})
    lbl.dxf.insert = (22000, 5700)

    # ── Row 6b：Phase 57 新增实体 ───────────────────────────────────────
    # NATURAL_VENT → type=natural_vent（CIRCLE r=300mm，面积约 0.28㎡）
    # 用于激活 AREA-011 / AREA-017（自然排烟窗面积比 ≥ 2% 地面面积）生产路径
    # 放置于 AUDITORIUM 北侧紧邻位置，注入 area_ratio_m2=0.02（=2% PASS）
    msp.add_circle(center=(22500, 1200), radius=300, dxfattribs={"layer": "NATURAL_VENT"})
    lbl_vent = msp.add_text("自然排烟窗", height=250, dxfattribs={"layer": "TEXT"})
    lbl_vent.dxf.insert = (22300, 1600)

    # ── Row 7：Phase 13 新增实体 ─────────────────────────────────────
    # 消防控制室 → control_room（CONTROL_ROOM 层 LWPOLYLINE，面积 < 30㎡ → FAIL）
    # 用于激活 AREA-004（消防控制室面积 ≥ 30㎡，GB50016-8.1.7）生产路径
    # 放置于图纸右侧孤立区域，不与现有 room 共享墙线，避免干扰 EVAC 拓扑分析
    ctrl_pts = [(60000, 6000), (65000, 6000), (65000, 9000), (60000, 9000)]
    msp.add_lwpolyline(ctrl_pts, close=True, dxfattribs={"layer": "CONTROL_ROOM"})
    lbl = msp.add_text("消防控制室", height=300, dxfattribs={"layer": "TEXT"})
    lbl.dxf.insert = (61500, 9300)

    # ── Row 7b：Phase 56 新增实体 ───────────────────────────────────────
    # 柴油发电机房 → generator_room（GENERATOR_ROOM 层 LWPOLYLINE，面积 300㎡ ≤ 400㎡ → PASS）
    # 用于激活 AREA-005（柴油发电机房面积不应大于400㎡，GB50016-5.4.1）生产路径
    # 放置于图纸右侧孤立区域（CONTROL_ROOM 下方），不与现有 room 共享墙线
    gen_pts = [(60000, 14000), (65000, 14000), (65000, 17000), (60000, 17000)]
    msp.add_lwpolyline(gen_pts, close=True, dxfattribs={"layer": "GENERATOR_ROOM"})
    lbl_gen = msp.add_text("发电机房", height=300, dxfattribs={"layer": "TEXT"})
    lbl_gen.dxf.insert = (61500, 17500)

    # ── Row 7c：Phase 59 新增实体 ───────────────────────────────────────
    # WATER_TANK → type=water_tank（LWPOLYLINE 矩形 15m×7.5m，area=112.5㎡）
    # effective_volume_m3 = area × 1.5 ≈ 168.75m³ ≥ 100 → PASS（DIM-109）
    wt_pts = [(60000, 18500), (75000, 18500), (75000, 26000), (60000, 26000)]
    msp.add_lwpolyline(wt_pts, close=True, dxfattribs={"layer": "WATER_TANK"})
    lbl_wt = msp.add_text("消防水池", height=300, dxfattribs={"layer": "TEXT"})
    lbl_wt.dxf.insert = (62000, 26300)

    # ── Row 7d：Phase 60 新增实体 ───────────────────────────────────────
    # WALL_INSUL → type=wall_insul（LWPOLYLINE 5m×2m，thermal_bridge+thickness注入）
    # THERM-008（外墙保温层厚度≥50mm，GB50176-4.3.1）target_entities={insulation,exterior_wall}
    # _inject_phase60_attrs 注入 thickness_m=0.08 → handler ×1000=80mm ≥ 50 → PASS
    insul_pts = [(60000, 27000), (65000, 27000), (65000, 29000), (60000, 29000)]
    msp.add_lwpolyline(insul_pts, close=True, dxfattribs={"layer": "WALL_INSUL"})
    lbl_in = msp.add_text("外墙保温层", height=250, dxfattribs={"layer": "TEXT"})
    lbl_in.dxf.insert = (60500, 29300)

    # WINDOW_INSUL → type=window_insul（LWPOLYLINE 2m×1m，Phase 61 THERM-010 测试实体）
    # THERM-010（外窗保温层厚度≥30mm，GB55015-3.2.2）target_entities={insulation,window}
    # _inject_phase61_attrs 注入 thickness_m=0.04 → handler ×1000=40mm ≥ 30 → PASS
    win_insul_pts = [(66000, 27000), (68000, 27000), (68000, 28000), (66000, 28000)]
    msp.add_lwpolyline(win_insul_pts, close=True, dxfattribs={"layer": "WINDOW_INSUL"})
    lbl_win = msp.add_text("外窗保温层", height=250, dxfattribs={"layer": "TEXT"})
    lbl_win.dxf.insert = (66200, 28300)

    # OBSTACLE → type=obstacle（ACCESS-012 target：盲道与障碍物距离 ≥ 0.25m）
    # 用方形线框表示障碍区域，放置在 TACTILE_GUIDE 旁
    obst_pts = [(32000, 2200), (32800, 2200), (32800, 2500), (32000, 2500)]
    msp.add_lwpolyline(obst_pts, close=True, dxfattribs={"layer": "OBSTACLE"})
    lbl = msp.add_text("障碍物", height=250, dxfattribs={"layer": "TEXT"})
    lbl.dxf.insert = (32100, 2550)

    # ── Row 8：Phase 13 新增消防实体 ─────────────────────────────────
    # 1. SMOKE_SENSOR → smoke_sensor（EXIST-100：感烟探测器设置判定）
    #    CIRCLE r=100mm 作为探测器符号，位于无障碍卫生间附近
    msp.add_circle(center=(4500, 6750), radius=100, dxfattribs={"layer": "SMOKE_SENSOR"})
    lbl = msp.add_text("烟感", height=250, dxfattribs={"layer": "TEXT"})
    lbl.dxf.insert = (4500, 7000)

    # 2. LIGHT_ALARM → light_alarm（EXIST-103：声光报警器设置判定）
    #    CIRCLE r=100mm 作为报警器符号，位于坡道出口附近
    msp.add_circle(center=(31500, 3000), radius=100, dxfattribs={"layer": "LIGHT_ALARM"})
    lbl = msp.add_text("声光报警", height=250, dxfattribs={"layer": "TEXT"})
    lbl.dxf.insert = (31300, 3200)

    # ── 参考背景墙体（WALL 层，模拟真实场景不引入误报）────────────
    wall_pts = [
        (0, 0), (35000, 0), (35000, 10500), (0, 10500), (0, 0),
    ]
    msp.add_lwpolyline(wall_pts, close=True, dxfattribs={"layer": "WALL"})

    # ── Row 9：Phase 15 P-A 扩展实体 ───────────────────────────────────
    # 1. EXIT_SIGN → exit_sign（EXIST-004：安全出口标识设置判定）
    msp.add_circle(center=(29500, 5500), radius=80, dxfattribs={"layer": "EXIT_SIGN"})
    lbl = msp.add_text("安全出口", height=200, dxfattribs={"layer": "TEXT"})
    lbl.dxf.insert = (29300, 5800)

    # 2. CORRIDOR → corridor（EXIST-056/075：疏散走道；EXIST-010：广播设备）
    msp.add_line((3000, 4500), (12000, 4500), dxfattribs={"layer": "CORRIDOR"})
    lbl = msp.add_text("疏散走廊", height=250, dxfattribs={"layer": "TEXT"})
    lbl.dxf.insert = (5000, 4800)

    # ── Row 10：Phase 16 P-A 消防系统实体 ─────────────────────────────
    # 1. FIRE_ALARM_PANEL → fire_alarm（EXIST-006：火灾自动报警系统判定）
    msp.add_circle(center=(16000, 9500), radius=120, dxfattribs={"layer": "FIRE_ALARM_PANEL"})
    lbl = msp.add_text("火灾报警主机", height=200, dxfattribs={"layer": "TEXT"})
    lbl.dxf.insert = (15700, 9800)

    # 2. SPRINKLER_SYSTEM → sprinkler_system（EXIST-005：自动灭火系统判定）
    msp.add_line((5000, 8500), (20000, 8500), dxfattribs={"layer": "SPRINKLER_SYSTEM"})
    lbl = msp.add_text("喷淋主管", height=200, dxfattribs={"layer": "TEXT"})
    lbl.dxf.insert = (9000, 8800)

    # ── Row 11：Phase 17 P-A 应急广播 + 应急照明 ────────────────────
    # 1. SPEAKER → emergency_broadcast（EXIST-010：应急广播系统判定）
    #    CIRCLE r=80mm 作为扬声器符号
    msp.add_circle(center=(20000, 5000), radius=80, dxfattribs={"layer": "SPEAKER"})
    lbl = msp.add_text("扬声器", height=200, dxfattribs={"layer": "TEXT"})
    lbl.dxf.insert = (19700, 5300)

    # 2. EMERGENCY_LIGHT → emergency_light（EXIST-011：应急照明设置判定）
    #    CIRCLE r=80mm 作为应急灯符号
    msp.add_circle(center=(22000, 5000), radius=80, dxfattribs={"layer": "EMERGENCY_LIGHT"})
    lbl = msp.add_text("应急照明", height=200, dxfattribs={"layer": "TEXT"})
    lbl.dxf.insert = (21700, 5300)

    # ── Row 12：Phase 18 Door/Exit 领域 ───────────────────────────────
    # 1. EXIT_DOOR → exit_door（DIM-006/DIM-021/EXIST-021 target；明确疏散语义）
    msp.add_circle(center=(29500, 3500), radius=100, dxfattribs={"layer": "EXIT_DOOR"})
    lbl = msp.add_text("疏散出口", height=200, dxfattribs={"layer": "TEXT"})
    lbl.dxf.insert = (29200, 3800)

    # 2. DOOR（背景门，无 is_evacuation_door → DIM-021/022 必须跳过）
    msp.add_circle(center=(5000, 3500), radius=100, dxfattribs={"layer": "DOOR"})
    lbl = msp.add_text("普通门", height=200, dxfattribs={"layer": "TEXT"})
    lbl.dxf.insert = (4700, 3800)

    # ── Row 12b：Phase 58 新增实体 ───────────────────────────────────────
    # DOOR_EXIT_DIM → type=exit_door（LWPOLYLINE 矩形 1600×1600mm，双边均 ≥ 1100mm）
    # 用于激活 DIM-021（首层外门≥1.1m）生产路径；不设置 crowded_place 以避免触发
    # DIM-022 的互斥守卫（assembly=TRUE 时 DIM-021 直接跳过）
    dim_pts = [(30500, 3000), (32100, 3000), (32100, 4600), (30500, 4600)]
    msp.add_lwpolyline(dim_pts, close=True, dxfattribs={"layer": "DOOR_EXIT_DIM"})
    lbl_dim = msp.add_text("疏散门宽检测", height=200, dxfattribs={"layer": "TEXT"})
    lbl_dim.dxf.insert = (30800, 4800)

    # DOOR_EXIT_ASVL → type=exit_door（同样 1600×1600mm，另加 crowded_place）
    # 用于激活 DIM-022（人员密集场所疏散门≥1.4m）生产路径
    asvl_pts = [(33200, 3000), (34800, 3000), (34800, 4600), (33200, 4600)]
    msp.add_lwpolyline(asvl_pts, close=True, dxfattribs={"layer": "DOOR_EXIT_ASVL"})
    lbl_asvl = msp.add_text("人员密集出口检测", height=200, dxfattribs={"layer": "TEXT"})
    lbl_asvl.dxf.insert = (33500, 4800)

    # ── Row 13：Phase 19 ATTR 选型规则突破 ────────────────────────────
    # 1. FIRE_DOOR → fire_door（ATTR-001/005 target：防火门等级判定）
    msp.add_circle(center=(10000, 2000), radius=90, dxfattribs={"layer": "FIRE_DOOR"})
    lbl = msp.add_text("乙级防火门", height=180, dxfattribs={"layer": "TEXT"})
    lbl.dxf.insert = (9700, 2300)

    # 2. FIRE_WINDOW → fire_window（ATTR-003/013 target：防火窗等级判定）
    msp.add_circle(center=(15000, 2000), radius=90, dxfattribs={"layer": "FIRE_WINDOW"})
    lbl = msp.add_text("防火窗", height=180, dxfattribs={"layer": "TEXT"})
    lbl.dxf.insert = (14700, 2300)

    # ── Row 14：Phase 27 HVAC EXIST + ATTR 生产路径注入 ─────────────────
    # 1. SMOKE_EXHAUST → smoke_exhaust（EXIST-015 target，排烟设备）
    msp.add_circle(center=(25000, 2000), radius=100, dxfattribs={"layer": "SMOKE_EXHAUST"})
    lbl = msp.add_text("排烟设备", height=200, dxfattribs={"layer": "TEXT"})
    lbl.dxf.insert = (24700, 2300)

    # 2. FAN → fan（EXIST-015 target，风机/排烟风机）
    msp.add_circle(center=(28000, 2000), radius=100, dxfattribs={"layer": "FAN"})
    lbl = msp.add_text("排烟风机", height=200, dxfattribs={"layer": "TEXT"})
    lbl.dxf.insert = (27700, 2300)

    # 3. FIRE_WALL → fire_wall（ATTR-004 target，防火墙耐火极限）
    # LWPOLYLINE 闭合多边形模拟防火墙截面，area_m2 由几何自动推算
    fw_pts = [(5000, 1000), (6000, 1000), (6000, 2500), (5000, 2500), (5000, 1000)]
    msp.add_lwpolyline(fw_pts, close=True, dxfattribs={"layer": "FIRE_WALL"})
    lbl = msp.add_text("防火墙", height=200, dxfattribs={"layer": "TEXT"})
    lbl.dxf.insert = (4800, 2800)

    # ── Row 15：Phase 28 ATTR 剩余属性生产路径补充 ────────────────────────
    # 新增实体类型，配合 main.py Step 1.8e _inject_phase28_attrs 注入属性
    # 1. FLOOR_SLAB → floor_slab（ATTR-006 target）
    fs_pts = [(8000, 1000), (9500, 1000), (9500, 2500), (8000, 2500), (8000, 1000)]
    msp.add_lwpolyline(fs_pts, close=True, dxfattribs={"layer": "FLOOR_SLAB"})
    lbl = msp.add_text("楼板", height=180, dxfattribs={"layer": "TEXT"})
    lbl.dxf.insert = (7800, 2800)

    # 2. CURTAIN_WALL → curtain_wall（ATTR-007 target）
    cw_pts = [(11000, 1000), (12500, 1000), (12500, 2500), (11000, 2500), (11000, 1000)]
    msp.add_lwpolyline(cw_pts, close=True, dxfattribs={"layer": "CURTAIN_WALL"})
    lbl = msp.add_text("幕墙", height=180, dxfattribs={"layer": "TEXT"})
    lbl.dxf.insert = (10800, 2800)

    # ── Row 16：Phase 29 ATTR 生产路径补充 ────────────────────────────────
    # 新增实体类型，配合 main.py Step 1.8f _inject_phase29_attrs 注入属性
    # 1. EXTERIOR_WALL → exterior_wall（ATTR-015 target：外墙保温材料防火等级）
    ew_pts = [(14000, 1000), (16000, 1000), (16000, 1500), (14000, 1500), (14000, 1000)]
    msp.add_lwpolyline(ew_pts, close=True, dxfattribs={"layer": "EXTERIOR_WALL"})
    lbl = msp.add_text("外墙", height=180, dxfattribs={"layer": "TEXT"})
    lbl.dxf.insert = (13800, 1700)

    # ── Row 17：Phase 30 ATTR 生产路径补充 ────────────────────────────────
    # 新增实体类型，配合 main.py Step 1.8g _inject_phase30_attrs 注入属性
    # 1. ANTECHAMBER → antechamber（ATTR-010 target：前室面积 ≥ 4.5㎡）
    ac_pts = [(8000, 4500), (11000, 4500), (11000, 6500), (8000, 6500), (8000, 4500)]
    msp.add_lwpolyline(ac_pts, close=True, dxfattribs={"layer": "ANTECHAMBER"})
    ac_lbl = msp.add_text("前室", height=180, dxfattribs={"layer": "TEXT"})
    ac_lbl.dxf.insert = (7800, 6700)

    # ── Row 18：Phase 31 ATTR 生产路径补充 ────────────────────────────────
    # 新增实体类型，配合 main.py Step 1.8h _inject_phase31_attrs 注入属性
    # 1. WALL_INSULATION → wall_insulation（ATTR-011 target：保温材料燃烧性能 ≥ 1.0级）
    wi_pts = [(22000, 4500), (25000, 4500), (25000, 5500), (22000, 5500), (22000, 4500)]
    msp.add_lwpolyline(wi_pts, close=True, dxfattribs={"layer": "WALL_INSULATION"})
    wi_lbl = msp.add_text("外墙保温层", height=180, dxfattribs={"layer": "TEXT"})
    wi_lbl.dxf.insert = (21800, 5700)

    # ── Row 19：Phase 32 DIM-032 生产路径突破 ─────────────────────────────
    # 新增 RESCUE_WINDOW 实体，激活 semantic_unmapped DIM-032 / DIM-114 执行链
    # 消防消防救援窗 LWPOLYLINE 2.0m×2.0m，配合 main.py Step 1.8i 注入 width=1500(mm)
    rw_pts = [(500, 4500), (2500, 4500), (2500, 6500), (500, 6500), (500, 4500)]
    msp.add_lwpolyline(rw_pts, close=True, dxfattribs={"layer": "RESCUE_WINDOW"})
    rw_lbl = msp.add_text("消防救援窗", height=180, dxfattribs={"layer": "TEXT"})
    rw_lbl.dxf.insert = (300, 6700)

    doc.saveas(str(path))
    sz = path.stat().st_size
    print(f"OK: {path.name} ({sz} bytes, 42 种实体图层)")


if __name__ == "__main__":
    _make_synth_a11y(OUT_DIR / "synth_a11y_floorplan.dxf")
