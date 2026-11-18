"""T-C2 分布式限流单测（SQLite 统一库；PG 多进程一致性见 test_pg_cluster）。"""

import os

import pytest

from src.baa_engine.db import dispose_engine
from src.baa_engine.rate_limit import DistributedRateLimiter, rate_limit_enabled


@pytest.fixture()
def limiter(tmp_path):
    url = f"sqlite:///{(tmp_path / 'rl.db').as_posix()}"
    lim = DistributedRateLimiter(url=url, window=60.0)
    yield lim
    lim.reset()
    dispose_engine(url)


def test_limit_exact_boundary(limiter):
    """窗口内恰好放行 limit 次，第 limit+1 次拒绝。"""
    subject = "key:test-boundary"
    limit = 5
    allowed = [limiter.check_and_consume(subject, limit).allowed for _ in range(limit)]
    assert allowed == [True] * limit
    rejected = limiter.check_and_consume(subject, limit)
    assert rejected.allowed is False
    assert rejected.remaining == 0
    assert 1 <= rejected.retry_after <= 60
    assert limiter.peek(subject) == limit  # 拒绝不额外计数


def test_subjects_are_isolated(limiter):
    """不同主体互不挤占配额。"""
    for _ in range(3):
        assert limiter.check_and_consume("key:a", 3).allowed
    assert limiter.check_and_consume("key:a", 3).allowed is False
    assert limiter.check_and_consume("key:b", 3).allowed is True


def test_window_rollover(limiter):
    """跨窗口后配额重置（用 mock time 精确控制，不依赖真实 sleep）。"""
    subject = "key:rollover"
    # 第0次：真实时间 → t=0, window_start=0 → 放行
    assert limiter.check_and_consume(subject, 1, window=1).allowed
    # 第1次：同窗口超限 → 拒绝
    assert limiter.check_and_consume(subject, 1, window=1).allowed is False
    from unittest.mock import patch
    # 第2次：mock 到新窗口（t=1.5 → window_start=1）→ 放行
    # 每个 consume 独立计算时间，避免 pop 副作用
    call_count = [0]
    def fake_time():
        if call_count[0] == 0:
            call_count[0] += 1
            return 0.0   # 第一次 consume 前已执行两次真实时间调用
        elif call_count[0] == 1:
            call_count[0] += 1
            return 0.0   # 第二次 consume：同窗口 → 被拒
        else:
            return 1.5   # 第三次 consume：新窗口 → 放行
    with patch("src.baa_engine.rate_limit.time.time", side_effect=fake_time):
        r = limiter.check_and_consume(subject, 1, window=1)
        assert r.allowed is True  # 新窗口配额重置，放行


def test_unlimited_when_limit_non_positive(limiter):
    """limit<=0 表示不限流。"""
    for _ in range(10):
        assert limiter.check_and_consume("key:free", 0).allowed


def test_reset(limiter):
    subject = "key:reset"
    limiter.check_and_consume(subject, 1)
    assert limiter.check_and_consume(subject, 1).allowed is False
    limiter.reset(subject)
    assert limiter.check_and_consume(subject, 1).allowed is True


def test_enabled_switch(monkeypatch):
    """BAA_RATE_LIMIT_ENABLED=0 可整体关闭。"""
    assert rate_limit_enabled() is True
    monkeypatch.setenv("BAA_RATE_LIMIT_ENABLED", "0")
    assert rate_limit_enabled() is False


def test_same_db_shared_across_instances(tmp_path):
    """同一库上的两个限流器实例共享计数（模拟多副本的最小场景）。"""
    url = f"sqlite:///{(tmp_path / 'shared.db').as_posix()}"
    a = DistributedRateLimiter(url=url)
    b = DistributedRateLimiter(url=url)
    subject = "key:shared"
    assert a.check_and_consume(subject, 2).allowed is True
    assert b.check_and_consume(subject, 2).allowed is True
    assert a.check_and_consume(subject, 2).allowed is False
    a.reset()
    dispose_engine(url)
