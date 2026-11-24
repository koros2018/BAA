"""cpolar 隧道域名探针

融入 BAA 后端 API 服务的能力：定期解析 cpolar 服务日志，检测隧道公网域名是否变化。
当 cpolar 免费版在服务重启后分配新的随机域名时，探针自动检测到变化并更新
``BAA_FRONTEND_API_BASE`` 环境变量，使前端加载的 index.html 始终指向当前有效的
公网后端地址，无需重启 BAA 服务。

设计要点：
- 探针作为 asyncio 后台任务在 BAA 应用 lifespan 中启动，随服务生命周期运行。
- 日志目录可通过 ``BAA_CPOLAR_LOG_DIR`` 配置，默认 ``~/.cpolar/logs``。
- 检查间隔可通过 ``BAA_CPOLAR_PROBE_INTERVAL`` 配置（秒），默认 60 秒。
- 首次启动时立即执行一次，之后按间隔轮询。
"""

from __future__ import annotations

import asyncio
import logging
import os
import re
from pathlib import Path
from typing import Optional

logger = logging.getLogger("baa.cpolar_probe")

# cpolar 日志中隧道建立成功的行，例如：
# time="2026-11-24T16:09:35+08:00" level=info msg="[:tunnel server module] Tunnel established at https://25b1df5d.r11.vip.cpolar.cn"
_TUNNEL_RE = re.compile(r"Tunnel established at (https://[^\s\"]+)")


def _default_log_dir() -> Path:
    """解析 cpolar 日志目录。

    优先级：
    1. 环境变量 ``BAA_CPOLAR_LOG_DIR``
    2. ``~/.cpolar/logs``（cpolar 默认）
    """
    configured = os.environ.get("BAA_CPOLAR_LOG_DIR", "").strip()
    if configured:
        return Path(configured)
    return Path.home() / ".cpolar" / "logs"


def _latest_log_file(log_dir: Path) -> Optional[Path]:
    """在日志目录中定位最新的 cpolar 服务日志文件。

    cpolar 按日期轮转日志（如 ``cpolar_service.log.20261124``），
    因此按修改时间取最新文件，兼容跨天轮转。
    """
    if not log_dir.is_dir():
        return None
    candidates = list(log_dir.glob("cpolar_service.log*"))
    if not candidates:
        return None
    # 排除空文件（cpolar 启动时可能创建空日志），优先取有内容的
    candidates.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    for candidate in candidates:
        if candidate.stat().st_size > 0:
            return candidate
    return candidates[0]


def read_current_tunnel_url(log_dir: Optional[Path] = None) -> Optional[str]:
    """从 cpolar 日志中解析最新的隧道公网 URL。

    返回形如 ``https://25b1df5d.r11.vip.cpolar.cn`` 的 URL；未找到时返回 None。
    """
    log_dir = log_dir or _default_log_dir()
    log_file = _latest_log_file(log_dir)
    if log_file is None:
        return None
    try:
        # 读取整个文件并搜索隧道事件。cpolar 日志持续追加心跳（Ping/Pong），
        # 隧道建立事件可能位于文件较早位置，因此需全量搜索而非仅读末尾。
        with open(log_file, "r", encoding="utf-8", errors="replace") as f:
            content = f.read()
        matches = _TUNNEL_RE.findall(content)
        return matches[-1] if matches else None
    except OSError as exc:
        logger.warning("[cpolar-probe] 读取日志失败: %s", exc)
        return None


def update_frontend_api_base(url: str) -> bool:
    """更新 ``BAA_FRONTEND_API_BASE`` 环境变量。

    返回 True 表示值发生变化（需要让前端使用新地址）；False 表示无需更新。
    """
    current = os.environ.get("BAA_FRONTEND_API_BASE", "").strip()
    if current == url:
        return False
    os.environ["BAA_FRONTEND_API_BASE"] = url
    logger.info(
        "[cpolar-probe] 隧道域名已更新: %s -> %s",
        current or "(未设置)",
        url,
    )
    return True


async def probe_loop(stop_event: asyncio.Event) -> None:
    """探针主循环：定期检查 cpolar 隧道域名并更新配置。

    在 BAA 应用 lifespan 中作为后台任务运行，直到 ``stop_event`` 被置位。
    """
    interval = float(os.environ.get("BAA_CPOLAR_PROBE_INTERVAL", "60"))
    log_dir = _default_log_dir()
    logger.info(
        "[cpolar-probe] 探针已启动（日志目录=%s，间隔=%ss）",
        log_dir,
        interval,
    )
    # 首次立即执行
    while True:
        try:
            url = read_current_tunnel_url(log_dir)
            if url:
                update_frontend_api_base(url)
            else:
                logger.debug("[cpolar-probe] 未在日志中找到隧道域名")
        except Exception as exc:  # noqa: BLE001 - 探针不应因单次异常终止
            logger.warning("[cpolar-probe] 探测异常: %s", exc)
        # 等待下一次检查，或收到停止信号
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=interval)
            break  # 收到停止信号
        except asyncio.TimeoutError:
            continue
