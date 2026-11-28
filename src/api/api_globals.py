"""
API 共享全局变量与工具函数

用于 baa_api.py 和各子路由模块（collab_routes.py, admin_routes.py 等）
之间共享状态，避免循环依赖。
"""

from __future__ import annotations  # noqa: F401
import os
import uuid
from pathlib import Path
from typing import Optional, List, Dict, Set
from concurrent.futures import ThreadPoolExecutor
from fastapi import HTTPException, Request, Header, Query, Depends

from src.baa_engine.rate_limit import get_rate_limiter, rate_limit_enabled

# ── 显式导出：确保 from ... import * 能导入以下划线开头的共享变量
__all__ = [
    "PROJECT_ROOT",
    "DATA_DIR",
    "MODELS_DIR",
    "_tasks",
    "_webhooks",
    "_persistent_cache",
    "_review_cache",
    "_REVIEW_CACHE_MAX",
    "SUPPORTED_FORMATS",
    "MAX_FILE_SIZE_MB",
    "MAX_FILE_SIZE",
    "VISION_ENABLED",
    "_api_key",
    "API_KEYS",
    "AUTH_SECRETS",
    "MAX_CONCURRENT_REVIEWS",
    "_drawing_parser",
    "_semantic_analyzer",
    "_func_registry",
    "_attribution_analyzer",
    "_spec_repo",
    "_feedback_manager",
    "_learning_engine",
    "_review_queue",
    "_review_semaphore",
    "ENGINE_THREAD_POOL",
    "verify_api_key",
    "require_scope",
    "get_file_path",
    "require_admin",
    "generate_file_id",
    "store_file",
]

# ── 项目路径 ──────────────────────────────────────────────
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent  # src/../
import sys

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

DATA_DIR = Path(os.getenv("BAA_DATA_DIR", str(PROJECT_ROOT / "data")))
FILES_DIR = DATA_DIR / "files"
MODELS_DIR = DATA_DIR / "models"
DATA_DIR.mkdir(parents=True, exist_ok=True)
FILES_DIR.mkdir(parents=True, exist_ok=True)
MODELS_DIR.mkdir(parents=True, exist_ok=True)

# ── 异步任务存储 ──────────────────────────────────────────
_tasks: Dict[str, dict] = {}
_webhooks: Dict[str, dict] = {}

# ── 审查结果缓存 ──────────────────────────────────────────
from src.baa_engine.cache import get_cache, make_cache_key

_persistent_cache = get_cache()
_review_cache: Dict[str, dict] = {}
_REVIEW_CACHE_MAX = 100

# ── 文件格式与大小限制 ──────────────────────────────────
SUPPORTED_FORMATS: Set[str] = {"dxf", "dwg"}
MAX_FILE_SIZE_MB = 50
MAX_FILE_SIZE = MAX_FILE_SIZE_MB * 1024 * 1024

# ── 视觉/感知层开关（Roadmap v4 T-A1：默认关闭，止损感知路线） ──
# YOLO/分割等光栅视觉方案在真实图纸上 mAP≈0（P84 已确认不可行），生产主干
# 已改走矢量原生解析。此开关默认 False，仅在研究/专项验证时通过环境变量
# BAA_VISION_ENABLED=true 临时开启。
VISION_ENABLED: bool = os.getenv("BAA_VISION_ENABLED", "false").strip().lower() in (
    "1",
    "true",
    "yes",
    "on",
)

# ── API 密钥 ──────────────────────────────────────────────
API_KEYS: Set[str] = set()
_api_key = os.getenv("BAA_API_KEY", "")
if _api_key:
    API_KEYS.add(_api_key)

# ── 认证密钥 ──────────────────────────────────────────────
AUTH_SECRETS: List[str] = [
    s.strip() for s in os.getenv("BAA_AUTH_SECRET", "").split(",") if s.strip()
]
if not AUTH_SECRETS:
    AUTH_SECRETS = ["baa-dev-secret-change-in-production"]

# ── 线程池 ────────────────────────────────────────────────
ENGINE_THREAD_POOL = ThreadPoolExecutor(
    max_workers=min(8, (os.cpu_count() or 4) * 2),
    thread_name_prefix="baa-engine",
)

# ── 引擎引用（由 lifespan 预热加载） ──────────────────────
_drawing_parser = None
_semantic_analyzer = None
_func_registry = None
_attribution_analyzer = None
_spec_repo = None
_feedback_manager: Optional["FeedbackManager"] = None  # noqa: F821
_learning_engine: Optional["LearningEngine"] = None  # noqa: F821


def get_key_manager():
    """获取 API 密钥管理器（懒加载）"""
    from src.baa_engine.api_key_manager import get_key_manager as _get_km

    return _get_km()


def generate_file_id() -> str:
    """生成唯一文件标识符"""
    return f"baa-file-{uuid.uuid4().hex[:12]}"


def store_file(content: bytes, file_id: str, extension: str) -> Path:
    """保存上传文件到磁盘"""
    path = FILES_DIR / f"{file_id}.{extension}"
    path.write_bytes(content)
    return path


def get_file_path(file_id: str) -> Optional[Path]:
    """根据文件 ID 查找已存储的图纸文件"""
    for ext in SUPPORTED_FORMATS:
        path = FILES_DIR / f"{file_id}.{ext}"
        if path.exists():
            return path
    return None


def extract_api_key(
    authorization: str = Header("", description="Bearer API Key"),
    api_key: str = Query("", description="API Key (alternative to Bearer header)"),
) -> str:
    """从 Authorization Header 或 Query 参数中提取 API Key

    优先使用 Authorization: Bearer <key> 格式的 Header。
    Query 参数 ?api_key=xxx 作为 fallback（兼容 Swagger UI 调试）。
    """
    if authorization and authorization.startswith("Bearer "):
        return authorization[7:]
    return api_key


def _enforce_rate_limit(key_info: dict) -> None:
    """T-C2：跨副本一致的分布式限流（存储层原子计数，非进程内状态）。

    - 环境变量 admin 通道（__env__）不限流，保持既有语义
    - 存储不可用时 fail-open（不阻断业务），仅告警
    """
    if not rate_limit_enabled():
        return
    key_id = key_info.get("key_id") or ""
    if not key_id or key_id == "__env__":
        return

    from src.baa_engine.api_key_manager import DEFAULT_RATE_LIMIT

    perm = key_info.get("permission", "limited")
    limit = DEFAULT_RATE_LIMIT.get(perm, 10)
    result = get_rate_limiter().check_and_consume(f"key:{key_id}", limit)
    if not result.allowed:
        from src.baa_engine.observability import RATE_LIMIT_REJECTED

        RATE_LIMIT_REJECTED.inc()
        raise HTTPException(
            status_code=429,
            detail={
                "status": "error",
                "error_code": "RATE_LIMITED",
                "message": f"请求过于频繁（{limit} 次/分钟），请 {result.retry_after}s 后重试",
                "limit": result.limit,
                "retry_after": result.retry_after,
            },
            headers={"Retry-After": str(result.retry_after)},
        )


def _anonymous_allowed() -> bool:
    """T-C4：匿名放行默认关闭，仅在显式配置 BAA_ALLOW_ANONYMOUS=1 时允许。

    未配置任何密钥的部署（API_KEYS 为空）不再默认放行匿名请求，
    避免生产环境忘配密钥导致接口裸奔。
    """
    return os.getenv("BAA_ALLOW_ANONYMOUS", "0").strip().lower() in (
        "1",
        "true",
        "yes",
        "on",
    )


def verify_api_key(api_key: str = Depends(extract_api_key)) -> str:
    """验证 API 密钥（含提取 + 校验 + 限流）

    兼容性：API_KEYS 为空且 BAA_ALLOW_ANONYMOUS=1 时允许匿名访问
    （仅开发/内网场景）；默认匿名不放行（T-C4 安全基线）。
    API_KEYS 非空时：必须提供有效密钥。
    数据库密钥管理优先，其次配置密钥。
    校验通过后按密钥权限执行分布式限流（T-C2）。
    """
    km = get_key_manager()
    key_info = km.validate_key(api_key)
    if key_info and key_info.get("enabled", True):
        _enforce_rate_limit(key_info)
        return api_key
    # API_KEYS 为空：匿名访问（需显式开启 BAA_ALLOW_ANONYMOUS）
    if not API_KEYS and not key_info and _anonymous_allowed():
        return "anonymous"
    if api_key and api_key in API_KEYS:
        return api_key
    raise HTTPException(
        status_code=401,
        detail={
            "status": "error",
            "error_code": "UNAUTHORIZED",
            "message": "无效的API Key",
        },
    )


def require_scope(scope: str):
    """T-C4：细粒度授权依赖。要求密钥拥有指定 scope（或 "*"）。

    鉴权顺序：DB 密钥（含 scope 校验 + 限流）→ 静态配置密钥（视为全权限，
    向后兼容）→ 匿名（仅 BAA_ALLOW_ANONYMOUS=1）。
    """

    def _dep(api_key: str = Depends(extract_api_key)) -> str:
        from src.baa_engine.api_key_manager import has_scope

        km = get_key_manager()
        key_info = km.validate_key(api_key)
        if key_info and key_info.get("enabled", True):
            if not has_scope(key_info, scope):
                raise HTTPException(
                    status_code=403,
                    detail={
                        "status": "error",
                        "error_code": "INSUFFICIENT_SCOPE",
                        "message": f"密钥缺少所需权限范围: {scope}",
                        "required_scope": scope,
                    },
                )
            _enforce_rate_limit(key_info)
            return api_key
        if not API_KEYS and not key_info and _anonymous_allowed():
            return "anonymous"
        if api_key and api_key in API_KEYS:
            return api_key
        raise HTTPException(
            status_code=401,
            detail={
                "status": "error",
                "error_code": "UNAUTHORIZED",
                "message": "无效的API Key",
            },
        )

    return _dep


def require_admin(request: Request, api_key: str = Depends(extract_api_key)) -> str:
    """验证 admin 权限"""
    # 优先使用中间件已注入的 api_key，其次使用依赖注入的密钥
    effective_key = (
        getattr(request.state, "api_key", "") if request is not None else ""
    ) or api_key
    km = get_key_manager()
    key_info = km.validate_key(effective_key)
    if key_info and key_info.get("enabled", True) and key_info.get("permission") == "admin":
        return effective_key
    # 兼容旧逻辑：API_KEYS 为空且匿名放行时允许访问
    if not API_KEYS and _anonymous_allowed():
        return "anonymous"
    if not API_KEYS:
        raise HTTPException(
            status_code=403,
            detail={
                "status": "error",
                "error_code": "FORBIDDEN",
                "message": "未配置密钥，admin 通道不可用（T-C4 关闭匿名默认放行）",
            },
        )
    if effective_key and effective_key in API_KEYS:
        return effective_key
    raise HTTPException(
        status_code=403,
        detail={
            "status": "error",
            "error_code": "FORBIDDEN",
            "message": "需要admin权限",
        },
    )


# ── 审查任务队列 ──────────────────────────────────────────
MAX_CONCURRENT_REVIEWS = 4
from src.baa_engine.task_queue import ReviewQueue  # noqa: E402

_review_queue = ReviewQueue(
    max_concurrent=MAX_CONCURRENT_REVIEWS,
    queue_timeout=300.0,
    namespace=os.getenv("BAA_QUEUE_NAMESPACE", "default"),
)
_review_semaphore = None  # 兼容旧引用，由 baa_api.py 设置
