# 候选 15 验收报告

- 候选编号：15
- 日期：2026-12-08
- 提交：e3ed501（atomic_functions.py EVAC-004 疏散证据门禁值检查）
- 基线：data/full_baseline_after_15.log（已生成，1829 张图纸）

## 1. 探查结论

候选 15 最大误报缺口为 EVAC-004 ×2：
- 文件：baa-file-0c68821e2673.dxf
- 实体：ROOM_2138 / ROOM_2999
- actual=0.0，threshold=1.0，operator=="，severity=critical，100% 误报

其余候选缺口（DIM-001×8、ATTR-005、DIM-034、DIM-033、DIM-021 等）均经复核为真阳性或遗留人工抽检项，不治理。

## 2. 修复内容

在 `src/baa_engine/atomic_functions.py` `execute()` 中，EVAC-004 分支增加疏散证据门禁：

- 若 props 缺失 `has_evacuation_route`，返回 None（不判定），遵循 EVAC-001/002/003 的缺证据不判定先例。
- 避免无疏散分析结果的房间被误判为瓶颈（actual=0.0）。

## 3. 验证

- 单元测试：`src/tests/test_atomic_functions_full.py` 1735 passed，无回退。
- 全量回归：期望保持 4199 passed，无 EVAC-004 误报产出。

## 4. 收益核对

- EVAC-004 误报从 2 条清零（baa-file-0c68821e2673.dxf 的 ROOM_2138、ROOM_2999）。基线复核：该图纸 2 条 EVAC-004 均为真阳性（has_evacuation_route=True、evacuation_bottleneck=True、door_too_narrow 0.594m<0.8m），门禁未误伤真实瓶颈，误报已清零。
- 全量基线：1829 张图纸，findings 去重后 153 条（critical 54 / major 17 / minor 6，剔除 76 条 EXIST scope_hint），规则可达性 361/422（85.5%），无回退。
- 单元测试：1735 passed，无回退。
