"""Shared state store (Redis when REDIS_URL is configured, otherwise SQLAlchemy database).

Persists per-IP rate limits, per-IP daily session caps, admin brute-force lockouts,
and per-provider LLM daily counters + cooldowns across restarts and instances.
"""

from __future__ import annotations

import threading
import time as time_mod
from datetime import datetime, timezone

from fastapi import HTTPException

import db as db_mod
from config import get_settings

_LOCK = threading.Lock()
_REDIS_CLIENTS: dict[str, object] = {}


def _get_redis():
    url = get_settings().redis_url
    if not url:
        return None
    if url in _REDIS_CLIENTS:
        return _REDIS_CLIENTS[url]
    try:
        import redis  # type: ignore[import-untyped]

        client = redis.Redis.from_url(url, decode_responses=True, socket_timeout=2.0)
        client.ping()
        _REDIS_CLIENTS[url] = client
        return client
    except Exception:
        return None


def _today_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def check_rate_limit(scope: str, client_ip: str, limit: int, window_seconds: int = 60) -> None:
    if limit <= 0:
        return
    r = _get_redis()
    now = time_mod.time()
    bucket_id = int(now // window_seconds)
    rkey = f"rl:{scope}:{client_ip}:{bucket_id}"
    if r is not None:
        try:
            pipe = r.pipeline()
            pipe.incr(rkey)
            pipe.expire(rkey, window_seconds + 2)
            cnt, _ = pipe.execute()
            if int(cnt) > limit:
                raise HTTPException(
                    status_code=429,
                    detail="Too many requests. Please wait a moment.",
                    headers={"Retry-After": str(window_seconds)},
                )
            return
        except HTTPException:
            raise
        except Exception:
            pass

    SessionLocal = db_mod.get_session_factory()
    db_key = f"rl:{scope}:{client_ip}"
    with _LOCK, SessionLocal() as session:
        row = session.get(db_mod.RateCounter, db_key)
        if row is None or (now - row.window_start) >= window_seconds:
            if row is None:
                row = db_mod.RateCounter(key=db_key, count=1, window_start=now, expires_at=now + window_seconds)
                session.add(row)
            else:
                row.count = 1
                row.window_start = now
                row.expires_at = now + window_seconds
            session.commit()
            return
        if row.count >= limit:
            retry = max(1, int(window_seconds - (now - row.window_start)))
            raise HTTPException(
                status_code=429,
                detail="Too many requests. Please wait a moment.",
                headers={"Retry-After": str(retry)},
            )
        row.count += 1
        session.commit()


def try_consume_daily_ip_quota(client_ip: str, max_daily: int, today: str | None = None) -> bool:
    if max_daily <= 0:
        return False
    day = today or _today_utc()
    r = _get_redis()
    rkey = f"ipday:{day}:{client_ip}"
    if r is not None:
        try:
            pipe = r.pipeline()
            pipe.incr(rkey)
            pipe.expire(rkey, 86400 + 3600)
            cnt, _ = pipe.execute()
            return int(cnt) <= max_daily
        except Exception:
            pass

    SessionLocal = db_mod.get_session_factory()
    db_key = f"ipday:{day}:{client_ip}"
    with _LOCK, SessionLocal() as session:
        row = session.get(db_mod.RateCounter, db_key)
        now = time_mod.time()
        if row is None:
            session.add(db_mod.RateCounter(key=db_key, count=1, window_start=now, expires_at=now + 90000))
            session.commit()
            return True
        if row.count >= max_daily:
            return False
        row.count += 1
        session.commit()
        return True


def check_admin_not_locked(client_ip: str) -> None:
    r = _get_redis()
    now = time_mod.time()
    if r is not None:
        try:
            ttl = r.ttl(f"admlock:{client_ip}")
            if ttl and int(ttl) > 0:
                raise HTTPException(
                    status_code=429,
                    detail="Too many failed admin login attempts. Temporarily locked.",
                    headers={"Retry-After": str(int(ttl))},
                )
            return
        except HTTPException:
            raise
        except Exception:
            pass

    SessionLocal = db_mod.get_session_factory()
    db_key = f"admlock:{client_ip}"
    with _LOCK, SessionLocal() as session:
        row = session.get(db_mod.RateCounter, db_key)
        if row and row.expires_at > now:
            retry = max(1, int(row.expires_at - now))
            raise HTTPException(
                status_code=429,
                detail="Too many failed admin login attempts. Temporarily locked.",
                headers={"Retry-After": str(retry)},
            )


def record_admin_failure(client_ip: str, max_attempts: int = 10, lockout_seconds: int = 900) -> None:
    r = _get_redis()
    now = time_mod.time()
    if r is not None:
        try:
            cnt = int(r.incr(f"admfail:{client_ip}"))
            r.expire(f"admfail:{client_ip}", lockout_seconds)
            if cnt >= max_attempts:
                r.setex(f"admlock:{client_ip}", lockout_seconds, "1")
                r.delete(f"admfail:{client_ip}")
            return
        except Exception:
            pass

    SessionLocal = db_mod.get_session_factory()
    fail_key = f"admfail:{client_ip}"
    lock_key = f"admlock:{client_ip}"
    with _LOCK, SessionLocal() as session:
        row = session.get(db_mod.RateCounter, fail_key)
        next_count = (row.count + 1) if row else 1
        if next_count >= max_attempts:
            if row:
                row.count = 0
            lock_row = session.get(db_mod.RateCounter, lock_key)
            if lock_row is None:
                session.add(db_mod.RateCounter(key=lock_key, count=1, window_start=now, expires_at=now + lockout_seconds))
            else:
                lock_row.expires_at = now + lockout_seconds
        else:
            if row is None:
                session.add(db_mod.RateCounter(key=fail_key, count=1, window_start=now, expires_at=now + lockout_seconds))
            else:
                row.count = next_count
        session.commit()


def record_admin_success(client_ip: str) -> None:
    r = _get_redis()
    if r is not None:
        try:
            r.delete(f"admfail:{client_ip}", f"admlock:{client_ip}")
            return
        except Exception:
            pass

    SessionLocal = db_mod.get_session_factory()
    with _LOCK, SessionLocal() as session:
        for k in (f"admfail:{client_ip}", f"admlock:{client_ip}"):
            row = session.get(db_mod.RateCounter, k)
            if row:
                session.delete(row)
        session.commit()


def is_provider_on_cooldown(provider_id: str, now_ts: float | None = None) -> tuple[bool, int]:
    now = now_ts if now_ts is not None else time_mod.time()
    r = _get_redis()
    if r is not None:
        try:
            ttl = r.ttl(f"llmcd:{provider_id}")
            if ttl and int(ttl) > 0:
                return True, int(ttl)
            return False, 0
        except Exception:
            pass

    SessionLocal = db_mod.get_session_factory()
    with _LOCK, SessionLocal() as session:
        row = session.get(db_mod.ProviderUsage, f"{provider_id}:cooldown")
        if row and row.cooldown_until > now:
            return True, max(1, int(row.cooldown_until - now))
        return False, 0


def set_provider_cooldown(provider_id: str, seconds: int = 60, reason: str = "", now_ts: float | None = None) -> None:
    now = now_ts if now_ts is not None else time_mod.time()
    until = now + seconds
    r = _get_redis()
    if r is not None:
        try:
            r.setex(f"llmcd:{provider_id}", seconds, reason[:120] or "cooldown")
            return
        except Exception:
            pass

    SessionLocal = db_mod.get_session_factory()
    with _LOCK, SessionLocal() as session:
        row = session.get(db_mod.ProviderUsage, f"{provider_id}:cooldown")
        if row is None:
            session.add(
                db_mod.ProviderUsage(
                    id=f"{provider_id}:cooldown",
                    provider=provider_id,
                    day="",
                    count=0,
                    cooldown_until=until,
                    last_error=reason[:120],
                )
            )
        else:
            row.cooldown_until = until
            row.last_error = reason[:120]
        session.commit()


def get_provider_daily_count(provider_id: str, today: str | None = None) -> int:
    day = today or _today_utc()
    r = _get_redis()
    if r is not None:
        try:
            raw = r.get(f"llmday:{day}:{provider_id}")
            return int(raw) if raw else 0
        except Exception:
            pass

    SessionLocal = db_mod.get_session_factory()
    with _LOCK, SessionLocal() as session:
        row = session.get(db_mod.ProviderUsage, f"{provider_id}:{day}")
        return int(row.count) if row else 0


def try_consume_provider_cap(provider_id: str, cap: int, today: str | None = None) -> bool:
    if cap <= 0:
        return False
    day = today or _today_utc()
    r = _get_redis()
    rkey = f"llmday:{day}:{provider_id}"
    if r is not None:
        try:
            cur = int(r.get(rkey) or 0)
            if cur >= cap:
                return False
            pipe = r.pipeline()
            pipe.incr(rkey)
            pipe.expire(rkey, 86400 + 3600)
            new_cnt, _ = pipe.execute()
            return int(new_cnt) <= cap
        except Exception:
            pass

    SessionLocal = db_mod.get_session_factory()
    db_id = f"{provider_id}:{day}"
    with _LOCK, SessionLocal() as session:
        row = session.get(db_mod.ProviderUsage, db_id)
        if row is None:
            session.add(
                db_mod.ProviderUsage(
                    id=db_id, provider=provider_id, day=day, count=1, cooldown_until=0.0, last_error=""
                )
            )
            session.commit()
            return True
        if row.count >= cap:
            return False
        row.count += 1
        session.commit()
        return True
