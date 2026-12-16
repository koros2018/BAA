"""
审查模块 — Review Routes
"""

from fastapi import Depends, HTTPException, Query, File, UploadFile, Request, Response
import logging

_logger = logging.getLogger(__name__)
from enum import Enum

from . import (
    _get_dp,
    _get_sa,
    _get_fr,
    _get_sr,
    _get_aa,
    _get_pool,
    _get_rq,
    _get_pc,
    _get_rc,
    _get_rc_max,
    make_cache_key,
    router,
)
from . import (
    verify_api_key,
    require_scope,
    SUPPORTED_FORMATS,
    MAX_FILE_SIZE,
    MAX_FILE_SIZE_MB,
    generate_file_id,
    store_file,
    get_file_path,
    MODELS_DIR,
)
import os

# A 类止血：非平面图幅把仅平面适用的疏散规则标为 not_applicable
from src.baa_engine.review_scope import (
    filter_plan_only_func_ids,
    not_applicable_func_ids,
)
# P5-1: unsupported_2d 规则从执行链与分母中一并剔除，不再计入任何覆盖指标
from src.baa_engine.atomic import UNSUPPORTED_2D_REASONS as _UNSUPPORTED_2D

# P78: 共享辅助函数从 _shared.py 导入
from ._shared import (
    ConfidenceTier,
    _confidence_tier,
    _classify_priority,
    _derive_compliance_path,
    _dedupe_lobby_area_findings,
    _prereq_types_present,
    _build_structured_summary,
    COMPLIANCE_GUIDE,
    THERMAL_MATERIALS,
    THERMAL_THRESHOLDS,
    HI,
    HO,
)
from datetime import datetime, timedelta
from typing import Optional, List, Dict
from ...baa_engine.evac_width import WidthContext
import uuid
import time
import asyncio
import json
import hashlib
from collections import Counter

# ── P121 Phase 3: 大文件超时体验优化 ──────────────────────────


def _partial_result(review_state: dict, timeout_seconds: int) -> dict:
    """
    审查超时时，返回已完成的中间结果。

    审查链路分四阶段：解析 → 语义分析 → 原子函数 → 修正建议。
    各阶段可能耗时不均，超时后应返回最近完成的阶段成果，
    让前端展示"审查进行到 X%"而非空白页面。

    Returns:
        partial=True 的响应，包含解析统计 + 已完成的原子函数结果。
    """
    return {
        "status": "partial",
        "error_code": "TIMEOUT",
        "message": (
            f"审查超时（{timeout_seconds}秒），返回已完成的中间结果。"
            "建议：调大 timeout_seconds 参数，或拆分大图纸后重新审查。"
        ),
        "partial": True,
        "timeout_seconds": timeout_seconds,
        "progress": review_state.get("progress", "parsing"),
        "file_id": review_state.get("file_id", ""),
        "parse_result": {
            "file_id": review_state.get("file_id", ""),
            "entity_count": review_state.get("entity_count", 0),
            "primitive_count": review_state.get("primitive_count", 0),
            "drawing_type": review_state.get("drawing_type", {}),
            "sheet_type": review_state.get("sheet_type", {}),
            "file_size_mb": review_state.get("file_size_mb", 0),
        },
        "completed_functions": review_state.get("completed_functions", 0),
        "details": review_state.get("partial_details", []),
        "elapsed_ms": int(review_state.get("elapsed_ms", 0)),
        "queue_info": review_state.get("queue_info", {}),
    }


def _review_timeout_decorator(timeout_seconds: int):
    """
    为审查异步函数增加超时控制。

    超时后会话不会崩溃，而是返回 partial=True 的中间结果。
    前端据此展示"已解析 X 个实体，审查进行到 Y%"。
    """

    def decorator(coro_func):
        async def wrapper(*args, **kwargs):
            task = asyncio.current_task()
            # asyncio.wait_for 的 timeout 必须略大于超时时间，
            # 给内部清理留出余量（否则 raise 时 review_state 可能未更新）。
            try:
                return await asyncio.wait_for(coro_func(*args, **kwargs), timeout=timeout_seconds)
            except asyncio.TimeoutError:
                # 取消正在运行的子任务，避免后台无限占用资源
                if task is not None:
                    _logger.warning(
                        f"[P121] Timeout after {timeout_seconds}s, cancelling remaining tasks"
                    )
                return _partial_result(task.review_state if task else {}, timeout_seconds)

        return wrapper

    return decorator


def _review_result_from_state(state: dict) -> dict:
    """从中间状态构造 partial 结果（同步版本，供 timeout_decorator 调用）。"""
    return _partial_result(state, state.get("timeout_seconds", 120))


# ── End P121 Phase 3 helpers ──────────────────────────────────


def _build_structured_summary(details: list[dict]) -> dict:
    """P62: 从 details 生成结构化摘要。

    返回:
    - top_violations: TOP-5 违规，按优先级 + 置信度排序
    - priority_distribution: P0/P1/P2 计数
    - category_distribution: 按 category 分组
    - compliance_actions: 整改路径指引（按优先级聚合）
    """
    if not details:
        return {
            "top_violations": [],
            "priority_distribution": {"P0": 0, "P1": 0, "P2": 0},
            "category_distribution": {},
            "compliance_actions": [],
        }

    annotated = []
    for d in details:
        annotated.append(
            {
                **d,
                "priority": _classify_priority(d),
                "compliance_path": _derive_compliance_path(d),
            }
        )

    priority_order = {"P0": 0, "P1": 1, "P2": 2}
    annotated.sort(
        key=lambda x: (priority_order.get(x["priority"], 9), -(x.get("confidence", 0.5)))
    )

    top_violations = annotated[:5]
    top_violations_out = []
    for i, v in enumerate(top_violations, 1):
        top_violations_out.append(
            {
                "rank": i,
                "priority": v["priority"],
                "severity": v.get("severity", "minor"),
                "confidence": v.get("confidence", 0.5),
                "confidence_tier": v.get("confidence_tier", ""),
                "clause_id": v.get("clause_id", ""),
                "clause_title": v.get("clause_title", ""),
                "func_id": v.get("func_id", ""),
                "explanation": v.get("explanation", ""),
                "compliance_path": v["compliance_path"],
            }
        )

    priority_distribution = {"P0": 0, "P1": 0, "P2": 0}
    for a in annotated:
        p = a["priority"]
        priority_distribution[p] = priority_distribution.get(p, 0) + 1

    category_distribution = {}
    for a in annotated:
        cat = a.get("category", "other")
        if cat not in category_distribution:
            category_distribution[cat] = {"count": 0, "P0": 0, "P1": 0, "P2": 0}
        category_distribution[cat]["count"] += 1
        category_distribution[cat][a["priority"]] += 1

    compliance_actions = []
    for p_label in ("P0", "P1", "P2"):
        matched = [a for a in annotated if a["priority"] == p_label]
        if not matched:
            continue
        paths = set(a["compliance_path"] for a in matched)
        compliance_actions.append(
            {
                "priority": p_label,
                "priority_label": {"P0": "立即整改", "P1": "尽快整改", "P2": "计划优化"}[p_label],
                "count": len(matched),
                "description": COMPLIANCE_GUIDE.get(
                    matched[0].get("severity", "minor"), "参照规范整改"
                ),
                "action_paths": list(paths),
            }
        )

    return {
        "top_violations": top_violations_out,
        "priority_distribution": priority_distribution,
        "category_distribution": category_distribution,
        "compliance_actions": compliance_actions,
    }


# ── End P62 ────────────────────────────────────────────────


def _is_prereq_missing(func, entity_types, entities=None) -> bool:
    """条件规则的前置实体类型在本图完全缺失 → 该图不适用。

    T1 原为 EXIST 条件规则专用；候选 9（2026-12-14）扩展到 COUNT 类：
    COUNT-013/015/017 加 prerequisite_types（车库/楼梯/防火分区场景实体），
    无场景实体的图纸不适用（剔除假适用分母）。执行侧（作用域聚合前）会跳过
    这类规则，但旧 applicable 口径仍把它们计入分母，造成可达率被结构性低估。

    候选 12（2026-12-16）：疏散门前置（exit_door/evacuation_door）在真实
    图纸中类型从不产出（分类器把疏散门归类为普通 door），由 Step 5.7 的
    is_evacuation_door 属性证据兜底——与执行侧守卫口径一致。
    """
    prereqs = set(getattr(func, "prerequisite_types", []) or [])
    if not prereqs:
        return False
    return not _prereq_types_present(prereqs, entity_types, entities)


def _build_scope_hint_detail(func, agg: dict) -> dict:
    """T1: EXIST 规则的区域级提示（partial 聚合）→ low 级 detail。

    语义：目标类型在全图存在，但部分作用域未检出（分布不均），
    不是确证违规。以 severity=low + 「区域级提示」文案前缀与 critical/missing
    区分，且不参与评分扣分（见评分处剔除 low）。
    """
    total = len(agg.get("scope_results") or [])
    missing = len(agg.get("missing_scopes") or [])
    return {
        "entity_id": "",
        "entity_type": "missing",
        "clause_id": func.clause_id,
        "clause_title": func.name,
        "func_id": func.func_id,
        "result": "FAIL",
        "extracted_value": float(total - missing),
        "required_value": float(total),
        "difference": float(-missing),
        "explanation": (
            f"区域级提示：目标类型在全图存在，但 {missing}/{total} 个作用域未检出；"
            "分布不均，非确证违规"
        )[:160],
        "severity": "low",
        "confidence": 0.5,
        "confidence_tier": _confidence_tier(0.5),
    }


def _rule_runner(entities, func_ids, resolve_threshold, evaluate_func, pre_execute=None):
    """核心实体处理循环：执行非全局函数 + 构建 findings。

    由三个 _do_clustering 变体共用，消除重复代码。
    全局函数处理 + 缺失检查由各调用方在调用后执行。

    pre_execute(func, entity): 在 execute_chained 之前调用，可用于修改 func.threshold 等。
    evaluate_func(e, r, func): 处理每个函数的执行结果。
    """
    clause_results = Counter()
    details = []
    _strict_threshold_cache: dict = {}

    def get_threshold(clause_id):
        cached = _strict_threshold_cache.get(clause_id)
        if cached is not None:
            return cached
        val, unit, op = resolve_threshold(clause_id)
        _strict_threshold_cache[clause_id] = (val, unit, op)
        return val, unit, op

    for e in entities:
        # pre_execute 钩子：允许调用方在执行前修改 func（如应用阈值覆盖）
        if pre_execute is not None:
            for fid in func_ids:
                func = _get_fr().get(fid)
                if func is not None:
                    pre_execute(func, e)
        chained_results = _get_fr().execute_chained(func_ids, e)
        for fid, r in chained_results.items():
            func = _get_fr().get(fid)
            if func is None:
                continue
            get_threshold(func.clause_id)
            if r is None:
                continue
            evaluate_func(e, r, func)

    return clause_results, details


@router.post("/review")  # function call
async def review(  # code
    request: Request,
    file: UploadFile = File(...),  # function call
    full: bool = Query(False, description="返回完整图元列表"),  # function call
    building_type: str = Query(
        "civil", description="建筑类型: civil(民用) / industrial(工业)"
    ),  # function call
    building_types: Optional[List[str]] = Query(
        None, description="多建筑类型列表（混合建筑场景）"
    ),  # function call
    standard: str = Query(
        "GB 50016-2014", description="规范标准: GB 50016-2014 / NFPA 101-2021 / NFPA 5000-2021"
    ),  # function call
    webhook_url: Optional[str] = Query(
        None, description="P71: 审查完成后 POST 到此 URL"
    ),  # function call
    webhook_type: str = Query(
        "generic", description="P71: generic | feishu | dingtalk"
    ),  # function call
    timeout_seconds: int = Query(
        120,
        ge=10,
        le=600,
        description="P121 Phase 3: 审查超时阈值(秒)，超过返回已完成的部分结果",
    ),  # function call
    api_key: str = Depends(require_scope("review:write")),  # T-C4 细粒度授权
):  # code
    """图纸合规审查（免费试用）

    对上传的 DWG/DXF 图纸进行完整合规审查，返回：
    - 审查摘要（实体统计、检查项数、违规分布）
    - 违规详情（每条违规的 clause_id、提取值、要求值、差值）
    - 修正建议（基于 correction_engine 生成）

    支持多标准：
    - GB 50016-2014（中国建筑防火规范，默认）
    - NFPA 101-2021（美国生命安全规范）
    - NFPA 5000-2021（美国建筑规范）

    与 /deconstruct 的区别：
    - /deconstruct 侧重"拆解"，输出结构化实体数据
    - /review 侧重"审查"，输出合规报告和修正建议
    """
    # ── 检查文件格式 ────────────────────────────────────────
    filename = file.filename or "unknown"  # assignment
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""  # function call

    if ext not in SUPPORTED_FORMATS:  # check: membership test
        raise HTTPException(  # 抛出异常
            status_code=400,  # assignment
            detail={  # assignment
                "status": "error",  # 字段
                "error_code": "UNSUPPORTED_FORMAT",  # 字段
                "message": f"不支持的文件格式: {ext}",  # 字段
            },  # code
        )  # code

    # ── 检查文件大小 ────────────────────────────────────────
    content = await file.read()  # function call
    if len(content) > MAX_FILE_SIZE:  # check: numeric comparison
        raise HTTPException(  # 抛出异常
            status_code=400,  # assignment
            detail={  # assignment
                "status": "error",  # 字段
                "error_code": "FILE_TOO_LARGE",  # 字段
                "message": f"文件过大（{len(content)/1024/1024:.1f}MB），最大{MAX_FILE_SIZE_MB}MB",  # 字段
            },  # code
        )  # code

    # ── 存储文件到磁盘 ──────────────────────────────────────
    file_id = generate_file_id()  # function call
    file_path = store_file(content, file_id, ext)  # function call

    # ── 缓存检查：相同文件内容+参数秒级返回 ──────────────────
    file_hash = hashlib.sha256(content).hexdigest()[:32]  # function call
    cache_key = make_cache_key(file_hash, standard, building_type)  # function call
    # 先查内存缓存（最快）
    cached = _get_rc().get(cache_key)  # function call
    if cached is not None:  # check: value is not None
        cached["file_id"] = file_id  # assignment
        return cached  # return
    # 再查持久化缓存（服务重启后恢复）
    persistent = _get_pc().get(cache_key, "review_result")  # function call
    if persistent is not None:  # check: value is not None
        _get_rc()[cache_key] = persistent  # assignment
        persistent["file_id"] = file_id  # assignment
        return persistent  # return

    start = time.time()  # get current time
    loop = asyncio.get_event_loop()  # function call

    # ── P121 Phase 3: 超时中间状态 — 各阶段更新 review_state ──
    review_state = {
        "timeout_seconds": timeout_seconds,
        "file_id": file_id,
        "progress": "parsing",
        "entity_count": 0,
        "primitive_count": 0,
        "drawing_type": {},
        "sheet_type": {},
        "file_size_mb": round(len(content) / 1024 / 1024, 2),
        "completed_functions": 0,
        "partial_details": [],
        "elapsed_ms": 0,
        "queue_info": {},
    }

    async def _check_timeout():
        """检查是否已超时。超时返回 partial 结果。"""
        elapsed_s = time.time() - start
        if elapsed_s >= timeout_seconds:
            review_state["elapsed_ms"] = int(elapsed_s * 1000)
            _get_rq().complete(task_id, f"超时({timeout_seconds}s)，返回中间结果")
            return _partial_result(review_state, timeout_seconds)
        return None

    # 并发控制：审查任务队列排队
    task_obj, task_id, queue_position = await _get_rq().wait_and_dequeue(
        file_id, webhook_url=webhook_url, webhook_type=webhook_type
    )
    if task_obj is None:
        from src.baa_engine.observability import REVIEW_ERRORS

        REVIEW_ERRORS.labels(code="QUEUE_TIMEOUT").inc()
        return {
            "status": "error",
            "error_code": "QUEUE_TIMEOUT",
            "message": "排队超时（超过300秒），请稍后重试",
            "file_id": file_id,
        }

    # 排队返回后立即检查超时（防止排队耗时已耗尽预算）
    partial = await _check_timeout()
    if partial:
        return partial

    try:
        # Step 1: 图纸解析（CPU密集型 → 线程池）
        _get_rq().update_progress(task_id, 10.0)
        review_state["progress"] = "parsing"
        _parse_start = time.time()  # T-C3
        result = await loop.run_in_executor(  # assignment
            _get_pool(), _get_dp().parse, str(file_path), file_id  # 操作
        )  # code
        from src.baa_engine.observability import PARSE_DURATION, PARSE_TOTAL

        PARSE_DURATION.observe(time.time() - _parse_start)
        PARSE_TOTAL.labels(result="success" if result.success else "failed").inc()
        # 解析后检查超时
        partial = await _check_timeout()
        if partial:
            return partial
        if not result.success:  # check: negated condition
            from src.baa_engine.observability import REVIEW_ERRORS

            REVIEW_ERRORS.labels(code="PARSE_FAILED").inc()
            _get_rq().fail(task_id, result.error)
            return {  # return: dict
                "status": "error",  # 字段
                "error_code": "PARSE_FAILED",  # 字段
                "message": f"图纸解析失败: {result.error}",  # 字段
                "file_id": file_id,  # 字段
                "queue_info": {"task_id": task_id},
            }  # code

        # ── P121: 图纸类型分类 + 非建筑图降级 ─────────────────
        drawing_type = getattr(result, "drawing_type", {})
        # 解析器/测试桩可能返回非 dict（如 MagicMock）；非 dict 一律按未知处理，
        # 避免非序列化对象进入响应与任务队列持久化
        _sheet_type_raw = getattr(result, "sheet_type", None)
        sheet_type = _sheet_type_raw if isinstance(_sheet_type_raw, dict) else {}
        corrupt = getattr(result, "corrupt", {})
        is_non_arch = drawing_type.get("type") in ("结构", "电气", "暖通")
        is_corrupt = corrupt.get("corrupt", False)

        if is_corrupt:
            _get_rq().fail(task_id, corrupt.get("reason", "图纸疑似损坏"))
            return {
                "status": "error",
                "error_code": "CORRUPT_FILE",
                "message": corrupt.get("reason", "图纸文件疑似损坏或格式无效"),
                "drawing_type": drawing_type,
                "corrupt": corrupt,
                "file_id": file_id,
                "queue_info": {"task_id": task_id},
            }

        if is_non_arch:
            entity_count = len(result.primitives or [])
            _get_rq().complete(task_id, "跳过审查（非建筑图）")
            return {
                "status": "skipped",
                "error_code": "NON_ARCHITECTURAL",
                "message": f"{drawing_type.get('type', '未知')}图暂不支持AI审查，已解析 {entity_count} 个图元",
                "drawing_type": drawing_type,
                "suggested_action": drawing_type.get("suggested_action", ""),
                "parse_result": {
                    "file_id": file_id,
                    "entity_count": entity_count,
                    "file_size_mb": round(file_path.stat().st_size / 1024 / 1024, 2),
                },
                "file_id": file_id,
                "queue_info": {"task_id": task_id},
            }

        # ── P121 图幅类型：立面/剖面、描线矢量化产物不进入审查范围 ──
        if sheet_type.get("scope_mode") == "non_plan":
            entity_count = len(result.primitives or [])
            _get_rq().complete(task_id, "跳过审查（非平面图幅）")
            return {
                "status": "skipped",
                "error_code": "NON_PLAN_SHEET",
                "message": (
                    f"图幅判定为「{sheet_type.get('label', '非平面图')}」"
                    f"（{sheet_type.get('rule', '')}），"
                    f"非平面审查范围，已解析 {entity_count} 个图元"
                ),
                "sheet_type": sheet_type,
                "drawing_type": drawing_type,
                "parse_result": {
                    "file_id": file_id,
                    "entity_count": entity_count,
                    "file_size_mb": round(file_path.stat().st_size / 1024 / 1024, 2),
                },
                "file_id": file_id,
                "queue_info": {"task_id": task_id},
            }

        # Step 2: 语义分析（CPU密集型 → 线程池）
        _get_rq().update_progress(task_id, 50.0)
        review_state["progress"] = "semantic_analysis"
        review_state["primitive_count"] = len(result.primitives or [])
        review_state["drawing_type"] = drawing_type
        review_state["sheet_type"] = sheet_type
        semantic = await loop.run_in_executor(  # assignment
            _get_pool(),  # 解包
            lambda: _get_sa().analyze(  # 操作
                result.primitives,
                result.dimensions,  # 解包
                building_type=building_type,  # assignment
            ),  # code
        )  # code
        entities = semantic["entities"]  # assignment
        review_state["entity_count"] = len(entities)
        review_state["completed_functions"] = 0
        _get_rq().update_progress(task_id, 70.0)
        # 语义分析后检查超时
        partial = await _check_timeout()
        if partial:
            return partial

    except Exception as e:
        _get_rq().fail(task_id, str(e))
        raise

    # 多建筑类型：向后兼容，building_types 为空时使用 building_type
    # （有效类型在 _do_clustering 中从 _effective_types 读取）
    # Step 3: 规范判定（CPU 密集型，移至线程池避免阻塞事件循环）
    # 250 原子函数 × N 实体的链式判定放在 run_in_executor，
    # 避免 gunicorn worker 因 120s timeout 被 SIGKILL。
    _effective_types = building_types if building_types else [building_type]

    def _rule_runner(entities, func_ids, resolve_threshold, evaluate_func):
        """核心实体处理循环：执行非全局函数 + 构建 findings。

        由三个 _do_clustering 变体共用，消除重复代码。
        全局函数处理 + 缺失检查由各调用方在调用后执行。

        evaluate_func(e, r, func) -> finding dict 或 None（用于宽度聚合跳过等）
        """
        clause_results = Counter()
        details = []
        _strict_threshold_cache: dict = {}

        def get_threshold(clause_id):
            cached = _strict_threshold_cache.get(clause_id)
            if cached is not None:
                return cached
            val, unit, op = resolve_threshold(clause_id)
            _strict_threshold_cache[clause_id] = (val, unit, op)
            return val, unit, op

        for e in entities:
            chained_results = _get_fr().execute_chained(func_ids, e)
            for fid, r in chained_results.items():
                func = _get_fr().get(fid)
                if func is None:
                    continue
                get_threshold(func.clause_id)
                if r is None:
                    continue
                evaluate_func(e, r, func)

        return clause_results, details

    def _do_clustering(entities):
        """在线程池中执行规范判定 + 缺失检查"""
        from src.baa_engine.spec_repository import SpecRepository
        from collections import Counter

        repo = SpecRepository()
        clause_results = Counter()
        details = []
        registry_funcs = _get_fr().list_all()
        # P0-2: 实际被判定过的函数 ID 集合（用于 coverage 统计）
        evaluated_funcs: set = set()

        _strict_threshold_cache: dict = {}

        def get_strict_threshold(clause_id: str) -> tuple:
            """获取条款严格模式阈值。"""
            cached = _strict_threshold_cache.get(clause_id)
            if cached is not None:
                return cached
            worst_val, worst_unit, worst_op = None, None, None
            for bt in _effective_types:
                v, u, o = repo.get_threshold(clause_id, bt)
                if worst_val is None or v > worst_val:
                    worst_val, worst_unit, worst_op = v, u, o
            result = (worst_val, worst_unit, worst_op)
            _strict_threshold_cache[clause_id] = result
            return result

        # 链式依赖执行
        # 排除 EXIST 类：缺失检查由下方 execute_missing_batch/作用域聚合单独处理，
        # 若在实体级循环执行会对每个匹配实体判 FAIL（如 stadium 看台楼梯逐条误报）。
        # 候选 12: 执行侧同步 prereq 守卫（与 coverage 口径 _is_prereq_missing 一致）
        _entity_types_in_drawing = set(e.get("type", "") for e in entities)
        func_ids = [
            f.func_id
            for f in registry_funcs
            if not getattr(f, "requires_global_context", False)
            and f.category.value != "exist"
            and not _is_prereq_missing(f, _entity_types_in_drawing, entities)
        ]
        global_funcs = [
            f for f in registry_funcs if getattr(f, "requires_global_context", False)
        ]  # 需要全局上下文的函数

        # 分区级疏散总净宽（专家复核 2026-11-02）：DIM-006/DIM-113 按
        # 防火分区汇总疏散门净宽，并与「疏散人数 → 所需总净宽」比较。
        _AGG_WIDTH_FUNCS = {"DIM-006", "DIM-113"}
        width_ctx = WidthContext(entities)

        def _evaluate(e, r, func):
            evaluated_funcs.add(func.func_id)
            threshold_val, unit, op = get_strict_threshold(func.clause_id)
            # 分区级疏散总净宽判定（无用途数据时回退单门阈值）
            if (
                r.result != "PASS"
                and func.func_id in _AGG_WIDTH_FUNCS
                and width_ctx.aggregate_pass(e, r.threshold)
            ):
                return
            clause_results[func.clause_id] += 1
            if r.result != "PASS":
                clause = {
                    "standard": "GB50016",
                    "clause_id": func.clause_id,
                    "title": func.name,
                    "text": func.description,
                    "category": func.category.value,
                }
                finding = _get_aa().build_finding(r, clause, e, entities[:5])
                details.append({
                    "entity_id": e.get("id", e.get("type", "")),
                    "entity_type": e["type"],
                    "clause_id": finding.clause.get("clause_id", ""),
                    "clause_title": finding.clause.get("title", ""),
                    "func_id": func.func_id,
                    "result": finding.judgement["result"],
                    "extracted_value": finding.extracted_params["extracted_value"],
                    "required_value": finding.extracted_params.get("required_value", 1.2),
                    "difference": finding.extracted_params.get("difference", 0),
                    "severity": finding.judgement.get("severity", "major"),  # P62
                    "explanation": finding.explanation[:120],
                    "confidence": r.confidence,
                    "confidence_tier": _confidence_tier(r.confidence),
                    # 门窗符号尺寸（扇线长/弧半径）为近似值，finding 中可识别
                    "approximate": bool(r.params.get("approximate")),
                    "width_basis": r.params.get("width_basis", ""),
                })

        _rule_runner(entities, func_ids, get_strict_threshold, _evaluate)

        # ── P70: requires_global_context 函数全局聚合判定 ──
        # P75 修复：实体类型与图纸完全不交时 PASS（不报"缺失"违规）
        for func in global_funcs:
            if func.category.value != "exist":
                continue
            func_targets = set(func.target_entities) if func.target_entities else set()
            if not func_targets:
                continue
            matching = [e for e in entities if e.get("type", "") in func_targets]
            if not matching:
                # P75: 无匹配实体 → PASS，不报违规（覆盖问题≠违规）
                continue
            count = len(matching)
            evaluated_funcs.add(func.func_id)
            clause_results[func.clause_id] += 1
            if count < func.threshold:
                details.append({
                    "entity_id": "",
                    "entity_type": ",".join(func_targets),
                    "clause_id": func.clause_id,
                    "clause_title": func.name,
                    "func_id": func.func_id,
                    "result": "FAIL",
                    "extracted_value": float(count),
                    "required_value": float(func.threshold),
                    "difference": float(count - func.threshold),
                    "explanation": f"全局共检出{count}个，要求≥{func.threshold}",
                    "severity": "critical",
                    "confidence": 1.0,
                    "confidence_tier": "confirmed",
                })

        # 缺失检查：对 EXIST-* 函数检查是否有匹配实体
        # 仅当函数的目标实体类型与图纸实体类型有交集时才执行缺失检查
        # 如果图纸类型完全不包含该函数关心的实体类型（如泵房图纸不含汽车库），跳过
        # T-B2: 整图二值 → 作用域内聚合（scope_aggregator）。
        from src.baa_engine.scope_aggregator import (
            _COMPARTMENT_TYPES,
            aggregate_exist_in_scopes,
            build_scopes,
        )

        entity_types_in_drawing = set(e.get("type", "") for e in entities)
        for func in registry_funcs:
            if func.category.value != "exist":
                continue
            # 跳过：目标实体类型与图纸实体类型无交集
            func_targets = set(func.target_entities) if func.target_entities else set()
            if func_targets and not func_targets.intersection(entity_types_in_drawing):
                continue
            # 条件性规则：前置实体类型缺失时跳过（如 EXIST-067 需 fire_wall 存在才判定）
            prereqs = set(getattr(func, "prerequisite_types", []) or [])
            if prereqs and not _prereq_types_present(prereqs, entity_types_in_drawing, entities):
                continue
            scope_info = ""
            severity = "critical"
            if func_targets:
                sc = build_scopes(entities)
                agg = aggregate_exist_in_scopes(func.func_id, list(func_targets), entities, sc)
                if agg["overall"] == "pass":
                    evaluated_funcs.add(func.func_id)  # 规则被判定且通过，计入可达
                    continue  # 所有作用域均命中：不产生缺失 finding
                if agg["overall"] == "partial":
                    # T1: 区域级提示——目标类型在全图存在、但部分作用域未检出。
                    # 旧逻辑「任一实体匹配就 continue」把分布不均整体吞掉，EXIST
                    # 规则既不产 finding 也不计入 evaluated（7 张真实图 findings 恒为 0）。
                    # 现改为 low 级提示并计入可达：文案带「区域级提示」前缀，不参与扣分，
                    # 与确证违规（critical/missing）在审核端可区分。
                    evaluated_funcs.add(func.func_id)
                    details.append(_build_scope_hint_detail(func, agg))
                    continue
                has_match = False
            else:
                has_match = any(func.matches(e) for e in entities)
            if not has_match:
                evaluated_funcs.add(func.func_id)
                r = _get_fr().execute_with_timeout(func, None)
                if r is not None and r.result != "PASS":
                    clause = {
                        "standard": "GB50016",
                        "clause_id": func.clause_id,
                        "title": func.name,
                        "text": func.description,
                        "category": func.category.value,
                    }
                    finding = _get_aa().build_finding(r, clause, {}, entities[:5])
                    details.append({
                        "entity_id": "",
                        "entity_type": "missing",
                        "clause_id": finding.clause.get("clause_id", ""),
                        "clause_title": finding.clause.get("title", ""),
                        "func_id": func.func_id,
                        "result": finding.judgement["result"],
                        "extracted_value": 0.0,
                        "required_value": finding.extracted_params.get("required_value", 1.0),
                        "difference": -finding.extracted_params.get("required_value", 1.0),
                        "explanation": (finding.explanation + scope_info)[:160],
                        "severity": severity,
                        "confidence": r.confidence,
                        "confidence_tier": _confidence_tier(r.confidence),
                    })

        return clause_results, details, evaluated_funcs

    try:
        # ── P121 Phase 3: 原子函数阶段超时控制 ─────────────
        # _do_clustering 跑在线程池中，asyncio.wait_for 不能直接中断，
        # 用 threading.Event 共享超时信号，每处理一个实体检查一次。
        timeout_event = __import__("threading").Event()

        # 计算原子函数阶段剩余超时时间
        _elapsed_s = time.time() - start
        _remaining_s = timeout_seconds - _elapsed_s
        if _remaining_s < 5:
            # 剩余预算不足5秒，直接返回 partial
            review_state["elapsed_ms"] = int(_elapsed_s * 1000)
            review_state["progress"] = "functions_completed"
            _get_rq().complete(task_id, f"超时({timeout_seconds}s)，返回中间结果")
            return _partial_result(review_state, timeout_seconds)

        class _ClusteringResult:
            """线程安全的中间结果容器。"""

            def __init__(self):
                self.clause_results = None
                self.details = []
                self.completed_entities = 0
                # P0-2: 实际被判定过的函数 ID 集合（用于 coverage 统计）
                self.evaluated_funcs: set = set()

        cr = _ClusteringResult()

        # 在原子函数线程中定期检查超时
        original_check = _check_timeout

        def _do_clustering_with_timeout(entities):
            """带超时的规范判定 — 每处理完一个实体检查一次超时信号"""
            from src.baa_engine.spec_repository import SpecRepository
            from collections import Counter

            repo = SpecRepository()
            clause_results = Counter()
            details = []
            registry_funcs = _get_fr().list_all()

            def get_strict_threshold(clause_id: str) -> tuple:
                worst_val, worst_unit, worst_op = None, None, None
                for bt in _effective_types:
                    v, u, o = repo.get_threshold(clause_id, bt)
                    if worst_val is None or v > worst_val:
                        worst_val, worst_unit, worst_op = v, u, o
                return worst_val, worst_unit, worst_op

            # 候选 12: 执行侧同步 prereq 守卫——前置实体类型缺失的规则
            # 不进入逐实体执行（与 coverage 口径 _is_prereq_missing 一致），
            # 避免无场景实体图纸中被执行并虚增 evaluated 计数。
            _entity_types_in_drawing = set(e.get("type", "") for e in entities)
            func_ids = filter_plan_only_func_ids(
                [
                    f.func_id
                    for f in registry_funcs
                    if not getattr(f, "requires_global_context", False)
                    and f.category.value != "exist"
                    and f.func_id not in _UNSUPPORTED_2D  # P5-1: unsupported_2d 规则不参与执行
                    and not _is_prereq_missing(f, _entity_types_in_drawing, entities)
                ],
                sheet_type.get("scope_mode"),
            )
            global_funcs = [
                f for f in registry_funcs if getattr(f, "requires_global_context", False)
            ]

            # 超时检查包装：主循环分步执行，每 10 个实体检查一次
            total_entities = len(entities)
            batch_size = 10

            def _make_evaluator():
                idx = [0]  # mutable index
                def evaluate(e, r, func):
                    # 每 10 个实体检查超时
                    if idx[0] % batch_size == 0 and timeout_event.is_set():
                        cr.clause_results = clause_results
                        cr.details = details
                        cr.completed_entities = idx[0]
                        return cr.clause_results, cr.details
                    idx[0] += 1
                    cr.evaluated_funcs.add(func.func_id)
                    get_strict_threshold(func.clause_id)
                    clause_results[func.clause_id] += 1
                    if r.result != "PASS":
                        clause = {
                            "standard": "GB50016",
                            "clause_id": func.clause_id,
                            "title": func.name,
                            "text": func.description,
                            "category": func.category.value,
                        }
                        finding = _get_aa().build_finding(r, clause, e, entities[:5])
                        details.append({
                            "entity_id": e.get("id", e.get("type", "")),
                            "entity_type": e["type"],
                            "clause_id": finding.clause.get("clause_id", ""),
                            "clause_title": finding.clause.get("title", ""),
                            "func_id": func.func_id,
                            "result": finding.judgement["result"],
                            "extracted_value": finding.extracted_params["extracted_value"],
                            "required_value": finding.extracted_params.get("required_value", 1.2),
                            "difference": finding.extracted_params.get("difference", 0),
                            "severity": finding.judgement.get("severity", "major"),
                            "explanation": finding.explanation[:120],
                            "confidence": r.confidence,
                            "confidence_tier": _confidence_tier(r.confidence),
                        })
                return evaluate

            cr.evaluated_funcs = set()
            cr.clause_results = None
            cr.details = None
            cr.completed_entities = 0

            result = _rule_runner(entities, func_ids, get_strict_threshold, _make_evaluator())
            if isinstance(result, tuple) and len(result) == 2:
                clause_results, details = result
            # 超时中途退出时 cr 已有部分结果
            if cr.clause_results is not None:
                return cr.clause_results, cr.details

            # 全局函数 + 缺失检查（超时则跳过）
            if timeout_event.is_set():
                cr.clause_results = clause_results
                cr.details = details
                cr.completed_entities = total_entities
                return cr.clause_results, cr.details
            for func in global_funcs:
                if func.category.value != "exist":
                    continue
                func_targets = set(func.target_entities) if func.target_entities else set()
                if not func_targets:
                    continue
                matching = [e for e in entities if e.get("type", "") in func_targets]
                if not matching:
                    continue
                count = len(matching)
                cr.evaluated_funcs.add(func.func_id)
                clause_results[func.clause_id] += 1
                if count < func.threshold:
                    details.append({
                        "entity_id": "",
                        "entity_type": ",".join(func_targets),
                        "clause_id": func.clause_id,
                        "clause_title": func.name,
                        "func_id": func.func_id,
                        "result": "FAIL",
                        "extracted_value": float(count),
                        "required_value": float(func.threshold),
                        "difference": float(count - func.threshold),
                        "explanation": f"全局共检出{count}个，要求≥{func.threshold}",
                        "severity": "critical",
                        "confidence": 1.0,
                        "confidence_tier": "confirmed",
                    })

            # 缺失检查（简化版，无 scope_aggregator）
            entity_types_in_drawing = set(e.get("type", "") for e in entities)
            for func in registry_funcs:
                if func.category.value != "exist":
                    continue
                func_targets = set(func.target_entities) if func.target_entities else set()
                if func_targets and not func_targets.intersection(entity_types_in_drawing):
                    continue
                has_match = any(func.matches(e) for e in entities)
                if not has_match:
                    cr.evaluated_funcs.add(func.func_id)
                    r = _get_fr().execute_with_timeout(func, None)
                    if r is not None and r.result != "PASS":
                        clause = {
                            "standard": "GB50016",
                            "clause_id": func.clause_id,
                            "title": func.name,
                            "text": func.description,
                            "category": func.category.value,
                        }
                        finding = _get_aa().build_finding(r, clause, {}, entities[:5])
                        details.append({
                            "entity_id": "",
                            "entity_type": "missing",
                            "clause_id": finding.clause.get("clause_id", ""),
                            "clause_title": finding.clause.get("title", ""),
                            "func_id": func.func_id,
                            "result": finding.judgement["result"],
                            "extracted_value": 0.0,
                            "required_value": finding.extracted_params.get("required_value", 1.0),
                            "difference": -finding.extracted_params.get("required_value", 1.0),
                            "explanation": finding.explanation[:120],
                            "severity": "critical",
                            "confidence": r.confidence,
                            "confidence_tier": _confidence_tier(r.confidence),
                        })

            cr.clause_results = clause_results
            cr.details = details
            cr.completed_entities = total_entities
            return cr.clause_results, cr.details

        # 启动超时计时器：超时后设置 event
        import threading as _threading

        _timer = _threading.Timer(_remaining_s, timeout_event.set)
        _timer.daemon = True
        _timer.start()

        # 在超时控制下执行原子函数判定
        clause_results, details = await loop.run_in_executor(
            _get_pool(), lambda: _do_clustering_with_timeout(entities)
        )
        _timer.cancel()
        # 超时后使用 cr 中的中间结果
        if timeout_event.is_set() and cr.clause_results is not None:
            clause_results, details = cr.clause_results, cr.details
        # 记录进度到 review_state
        review_state["progress"] = "functions_completed"
        review_state["completed_functions"] = len(details)
        review_state["partial_details"] = details[:100]
        review_state["entity_count"] = len(entities)
    except Exception as e:
        _get_rq().fail(task_id, str(e))
        raise

    # T3: 前室类条款互斥兜底——同一实体最多保留一条面积 finding
    details = _dedupe_lobby_area_findings(details)

    elapsed = int((time.time() - start) * 1000)  # get current time

    # ── 统计 ─────────────────────────────────────────────────
    entity_types = Counter(e["type"] for e in entities)  # 各类型实体数量
    violation_count = Counter(d["clause_id"] for d in details)  # 各规范条款违规数

    # ── P0-2: 规则可达性（coverage）统计 ─────────────────────
    # evaluated_funcs 由 _do_clustering_with_timeout 收集（实际产生判定结果的函数）
    evaluated_func_ids = getattr(cr, "evaluated_funcs", set())
    # registry_funcs 在 _do_clustering_with_timeout 内部局部定义，外层需重新获取
    registry_funcs = _get_fr().list_all()
    applicable_func_ids = set()
    _not_applicable = set(not_applicable_func_ids(sheet_type.get("scope_mode")))
    for f in registry_funcs:
        if getattr(f, "requires_global_context", False):
            continue
        # A 类止血：非平面图幅下不适用函数不进分母（与执行侧同口径）
        if f.func_id in _not_applicable:
            continue
        # P5-1: unsupported_2d 规则已从分母中剔除（不再计入 applicable）
        if f.func_id in _UNSUPPORTED_2D:
            continue
        if not f.target_entities:
            applicable_func_ids.add(f.func_id)  # 无类型限制，对所有实体适用
        elif _is_prereq_missing(f, entity_types, entities):
            # T1: EXIST 条件规则的前置实体类型缺失 → 本图不适用，不计入分母
            # （执行侧在作用域聚合前就跳过，旧口径却把它计入 applicable）
            continue
        elif any(f.matches(e) for e in entities):
            # P0-1: 用 matches()（含类型别名归并）而非裸类型匹配，
            # 使 applicable 口径与 execute_chained 的真实判定一致。
            # 裸匹配会漏掉 stair→staircase、corridor→hallway 等别名归并，
            # 造成 coverage.ratio 系统性低估（40.8% vs 实际 62.6%）。
            applicable_func_ids.add(f.func_id)  # 图纸中存在匹配类型的实体
    evaluated_count = len(evaluated_func_ids)
    applicable_count = len(applicable_func_ids)
    coverage_ratio = round(evaluated_count / applicable_count, 3) if applicable_count else 0.0
    # P8: 未判定规则原因明细——applicable 但未 evaluated 的规则，
    # 按原因分类（守卫拦截/数据缺失/依赖前置），供前端展示"为何未判定"。
    # 不改变任何判定行为，只补充诊断信息。
    unevaluated = []
    for fid in sorted(applicable_func_ids - evaluated_func_ids):
        f = _get_fr().get(fid)
        if f is None:
            continue
        # 原因分类：检查守卫拦截（_extract_value 返回 None）或数据缺失
        reason = "data_missing"
        detail = "图纸中匹配实体存在，但缺少判定所需属性（宽度/面积/楼层等）"
        # 守卫拦截类：走廊净宽/楼梯踏步宽需闭合空间
        if fid in ("DIM-004", "DIM-012", "ACCESS-004") :
            reason = "guard_closed"
            detail = "走廊净宽判定需闭合空间（closed=True），当前走廊为扫描线碎片"
        elif fid in ("DIM-001", "DIM-020", "DIM-025", "DIM-026", "ACCESS-014", "ACCESS-015"):
            reason = "guard_subtype"
            detail = "楼梯宽度判定仅对 stair/staircase 生效，room 带 staircase subtype 已排除"
        unevaluated.append({
            "func_id": fid,
            "reason": reason,
            "detail": detail,
        })
    # 未识别的关键类型（图纸中有实体，但没有任何规则引用该类型）
    all_types_in_drawing = set(entity_types.keys())
    referenced_types = set()
    for f in registry_funcs:
        if f.target_entities:
            referenced_types.update(f.target_entities)
    unrecognized_types = sorted(all_types_in_drawing - referenced_types)

    # ── 计算综合评分（P36） ────────────────────────────────
    total_score = 100.0  # assignment
    if len(entities) > 0 and len(details) > 0:  # check: numeric comparison
        # T1: low 级「区域级提示」是分布不均提示而非确证违规，不计入扣分
        violation_deduction = sum(5.0 for d in details if d.get("severity") != "low")
        critical_count = sum(1 for d in details if d.get("severity") == "critical")  # aggregate sum
        major_count = sum(1 for d in details if d.get("severity") == "major")  # aggregate sum
        total_score = max(
            0, 100.0 - violation_deduction - critical_count * 10 - major_count * 3
        )  # get maximum
    # P0-2: 没有任何规则被实际判定（coverage=0）时，100 分是"假满分"——
    # 改为"证据不足"语义，避免对不可判定的图纸给出误导性满分
    insufficient_evidence = evaluated_count == 0 and len(entities) > 0
    if insufficient_evidence:
        total_score = 0.0

    avg_confidence = 1.0  # assignment
    confidences = [d.get("confidence", 1.0) for d in details if "confidence" in d]  # function call
    if confidences:  # condition: confidences:
        avg_confidence = sum(confidences) / len(confidences)  # get length

    # ── 置信度分级统计（P61） ─────────────────────────────
    tier_counts = {"confirmed": 0, "suspected": 0, "needs_review": 0}
    for d in details:
        tier = d.get("confidence_tier", _confidence_tier(d.get("confidence", 1.0)))
        tier_counts[tier] = tier_counts.get(tier, 0) + 1

    # ── P62: 结构化摘要 ─────────────────────────────────
    structured_summary = _build_structured_summary(details)

    # ── T-C3: 判定链路指标（耗时 + 发现严重度分布） ───────────
    from src.baa_engine.observability import (
        FINDINGS_TOTAL,
        REVIEW_DURATION,
    )

    REVIEW_DURATION.labels(endpoint="review").observe(time.time() - start)
    for _d in details:
        FINDINGS_TOTAL.labels(severity=_d.get("severity", "major")).inc()

    # 原子函数列表（_do_clustering 内部有局部定义，这里取一次用于响应）
    registry_funcs = _get_fr().list_all()

    response_data = {  # assignment
        "status": "success",  # 字段
        "summary": {  # 字段
            "total_entities": len(entities),  # 字段
            "entity_types": dict(entity_types),  # 字段
            "total_checks": len(entities) * len(registry_funcs),  # 字段
            "violations": len(details),  # 字段
            "violation_by_clause": dict(violation_count.most_common(10)),  # 字段
            "score": total_score,  # 字段
            "avg_confidence": round(avg_confidence, 2),  # 字段
            "confidence_tier_counts": tier_counts,  # P61: 置信度分级统计
            # P0-2: 规则可达性——命中/适用/覆盖率 + 未识别关键类型
            "coverage": {
                "evaluated_rules": evaluated_count,
                "applicable_rules": applicable_count,
                "ratio": coverage_ratio,
                "unrecognized_types": unrecognized_types,
                "insufficient_evidence": insufficient_evidence,
                "not_applicable_func_ids": sorted(_not_applicable),
                # P8: 未判定规则原因明细（诊断信息，不改变判定行为）
                "unevaluated": unevaluated,
            },  # 字段
        },  # code
        "structured_summary": structured_summary,  # P62
        "details": details[:100],  # 最多返回100条详情
        "file_id": file_id,  # 字段
        "building_type": building_type,  # 字段
        "standard": standard,  # code
        "processing_time_ms": elapsed,  # 字段
        # P121: 图纸类型分类信息
        "drawing_type": drawing_type,  # {type, confidence, reason, suggested_action}
        # P121: 图幅类型（未知图幅时 low_confidence=True，判据不放宽）
        "sheet_type": sheet_type,  # {sheet_type, scope_mode, evidence, metrics, low_confidence}
    }  # code

    # ── 生成修正建议（支持规则/LLM/混合模式） ──────────────
    try:
        correction_mode = os.environ.get("BAA_CORRECTION_MODE", "rule")

        # 构建 findings 列表（与 correction_engine 兼容）
        # func_id 是修正建议模板匹配的关键字段，必须透传
        review_result_for_correction = {
            "findings": [
                {
                    "entity_id": d["entity_id"],
                    "entity_type": d["entity_type"],
                    "clause_id": d["clause_id"],
                    "clause_title": d["clause_title"],
                    "func_id": d.get("func_id", ""),
                    "extracted_value": d["extracted_value"],
                    "required_value": d["required_value"],
                    "difference": d["difference"],
                }
                for d in details
            ]
        }

        # P65: 注入图纸上下文（entities），LLM 模式需要完整实体列表做空间分析
        review_result_for_correction["entities"] = entities  # operation

        if correction_mode == "rule":
            # 纯规则引擎模式
            from src.baa_engine.correction_engine import CorrectionEngine

            correction_engine = CorrectionEngine()
            corrections = correction_engine.generate_for_result(review_result_for_correction)
        else:
            # LLM 或混合模式
            from src.baa_engine.llm_correction import LLMCorrectionEngine

            llm_engine = LLMCorrectionEngine(mode=correction_mode)
            corrections = llm_engine.generate_for_result(review_result_for_correction)
        response_data["corrections"] = corrections  # 操作
    except Exception:  # 捕获异常
        response_data["corrections"] = []  # 操作

    # ── 如果请求 full 模式，返回完整图元列表 ─────────────────
    if full:  # condition: full:
        response_data["all_entities"] = [  # 操作
            {"id": e.get("id", e.get("type", "")), "type": e["type"], "bbox": e["bbox"]}  # 字面量
            for e in entities  # 循环
        ]  # code

    # ── 标记任务完成 ────────────────────────────────────────
    _get_rq().complete(task_id, response_data)
    response_data["queue_info"] = {
        "task_id": task_id,
        "queue_position": queue_position,
    }
    # P69: 顶层 task_id 供前端 PDF 按钮直接使用
    response_data["task_id"] = task_id

    # ── 写入缓存（内存 + 持久化） ──────────────────────────
    if file_hash:  # condition: file_hash:
        cache_key = make_cache_key(file_hash, standard, building_type)  # function call
        if len(_get_rc()) >= _get_rc_max():  # check: numeric comparison
            old_key = next(iter(_get_rc()))  # function call
            del _get_rc()[old_key]  # code
        _get_rc()[cache_key] = response_data  # assignment
        # 异步写入持久化缓存（不阻塞响应）
        _get_pc().set(cache_key, response_data, "review_result")  # function call

    # ── 保存审查历史到数据库 ────────────────────────────────
    try:
        from .review_history import save_review_result

        review_id = file_id or task_id or str(uuid.uuid4())
        # P112: 从请求头读取 team_id/project_id，打通协作系统与审查历史
        team_id = request.headers.get("X-Team-Id", "") if request else ""
        project_id = request.headers.get("X-Project-Id", "") if request else ""
        _logger.info(
            f"[P112] Saving review: id={review_id} team={team_id} proj={project_id} file={filename}"
        )
        ok = save_review_result(
            review_id, filename, response_data, team_id=team_id, project_id=project_id
        )
        _logger.info(f"[P112] Save result: ok={ok}")
    except Exception as e:
        _logger.error(f"[P112] Save failed: {e}")

    return response_data  # return


@router.get("/review/pdf", tags=["Review"])  # P69: PDF 报告导出
async def export_review_pdf(  # code
    review_id: str = Query(..., description="审查记录 ID"),  # assignment
    lang: str = Query("zh", description="报告语言: zh/cn/en"),  # assignment
    api_key: str = Depends(verify_api_key),  # assignment
):
    """导出审查结果为 PDF 报告

    基于审查记录 ID 生成完整 PDF 报告，包含：
    - 封面（项目信息、审查概要）
    - 合规度评分页
    - 违规分类统计
    - 违规详情（TOP-N）
    - 修正建议
    """
    from fastapi.responses import StreamingResponse
    from .review_history import get_review_detail

    detail = get_review_detail(review_id)
    if not detail:
        raise HTTPException(
            status_code=404,
            detail={
                "status": "error",
                "error_code": "REVIEW_NOT_FOUND",
                "message": f"审查记录 {review_id} 不存在",
            },
        )

    summary = detail.get("summary", {})
    details = detail.get("details", [])
    corrections = detail.get("corrections", [])
    filename = detail.get("drawingName", "review")

    structured_summary = _build_structured_summary(details)
    # P62: 结构化摘要注入 PDF
    try:
        from src.baa_engine.report_generator import ReviewReport

        reporter = ReviewReport()
        pdf_bytes = reporter.generate(
            filename=filename,
            summary=summary,
            details=details,
            corrections=corrections,
            structured_summary=structured_summary,
            lang=lang,
        )
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail={
                "status": "error",
                "error_code": "PDF_GENERATION_FAILED",
                "message": f"PDF 生成失败: {str(e)}",
            },
        )

    safe_name = filename.rsplit(".", 1)[0] if "." in filename else filename
    pdf_name = f"{safe_name}_BAA_报告.pdf"
    return StreamingResponse(
        iter([pdf_bytes]),
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{pdf_name}"'},
    )


@router.get("/review/export", tags=["Review"])
async def export_review_export(
    review_id: str = Query(..., description="审查记录 ID"),
    format: str = Query("json", description="导出格式: json/csv"),
    api_key: str = Depends(verify_api_key),
):
    """P91: 导出审查结果为结构化数据（JSON / CSV）"""
    from fastapi.responses import Response
    from .review_history import get_review_detail

    detail = get_review_detail(review_id)
    if not detail:
        raise HTTPException(
            status_code=404,
            detail={"status": "error", "error_code": "REVIEW_NOT_FOUND"},
        )

    details = detail.get("details", [])
    summary = detail.get("summary", {})
    filename = detail.get("drawingName", "review")

    if format == "json":
        payload = {
            "file_id": review_id,
            "filename": filename,
            "summary": summary,
            "details": details,
            "top_violations": sorted(
                details,
                key=lambda d: (
                    ("critical", "major", "minor").index(d.get("severity", "minor"))
                    if d.get("severity") in ("critical", "major", "minor")
                    else 99
                ),
            )[:20],
        }
        import json

        content = json.dumps(payload, ensure_ascii=False, indent=2)
        return Response(
            content=content,
            media_type="application/json",
            headers={"Content-Disposition": f'attachment; filename="{review_id}_export.json"'},
        )

    if format == "csv":
        import csv
        import io

        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(
            [
                "clause_id",
                "title",
                "severity",
                "status",
                "entity_id",
                "entity_type",
                "category",
                "current_value",
                "required_value",
                "delta",
                "confidence",
                "description",
            ]
        )
        for d in details:
            writer.writerow(
                [
                    d.get("clause_id", ""),
                    d.get("title", ""),
                    d.get("severity", ""),
                    d.get("status", ""),
                    d.get("entity_id", ""),
                    d.get("entity_type", ""),
                    d.get("category", ""),
                    str(d.get("current_value", "")),
                    str(d.get("required_value", "")),
                    str(d.get("delta", "")),
                    str(d.get("confidence", "")),
                    d.get("description", ""),
                ]
            )
        return Response(
            content=buf.getvalue().encode("utf-8-sig"),
            media_type="text/csv",
            headers={"Content-Disposition": f'attachment; filename="{review_id}_export.csv"'},
        )

    if format == "html":
        from .html_report import build_review_html

        html = build_review_html(review_id, filename, summary, details)
        return Response(
            content=html.encode("utf-8"),
            media_type="text/html",
            headers={"Content-Disposition": f'attachment; filename="{review_id}_report.html"'},
        )

    if format == "xlsx":
        from .xlsx_report import build_review_xlsx

        xbytes = build_review_xlsx(review_id, filename, summary, details)
        return Response(
            content=xbytes,
            media_type=("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
            headers={"Content-Disposition": f'attachment; filename="{review_id}_report.xlsx"'},
        )

    raise HTTPException(status_code=400, detail={"message": f"不支持的格式: {format}"})


@router.post("/review-from-data")  # function call
async def review_from_data(  # code
    request: Request,
    body: dict,  # 操作
    api_key: str = Depends(verify_api_key),  # function call
):  # code
    """从已解析的结构化数据执行规范审查（无需重新上传文件）

    接收前端或其他服务已解析好的实体数据，直接运行规范判定。
    适用于已有结构化数据的场景，跳过图纸解析步骤。

    D1-T4：新增 standard_set_code 参数——与 admin_routes.py /tasks 端点行为对齐，
    走 ScaleContext 三级兜底（地标 scale_overrides > SpecRepository > 硬编码）。
    """
    entities = body.get("entities", [])  # function call
    building_type = body.get("building_type", "civil")  # function call
    building_types = body.get("building_types")  # function call
    _effective_types_from_data = building_types if building_types else [building_type]  # 赋值
    # D1-T4: 标准集参数（缺省 CN-National-v1，与 /tasks 端点对齐）
    standard_set_code = body.get("standard_set_code", "CN-National-v1")

    # 校验 standard_set_code 合法性（可选，未知 code 时 ScaleContext 会 gracefully 回退）
    from src.baa_engine.standards import available_codes

    if standard_set_code not in available_codes():
        return {
            "status": "error",
            "error_code": "UNKNOWN_STANDARD_SET",
            "message": f"未知 standard_set_code='{standard_set_code}'，可用值: {available_codes()}",
        }

    start = time.time()  # get current time

    # 审查任务队列排队（P71: 支持 body 中的 webhook_url/webhook_type）
    _review_webhook_url = body.get("webhook_url")
    _review_webhook_type = body.get("webhook_type", "generic")
    task_obj, task_id, queue_position = await _get_rq().wait_and_dequeue(
        "from-data", webhook_url=_review_webhook_url, webhook_type=_review_webhook_type
    )
    if task_obj is None:
        return {
            "status": "error",
            "error_code": "QUEUE_TIMEOUT",
            "message": "排队超时，请稍后重试",
        }

    try:
        _get_rq().update_progress(task_id, 10.0)

        # ── 规范判定（CPU 密集型，移到线程池避免阻塞事件循环）
        # 250 原子函数 × N 实体的双循环在主事件循环跑会超过 gunicorn 120s timeout
        # 导致 SIGKILL → ERR_EMPTY_RESPONSE，参考 /review 端点的 _do_clustering 模式
        def _do_clustering_from_data(
            entities,
            _standard_set_code=standard_set_code,
        ) -> tuple:  # function: def _do_clustering_from_data(entities) -> tuple:
            """在线程池中执行规范判定 + 缺失检查

            D1-T4：用 ScaleContext 封装标准集 + 三级兜底，
            用预热后的 _get_sr() 替代本地 new SpecRepository()。
            """
            from src.baa_engine.standards import ScaleContext
            from collections import Counter

            # D1-T4: 用预热后的全局 SpecRepository（engine 启动时已 build_func_standard_maps）
            repo = _get_sr()
            # D1-T4: 构造 ScaleContext（含深拷贝的地标 scale_overrides）
            scale_ctx = ScaleContext.create(_standard_set_code)
            clause_results = Counter()
            details = []
            registry_funcs = _get_fr().list_all()
            global_funcs = [
                f for f in registry_funcs if getattr(f, "requires_global_context", False)
            ]  # P70

            # D1-T4: 三级兜底（与 admin_routes.py Step 3 对齐）
            def _resolve_threshold(func, building_types) -> tuple:
                """三级兜底：scale_overrides > SpecRepository.get_threshold_safe > 硬编码。

                注意：scale_overrides 只提供阈值数字，operator/unit 语义由 clause
                决定（如疏散距离 DIST-001 是 <=，走道宽度是 >=），必须保留
                func.operator/func.unit，不能硬编码 ">="。
                """
                _std = scale_ctx.resolve_standard(func.func_id)
                # 取多个 building_type 中最严（最高）的阈值
                worst_val, worst_unit, worst_op = None, None, None
                for bt in building_types:
                    # tier 1: scale_overrides（只覆盖阈值数字，operator 保留 func 的）
                    override = scale_ctx.get_override(func.clause_id, bt)
                    if override is not None:
                        v = override
                        u = getattr(func, "unit", "")
                        o = getattr(func, "operator", ">=")
                    else:
                        # tier 2: SpecRepository
                        safe = repo.get_threshold_safe(func.clause_id, bt, _std)
                        if safe is not None:
                            v, u, o = safe
                        else:
                            # tier 3: 保留原子函数硬编码（不动 func.threshold）
                            continue
                    if worst_val is None or v > worst_val:
                        worst_val, worst_unit, worst_op = v, u, o
                # 全部跳过 → 返回当前 func 的硬编码值
                if worst_val is None:
                    return (
                        func.threshold,
                        getattr(func, "unit", ""),
                        getattr(func, "operator", ">="),
                    )
                return worst_val, worst_unit, worst_op

            # 候选 12: 执行侧同步 prereq 守卫（与 _do_clustering_with_timeout 同口径）
            _entity_types_in_drawing = set(e.get("type", "") for e in entities)
            func_ids = filter_plan_only_func_ids(
                [
                    f.func_id
                    for f in registry_funcs
                    if not getattr(f, "requires_global_context", False)
                    and f.category.value != "exist"
                    and f.func_id not in _UNSUPPORTED_2D  # P5-1: unsupported_2d 规则不参与执行
                    and not _is_prereq_missing(f, _entity_types_in_drawing, entities)
                ],
                # 本接口直接接收实体，无图幅信息 → 缺省按 plan（保持历史行为）
                None,
            )
            evaluated_funcs: set = set()  # P0-2: 从 _do_clustering 补齐 coverage 追踪

            def _evaluate(e, r, func):
                evaluated_funcs.add(func.func_id)
                clause_results[func.clause_id] += 1
                if r.result != "PASS":
                    clause = {
                        "standard": "GB50016",
                        "clause_id": func.clause_id,
                        "title": func.name,
                        "text": func.description,
                        "category": func.category.value,
                    }
                    finding = _get_aa().build_finding(r, clause, e, entities[:5])
                    details.append({
                        "entity_id": e.get("id", e.get("type", "")),
                        "entity_type": e["type"],
                        "clause_id": finding.clause.get("clause_id", ""),
                        "clause_title": finding.clause.get("title", ""),
                        "func_id": func.func_id,
                        "result": finding.judgement["result"],
                        "extracted_value": finding.extracted_params["extracted_value"],
                        "required_value": finding.extracted_params.get("required_value", 1.2),
                        "difference": finding.extracted_params.get("difference", 0),
                        "severity": finding.judgement.get("severity", "major"),
                        "explanation": finding.explanation[:120],
                        "confidence": r.confidence,
                        "confidence_tier": _confidence_tier(r.confidence),
                    })

            def _pre_execute(func, e):
                """执行前应用阈值覆盖（D1-T4）"""
                tv, unit, op = _resolve_threshold(func, _effective_types_from_data)
                func.threshold = tv
                func.unit = unit
                func.operator = op

            _rule_runner(entities, func_ids, lambda cid: (None, "", ">="), _evaluate,
                         pre_execute=_pre_execute)

            # P70: requires_global_context 函数全局聚合判定
            # P75 修复：无匹配实体 → PASS
            for func in global_funcs:
                if func.category.value != "exist":
                    continue
                func_targets = set(func.target_entities) if func.target_entities else set()
                if not func_targets:
                    continue
                matching = [e for e in entities if e.get("type", "") in func_targets]
                if not matching:
                    continue  # P75: 无匹配 → PASS
                count = len(matching)
                evaluated_funcs.add(func.func_id)
                clause_results[func.clause_id] += 1
                if count < func.threshold:
                    details.append({
                        "entity_id": "",
                        "entity_type": ",".join(func_targets),
                        "clause_id": func.clause_id,
                        "clause_title": func.name,
                        "func_id": func.func_id,
                        "result": "FAIL",
                        "extracted_value": float(count),
                        "required_value": float(func.threshold),
                        "difference": float(count - func.threshold),
                        "explanation": f"全局共检出{count}个，要求≥{func.threshold}",
                        "severity": "critical",
                        "confidence": 1.0,
                        "confidence_tier": "confirmed",
                    })

            # 缺失检查
            # 仅当函数的目标实体类型与图纸实体类型有交集时才执行缺失检查
            entity_types_in_drawing = set(e.get("type", "") for e in entities)
            for func in registry_funcs:
                if func.category.value != "exist":
                    continue
                # 跳过：目标实体类型与图纸实体类型无交集
                func_targets = set(func.target_entities) if func.target_entities else set()
                if func_targets and not func_targets.intersection(entity_types_in_drawing):
                    continue
                has_match = any(func.matches(e) for e in entities)
                if not has_match:
                    evaluated_funcs.add(func.func_id)
                    r = _get_fr().execute_with_timeout(func, None)
                    if r is not None and r.result != "PASS":
                        clause = {
                            "standard": "GB50016",
                            "clause_id": func.clause_id,
                            "title": func.name,
                            "text": func.description,
                            "category": func.category.value,
                        }
                        finding = _get_aa().build_finding(r, clause, {}, entities[:5])
                        details.append({
                            "entity_id": "",
                            "entity_type": "missing",
                            "clause_id": finding.clause.get("clause_id", ""),
                            "clause_title": finding.clause.get("title", ""),
                            "func_id": func.func_id,
                            "result": finding.judgement["result"],
                            "severity": "critical",
                            "extracted_value": 0.0,
                            "required_value": finding.extracted_params.get("required_value", 1.0),
                            "difference": -finding.extracted_params.get("required_value", 1.0),
                            "explanation": finding.explanation[:120],
                            "confidence": r.confidence,
                            "confidence_tier": _confidence_tier(r.confidence),
                        })

            return clause_results, details, evaluated_funcs

        # 获取当前事件循环，必须在 run_in_executor 调用之前
        loop = asyncio.get_event_loop()
        registry_funcs = _get_fr().list_all()

        try:
            clause_results, details, evaluated_funcs_from_data = await loop.run_in_executor(
                _get_pool(), _do_clustering_from_data, entities
            )
        except Exception as e:
            _get_rq().fail(task_id, str(e))
            raise

        # registry_funcs 在 _do_clustering_from_data 内部已重新 list_all，
        # 这里重新获取供后续 total_checks 统计使用
        registry_funcs = _get_fr().list_all()

        # T3: 前室类条款互斥兜底——同一实体最多保留一条面积 finding
        details = _dedupe_lobby_area_findings(details)

        elapsed = int((time.time() - start) * 1000)
        entity_types = Counter(e["type"] for e in entities)
        violation_count = Counter(d["clause_id"] for d in details)

        # ── P0-2: 规则可达性（coverage）统计 ──
        # _do_clustering_from_data 现在返回 evaluated_funcs（P0-2 补齐）
        evaluated_func_ids = evaluated_funcs_from_data
        applicable_func_ids = set()
        for f in registry_funcs:
            if getattr(f, "requires_global_context", False):
                continue
            if not f.target_entities:
                applicable_func_ids.add(f.func_id)
            elif _is_prereq_missing(f, entity_types, entities):
                continue
            elif any(f.matches(e) for e in entities):
                # P0-1: 用 matches()（含类型别名归并），与 /review 同口径
                applicable_func_ids.add(f.func_id)
        evaluated_count = len(evaluated_func_ids)
        applicable_count = len(applicable_func_ids)
        coverage_ratio = round(evaluated_count / applicable_count, 3) if applicable_count else 0.0
        # P8: 未判定规则原因明细（与 /review 主路径同口径）
        unevaluated = []
        for fid in sorted(applicable_func_ids - evaluated_func_ids):
            f = _get_fr().get(fid)
            if f is None:
                continue
            reason = "data_missing"
            detail = "图纸中匹配实体存在，但缺少判定所需属性（宽度/面积/楼层等）"
            if fid in ("DIM-004", "DIM-012", "ACCESS-004"):
                reason = "guard_closed"
                detail = "走廊净宽判定需闭合空间（closed=True），当前走廊为扫描线碎片"
            elif fid in ("DIM-001", "DIM-020", "DIM-025", "DIM-026", "ACCESS-014", "ACCESS-015"):
                reason = "guard_subtype"
                detail = "楼梯宽度判定仅对 stair/staircase 生效，room 带 staircase subtype 已排除"
            unevaluated.append({"func_id": fid, "reason": reason, "detail": detail})
        all_types_in_drawing = set(entity_types.keys())
        referenced_types = set()
        for f in registry_funcs:
            if f.target_entities:
                referenced_types.update(f.target_entities)
        unrecognized_types = sorted(all_types_in_drawing - referenced_types)
        insufficient_evidence = evaluated_count == 0 and len(entities) > 0

        total_score = 100.0
        if len(entities) > 0 and len(details) > 0:
            # T1: low 级区域提示不计入扣分（同 /review 主路径）
            violation_deduction = sum(5.0 for d in details if d.get("severity") != "low")
            critical_count = sum(1 for d in details if d.get("severity") == "critical")
            major_count = sum(1 for d in details if d.get("severity") == "major")
            total_score = max(0, 100.0 - violation_deduction - critical_count * 10 - major_count * 3)
        if insufficient_evidence:
            total_score = 0.0

        avg_confidence = 1.0
        confidences = [d.get("confidence", 1.0) for d in details if "confidence" in d]
        if confidences:
            avg_confidence = sum(confidences) / len(confidences)

        tier_counts = {"confirmed": 0, "suspected": 0, "needs_review": 0}
        for d in details:
            tier = d.get("confidence_tier", _confidence_tier(d.get("confidence", 1.0)))
            tier_counts[tier] = tier_counts.get(tier, 0) + 1

        structured_summary = _build_structured_summary(details)

        # D1-T4: 构造标准集元数据（用于 response_data）
        from src.baa_engine.standards import ScaleContext as _SCtx

        try:
            _std_ctx = _SCtx.create(standard_set_code)
            _std_obj = _std_ctx.standard_set
            std_name = _std_obj.name if _std_obj else standard_set_code
            std_ver = _std_obj.version if _std_obj else ""
        except Exception:
            std_name, std_ver = standard_set_code, ""

        response_data = {  # assignment
            "status": "success",  # 字段
            "summary": {  # 字段
                "total_entities": len(entities),  # 字段
                "entity_types": dict(entity_types),  # 字段
                "total_checks": len(entities) * len(registry_funcs),  # 字段
                "violations": len(details),  # 字段
                "violation_by_clause": dict(violation_count.most_common(10)),  # 字段
                "score": total_score,  # P0-2
                "avg_confidence": round(avg_confidence, 2),  # P61
                "confidence_tier_counts": tier_counts,  # P61
                "coverage": {  # P0-2: 规则可达性
                    "evaluated_rules": evaluated_count,
                    "applicable_rules": applicable_count,
                    "ratio": coverage_ratio,
                    "insufficient_evidence": insufficient_evidence,
                    "unrecognized_types": unrecognized_types,
                    # P8: 未判定规则原因明细（诊断信息，不改变判定行为）
                    "unevaluated": unevaluated,
                },
            },  # code
            "details": details[:100],  # 字段
            "building_type": building_type,  # 字段
            "processing_time_ms": elapsed,  # 字段
            # D1-T4: 返回所用标准集信息（前端报告页显示）
            "standard_set_code": standard_set_code,
            "standard_set_name": std_name,
            "standard_set_version": std_ver,
        }  # code

        # ── 生成修正建议（支持规则/LLM/混合模式） ──────────────
        try:
            correction_mode = os.environ.get("BAA_CORRECTION_MODE", "rule")

            review_result_for_correction = {
                "findings": [
                    {
                        "entity_id": d["entity_id"],
                        "entity_type": d["entity_type"],
                        "clause_id": d["clause_id"],
                        "clause_title": d["clause_title"],
                        "extracted_value": d["extracted_value"],
                        "required_value": d["required_value"],
                        "difference": d["difference"],
                    }
                    for d in details
                ]
            }

            if correction_mode == "rule":
                from src.baa_engine.correction_engine import CorrectionEngine

                ce = CorrectionEngine()
                corrections = ce.generate_for_result(review_result_for_correction)
            else:
                from src.baa_engine.llm_correction import LLMCorrectionEngine

                llm_engine = LLMCorrectionEngine(mode=correction_mode)
                corrections = llm_engine.generate_for_result(review_result_for_correction)

            response_data["corrections"] = corrections
            response_data["raw_result"] = {
                "elements": [],
                "details": details,
                "corrections": corrections,
                "summary": response_data.get("summary", {}),
            }
        except Exception:
            response_data["corrections"] = []
            response_data["raw_result"] = {"elements": [], "details": details}  # 操作

    except Exception as outer_e:
        _get_rq().fail(task_id, str(outer_e))
        raise

    # 标记任务完成
    _get_rq().complete(task_id, response_data)
    response_data["queue_info"] = {
        "task_id": task_id,
        "queue_position": queue_position,
    }
    # P69: 顶层 task_id 供前端 PDF 按钮直接使用
    response_data["task_id"] = task_id

    # ── 保存审查历史到数据库 ────────────────────────────────
    try:
        from .review_history import save_review_result

        review_id = task_id or str(uuid.uuid4())
        drawing_name = body.get("drawing_name", body.get("filename", "from-data"))
        # P112: 从请求头读取 team_id/project_id
        team_id = request.headers.get("X-Team-Id", "") if request else ""
        project_id = request.headers.get("X-Project-Id", "") if request else ""
        save_review_result(
            review_id, drawing_name, response_data, team_id=team_id, project_id=project_id
        )
    except Exception as e:
        # P120 异常处理全量修复：审查历史入库失败静默吞掉会让用户以为已保存
        _logger.error(
            "[P120] 审查历史入库失败 review_id=%s: %s: %s",
            task_id or review_id,
            type(e).__name__,
            e,
        )

    return response_data  # return


# ── P45 热工性能 K 值计算 ──────────────────────────────────


@router.post("/thermal/k-value")  # function call
async def compute_thermal_k(  # code
    body: dict,
    api_key: str = Depends(verify_api_key),
):
    """P45 热工性能 K 值计算

    输入：构件类型(compType)、保温材料(material)、厚度(mm)、气候带(climate)
    返回：K值、阈值对比、建议厚度
    """
    comp_type = body.get("compType", "exterior_wall")
    material_key = body.get("material", "rockwool")
    thickness_mm = body.get("thicknessMm", 50)
    climate = body.get("climate", "severe_cold")

    if comp_type not in THERMAL_THRESHOLDS["severe_cold"]:
        comp_type = "exterior_wall"
    if material_key not in THERMAL_MATERIALS:
        material_key = "rockwool"
    if climate not in THERMAL_THRESHOLDS:
        climate = "severe_cold"
    if not isinstance(thickness_mm, (int, float)) or thickness_mm <= 0:
        thickness_mm = 50

    mat = THERMAL_MATERIALS[material_key]
    d_m = thickness_mm / 1000.0
    R = 1.0 / HI + d_m / mat["lambda"] + 1.0 / HO
    K = 1.0 / R
    threshold = THERMAL_THRESHOLDS[climate][comp_type]
    passed = K <= threshold

    result = {
        "status": "success",
        "K": round(K, 4),
        "R": round(R, 3),
        "threshold": threshold,
        "passed": passed,
        "compType": comp_type,
        "material": mat["name"],
        "lambda": mat["lambda"],
        "thicknessMm": thickness_mm,
        "climate": climate,
    }

    if not passed:
        # 反算当前材料满足要求所需的最小厚度
        R_needed = 1.0 / threshold
        d_needed_m = (R_needed - 1.0 / HI - 1.0 / HO) * mat["lambda"]
        d_needed_mm = max(0, d_needed_m * 1000)
        result["requiredThicknessMm"] = round(d_needed_mm, 1)
        result["additionalThicknessMm"] = round(max(0, d_needed_mm - thickness_mm), 1)

    return result


@router.post("/reconstruct")  # function call
async def reconstruct(  # code
    request: Request,
    body: dict,  # 操作
    api_key: str = Depends(verify_api_key),  # function call
):  # code
    """BIM 重构（需授权验证）

    将已解析的审查结果重构为 IFC 格式的 BIM 模型文件。
    需要有效的 auth_token（通过支付获取）。
    """
    file_id = body.get("file_id", "")  # function call
    auth_token = body.get("auth_token", "")  # function call

    # ── 验证授权 ────────────────────────────────────────────
    auth_payload = verify_auth_token(auth_token)  # function call
    if auth_payload is None:  # check: value is None
        raise HTTPException(  # 抛出异常
            status_code=402,  # assignment
            detail={  # assignment
                "status": "error",  # 字段
                "error_code": "AUTH_FAILED",  # 字段
                "message": "支付授权验证失败，请确认订单已支付",  # 字段
            },  # code
        )  # code

    # ── 检查 file_id 是否存在 ───────────────────────────────
    file_path = get_file_path(file_id)  # function call
    if not file_path:  # check: negated condition
        raise HTTPException(  # 抛出异常
            status_code=404,  # assignment
            detail={  # assignment
                "status": "error",  # 字段
                "error_code": "FILE_NOT_FOUND",  # 字段
                "message": f"文件不存在: {file_id}",  # 字段
            },  # code
        )  # code

    # ── 执行重构（暂返回 mock 数据） ─────────────────────────
    order_id = f"baa-order-{uuid.uuid4().hex[:8]}"  # function call
    model_path = MODELS_DIR / order_id  # assignment
    model_path.mkdir(parents=True, exist_ok=True)  # function call
    (model_path / "model.ifc").write_text(  # 写入模型文件
        f"# Mock IFC file for order {order_id}\n"  # code
        f"# Generated from file: {file_id}\n"  # code
    )  # code

    base_url = str(app.root_path) if app.root_path else "http://localhost:8000"  # function call

    return {  # return: dict
        "status": "success",  # 字段
        "order_id": body.get("order_id", ""),  # 字段
        "baa_order_id": order_id,  # 字段
        "model_url": f"{base_url}/models/{order_id}/model.ifc",  # 字段
        "elements_count": 40,  # 字段
        "processing_time_ms": 15000,  # 字段
        "file_size_mb": 2.5,  # 字段
        "valid_until": (datetime.utcnow() + timedelta(days=30)).isoformat() + "Z",  # 字段
    }  # code


@router.get("/order/{order_id}")  # function call
async def get_order(  # code
    request: Request,
    order_id: str,  # 操作
    api_key: str = Depends(verify_api_key),  # function call
):  # code
    """订单状态查询

    查询 BIM 重构订单的处理状态和结果下载链接。
    """
    order_dir = MODELS_DIR / order_id  # assignment
    if not order_dir.exists():  # check: negated condition
        raise HTTPException(  # 抛出异常
            status_code=404,  # assignment
            detail={  # assignment
                "status": "error",  # 字段
                "error_code": "ORDER_NOT_FOUND",  # 字段
                "message": "订单不存在",  # 字段
            },  # code
        )  # code

    model_file = order_dir / "model.ifc"  # assignment
    if model_file.exists():  # condition: model_file.exists():
        return {  # return: dict
            "status": "completed",  # 字段
            "order_id": order_id,  # 字段
            "progress": 100,  # 字段
            "model_url": f"/models/{order_id}/model.ifc",  # 字段
            "file_size_mb": round(model_file.stat().st_size / 1024 / 1024, 2),  # 字段
        }  # code
    else:  # 否则
        return {  # return: dict
            "status": "processing",  # 字段
            "order_id": order_id,  # 字段
            "progress": 50,  # 字段
            "estimated_remaining_ms": 15000,  # 字段
        }  # code


# ── P73: 多Sheet 多区域图纸审查 ───────────────────────────
@router.post("/review-multi-sheet", tags=["Review"])
async def review_multi_sheet(
    request: Request,
    file: UploadFile = File(...),
    building_type: str = Query("civil", description="建筑类型: civil(民用) / industrial(工业)"),
    building_types: Optional[List[str]] = Query(None, description="多建筑类型列表"),
    standard: str = Query("GB 50016-2014", description="规范标准"),
    webhook_url: Optional[str] = Query(None, description="P71: 审查完成后 POST 到此 URL"),
    webhook_type: str = Query("generic", description="P71: generic | feishu | dingtalk"),
    api_key: str = Depends(verify_api_key),
):
    """P73: 多Sheet/多区域图纸独立审查

    上传 DXF/DWG 文件后，自动检测 Layout/Block 引用（Sheet 分区），
    每个 Sheet 独立走审查流程，结果聚合为项目级报告。

    返回:
    - project_summary: 项目级汇总（总违规、总实体等）
    - sheets: 每个 Sheet 的独立审查结果
    - structured_summary: 项目级结构化摘要
    """
    filename = file.filename or "unknown"
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""

    if ext not in SUPPORTED_FORMATS:
        raise HTTPException(
            status_code=400,
            detail={
                "status": "error",
                "error_code": "UNSUPPORTED_FORMAT",
                "message": f"不支持的文件格式: {ext}",
            },
        )

    content = await file.read()
    if len(content) > MAX_FILE_SIZE:
        raise HTTPException(
            status_code=400,
            detail={
                "status": "error",
                "error_code": "FILE_TOO_LARGE",
                "message": f"文件过大（{len(content)/1024/1024:.1f}MB），最大{MAX_FILE_SIZE_MB}MB",
            },
        )

    file_id = generate_file_id()
    file_path = store_file(content, file_id, ext)
    start = time.time()
    loop = asyncio.get_event_loop()

    # ── 排队 ──────────────────────────────────────────────
    task_obj, task_id, queue_position = await _get_rq().wait_and_dequeue(
        file_id, webhook_url=webhook_url, webhook_type=webhook_type
    )
    if task_obj is None:
        from src.baa_engine.observability import REVIEW_ERRORS

        REVIEW_ERRORS.labels(code="QUEUE_TIMEOUT").inc()
        return {
            "status": "error",
            "error_code": "QUEUE_TIMEOUT",
            "message": "排队超时（超过300秒），请稍后重试",
            "file_id": file_id,
        }

    try:
        # Step 1: 图纸解析（启用 detect_sheets=True）
        _get_rq().update_progress(task_id, 10.0)
        result = await loop.run_in_executor(
            _get_pool(),
            lambda: _get_dp().parse(str(file_path), file_id, detect_sheets=True),
        )
        if not result.success:
            _get_rq().fail(task_id, result.error)
            return {
                "status": "error",
                "error_code": "PARSE_FAILED",
                "message": f"图纸解析失败: {result.error}",
                "file_id": file_id,
            }

        # 坐标尺度爆炸门禁：几何损坏（归一化后 LINE 分布异常）不可审查。
        # 本路径此前不查 corrupt；仅按几何证据拦截（另一审查路径 :498 的
        # any-corrupt 口径保持不变；DWG 文件头误判已在解析层魔数分支修复）。
        _geom_corrupt = getattr(result, "corrupt", {}) or {}
        if isinstance(_geom_corrupt, dict) and _geom_corrupt.get("geometry"):
            _reason = _geom_corrupt.get("reason", "坐标尺度异常，图纸疑似损坏")
            _get_rq().fail(task_id, _reason)
            return {
                "status": "error",
                "error_code": "CORRUPT_FILE",
                "message": _reason,
                "corrupt": _geom_corrupt,
                "file_id": file_id,
            }

        _effective_types = building_types if building_types else [building_type]

        # Step 2: 主图（ModelSpace）审查
        _get_rq().update_progress(task_id, 30.0)
        sheet_results = []

        # ── 主图审查 ────────────────────────────────────
        def _do_main_review(primitives, dims):
            """执行主审查流程。"""
            semantic = _get_sa().analyze(primitives, dims, building_type=building_type)
            entities = semantic.get("entities", [])

            # 跑规范判定（复用 _do_clustering 逻辑简化版）
            from src.baa_engine.spec_repository import SpecRepository
            from collections import Counter

            repo = SpecRepository()
            clause_results = Counter()
            details = []
            registry_funcs = _get_fr().list_all()
            global_funcs = [
                f for f in registry_funcs if getattr(f, "requires_global_context", False)
            ]

            def get_strict_threshold(clause_id: str) -> tuple:
                """获取条款严格模式阈值。"""
                worst_val, worst_unit, worst_op = None, None, None
                for bt in _effective_types:
                    v, u, o = repo.get_threshold(clause_id, bt)
                    if worst_val is None or v > worst_val:
                        worst_val, worst_unit, worst_op = v, u, o
                return worst_val, worst_unit, worst_op

            for e in entities:
                for func in [
                    f for f in registry_funcs if not getattr(f, "requires_global_context", False)
                ]:
                    tv, u, op = get_strict_threshold(func.clause_id)
                    func.threshold = tv
                    func.unit = u
                    func.operator = op
                    r = _get_fr().execute_with_timeout(func, e)
                    if r is None:
                        continue
                    clause_results[func.clause_id] += 1
                    if r.result != "PASS":
                        clause = {
                            "standard": standard,
                            "clause_id": func.clause_id,
                            "title": func.name,
                            "text": func.description,
                            "category": func.category.value,
                        }
                        f = _get_aa().build_finding(r, clause, e, entities[:5])
                        details.append(
                            {
                                "entity_id": e.get("id", e.get("type", "")),
                                "entity_type": e["type"],
                                "clause_id": func.clause_id,
                                "clause_title": func.name,
                                "func_id": func.func_id,
                                "result": f.judgement["result"],
                                "extracted_value": f.extracted_params["extracted_value"],
                                "required_value": f.extracted_params.get("required_value", 1.2),
                                "difference": f.extracted_params.get("difference", 0),
                                "severity": f.judgement.get("severity", "major"),
                                "explanation": f.explanation[:120],
                                "confidence": r.confidence,
                                "confidence_tier": _confidence_tier(r.confidence),
                            }
                        )

            # 全局函数
            # P75 修复：无匹配实体 → PASS
            for func in global_funcs:
                if func.category.value != "exist":
                    continue
                func_targets = set(func.target_entities) if func.target_entities else set()
                if not func_targets:
                    continue
                matching = [e for e in entities if e.get("type", "") in func_targets]
                if not matching:
                    continue  # P75: 无匹配 → PASS
                count = len(matching)
                clause_results[func.clause_id] += 1
                if count < func.threshold:
                    details.append(
                        {
                            "entity_id": "",
                            "entity_type": ",".join(func_targets),
                            "clause_id": func.clause_id,
                            "clause_title": func.name,
                            "func_id": func.func_id,
                            "result": "FAIL",
                            "extracted_value": float(count),
                            "required_value": float(func.threshold),
                            "difference": float(count - func.threshold),
                            "explanation": f"全局共检出{count}个，要求≥{func.threshold}",
                            "severity": "critical",
                            "confidence": 1.0,
                            "confidence_tier": "confirmed",
                        }
                    )

            # 缺失检查
            entity_types_in_drawing = set(e.get("type", "") for e in entities)
            for func in registry_funcs:
                if func.category.value != "exist":
                    continue
                func_targets = set(func.target_entities) if func.target_entities else set()
                if func_targets and not func_targets.intersection(entity_types_in_drawing):
                    continue
                has_match = any(func.matches(e) for e in entities)
                if not has_match:
                    r = _get_fr().execute_with_timeout(func, None)
                    if r is not None and r.result != "PASS":
                        clause = {
                            "standard": standard,
                            "clause_id": func.clause_id,
                            "title": func.name,
                            "text": func.description,
                            "category": func.category.value,
                        }
                        f = _get_aa().build_finding(r, clause, {}, entities[:5])
                        details.append(
                            {
                                "entity_id": "",
                                "entity_type": "missing",
                                "clause_id": f.clause.get("clause_id", ""),
                                "clause_title": f.clause.get("title", ""),
                                "func_id": f.clause.get("func_id", ""),
                                "result": f.judgement.get("result", "FAIL"),
                                "severity": f.judgement.get("severity", "critical"),
                                "extracted_value": f.extracted_params.get("extracted_value", 0.0),
                                "required_value": f.extracted_params.get("required_value", 1.0),
                                "difference": -(
                                    f.extracted_params.get("required_value", 1.0) or 1.0
                                ),
                                "explanation": f.explanation[:120],
                                "confidence": r.confidence,
                                "confidence_tier": _confidence_tier(r.confidence),
                            }
                        )

            return {
                "name": "主图 (ModelSpace)",
                "entities": entities,
                "details": details,
                "clause_results": dict(clause_results),
                "entity_count": len(entities),
                "violation_count": len(details),
            }

        main_result = await loop.run_in_executor(
            _get_pool(), _do_main_review, result.primitives, result.dimensions
        )
        sheet_results.append(main_result)
        _get_rq().update_progress(task_id, 60.0)

        # Step 3: 各 Sheet 独立审查
        if result.sheets:
            for sheet in result.sheets:

                def _do_sheet_review(sheet_entities, sheet_dims):
                    """执行 Sheet 级别审查。"""
                    semantic = _get_sa().analyze(
                        sheet_entities, sheet_dims, building_type=building_type
                    )
                    entities = semantic.get("entities", [])

                    from src.baa_engine.spec_repository import SpecRepository
                    from collections import Counter

                    repo = SpecRepository()
                    clause_results = Counter()
                    details = []
                    registry_funcs = _get_fr().list_all()

                    def get_strict_threshold(clause_id: str) -> tuple:
                        """获取条款严格模式阈值。"""
                        worst_val, worst_unit, worst_op = None, None, None
                        for bt in _effective_types:
                            v, u, o = repo.get_threshold(clause_id, bt)
                            if worst_val is None or v > worst_val:
                                worst_val, worst_unit, worst_op = v, u, o
                        return worst_val, worst_unit, worst_op

                    for e in entities:
                        for func in registry_funcs:
                            if getattr(func, "requires_global_context", False):
                                continue
                            tv, u, op = get_strict_threshold(func.clause_id)
                            func.threshold = tv
                            func.unit = u
                            func.operator = op
                            r = _get_fr().execute_with_timeout(func, e)
                            if r is None:
                                continue
                            clause_results[func.clause_id] += 1
                            if r.result != "PASS":
                                clause = {
                                    "standard": standard,
                                    "clause_id": func.clause_id,
                                    "title": func.name,
                                    "text": func.description,
                                    "category": func.category.value,
                                }
                                f = _get_aa().build_finding(r, clause, e, entities[:5])
                                details.append(
                                    {
                                        "entity_id": e.get("id", e.get("type", "")),
                                        "entity_type": e["type"],
                                        "clause_id": func.clause_id,
                                        "clause_title": func.name,
                                        "func_id": func.func_id,
                                        "result": f.judgement["result"],
                                        "extracted_value": f.extracted_params["extracted_value"],
                                        "required_value": f.extracted_params.get(
                                            "required_value", 1.2
                                        ),
                                        "difference": f.extracted_params.get("difference", 0),
                                        "severity": f.judgement.get("severity", "major"),
                                        "explanation": f.explanation[:120],
                                        "confidence": r.confidence,
                                        "confidence_tier": _confidence_tier(r.confidence),
                                    }
                                )

                    return {
                        "name": sheet["name"],
                        "entities": entities,
                        "details": details,
                        "clause_results": dict(clause_results),
                        "entity_count": len(entities),
                        "violation_count": len(details),
                    }

                sr = await loop.run_in_executor(
                    _get_pool(),
                    _do_sheet_review,
                    sheet["primitives"],  # 保持原始对象，analyze() 需要 .layer 等属性
                    sheet["dimensions"],
                )
                sheet_results.append(sr)

        _get_rq().update_progress(task_id, 90.0)

        # Step 4: 聚合项目级报告
        total_entities = sum(s["entity_count"] for s in sheet_results)
        total_violations = sum(s["violation_count"] for s in sheet_results)
        all_details = []
        for sr in sheet_results:
            for d in sr["details"]:
                all_details.append({**d, "sheet": sr["name"]})

        elapsed_ms = round((time.time() - start) * 1000, 1)
        violations_by_severity = {"critical": 0, "major": 0, "minor": 0}
        for d in all_details:
            sev = d.get("severity", "minor")
            if sev in violations_by_severity:
                violations_by_severity[sev] += 1

        project_summary = {
            "project_id": file_id,
            "sheet_count": len(sheet_results),
            "total_entities": total_entities,
            "total_violations": total_violations,
            "violations_by_severity": violations_by_severity,
            "compliance_rate": round(1 - total_violations / max(total_entities, 1), 3),
            "processing_time_ms": elapsed_ms,
            "file_id": file_id,
            "standard": standard,
            "building_type": building_type,
        }

        structured_summary = _build_structured_summary(all_details)

        response = {
            "status": "success",
            "task_id": task_id,
            "review_id": task_id,
            "file_id": file_id,
            "project_summary": project_summary,
            "sheets": [
                {
                    "name": s["name"],
                    "entity_count": s["entity_count"],
                    "violation_count": s["violation_count"],
                    "violations": s["details"],
                    "entity_count_detail": len(s.get("entities", [])),
                }
                for s in sheet_results
            ],
            "summary": {
                "total_entities": total_entities,
                "total_checks": total_violations,
                "total_violations": total_violations,
                "pass_rate": round(1 - total_violations / max(total_entities, 1), 3),
                "violations_by_severity": violations_by_severity,
            },
            "details": all_details,
            "structured_summary": structured_summary,
            "queue_info": {"task_id": task_id, "queue_position": queue_position},
            "processing_time_ms": elapsed_ms,
        }

        # 写入持久化缓存
        _get_pc().set(
            make_cache_key(file_id, standard, building_type), response, "multi_sheet_review"
        )
        return response

    except Exception as e:
        raise
    finally:
        try:
            os.unlink(str(file_path))
        except Exception as e:
            # P120 异常处理全量修复：文件清理失败不应遮蔽主异常，仅 warning
            _logger.warning(
                "[P120] 临时文件清理失败: %s: %s",
                type(e).__name__,
                e,
            )


# ── 图纸渲染 ──────────────────────────────────────────────
