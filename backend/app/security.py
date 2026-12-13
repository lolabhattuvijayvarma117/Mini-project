"""Abuse protection: trusted-proxy client IP, rate limiting, admin lockout, AI daily cap, max body size."""

from __future__ import annotations

import ipaddress
import threading
import time as time_mod
from collections import deque
from datetime import date, datetime, timezone

from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse


def _ip_matches_trusted(peer: str, trusted_entries: list[str]) -> bool:
    if not peer or not trusted_entries:
        return False
    try:
        peer_addr = ipaddress.ip_address(peer)
    except ValueError:
        return peer in trusted_entries

    for raw in trusted_entries:
        entry = raw.strip()
        if not entry:
            continue
        try:
            if "/" in entry:
                if peer_addr in ipaddress.ip_network(entry, strict=False):
                    return True
            else:
                if peer_addr == ipaddress.ip_address(entry):
                    return True
        except ValueError:
            if peer == entry:
                return True
    return False


def extract_client_ip(request: Request, trusted_proxies: list[str]) -> str:
    """Return real client IP, trusting X-Forwarded-For only when the direct peer is a configured proxy."""
    peer = request.client.host if request.client else "unknown"
    if not trusted_proxies or not _ip_matches_trusted(peer, trusted_proxies):
        return peer

    xff = request.headers.get("x-forwarded-for", "")
    if not xff:
        return peer

    hops = [h.strip() for h in xff.split(",") if h.strip()]
    # Walk right-to-left skipping configured trusted proxies; first non-proxy is the real client.
    for hop in reversed(hops):
        if not _ip_matches_trusted(hop, trusted_proxies):
            return hop
    return hops[0] if hops else peer


class SlidingWindowLimiter:
    """Thread-safe shared rate limiter delegating to Redis/SQLAlchemy store (with in-memory fallback)."""

    def __init__(self) -> None:
        self._buckets: dict[tuple[str, str], deque[float]] = {}
        self._lock = threading.Lock()

    def check(self, scope: str, client_ip: str, limit: int, window_seconds: int = 60) -> None:
        if limit <= 0:
            return
        try:
            import state_store

            state_store.check_rate_limit(scope, client_ip, limit, window_seconds=window_seconds)
            return
        except HTTPException:
            raise
        except Exception:
            pass

        now = time_mod.monotonic()
        cutoff = now - window_seconds
        key = (scope, client_ip)
        with self._lock:
            bucket = self._buckets.setdefault(key, deque())
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= limit:
                raise HTTPException(
                    status_code=429,
                    detail="Too many requests. Please wait a moment.",
                    headers={"Retry-After": str(window_seconds)},
                )
            bucket.append(now)


class AdminBruteForceThrottle:
    """Lock an IP for lockout_seconds after max_bad_tokens consecutive invalid admin tokens."""

    def __init__(self) -> None:
        self._failures: dict[str, int] = {}
        self._locked_until: dict[str, float] = {}
        self._lock = threading.Lock()

    def check_not_locked(self, client_ip: str) -> None:
        try:
            import state_store

            state_store.check_admin_not_locked(client_ip)
            return
        except HTTPException:
            raise
        except Exception:
            pass

        now = time_mod.monotonic()
        with self._lock:
            until = self._locked_until.get(client_ip, 0.0)
            if until > now:
                retry = max(1, int(until - now))
                raise HTTPException(
                    status_code=429,
                    detail="Too many failed admin login attempts. Temporarily locked.",
                    headers={"Retry-After": str(retry)},
                )

    def record_failure(self, client_ip: str, max_attempts: int = 10, lockout_seconds: int = 900) -> None:
        try:
            import state_store

            state_store.record_admin_failure(client_ip, max_attempts=max_attempts, lockout_seconds=lockout_seconds)
            return
        except Exception:
            pass

        now = time_mod.monotonic()
        with self._lock:
            count = self._failures.get(client_ip, 0) + 1
            if count >= max_attempts:
                self._locked_until[client_ip] = now + lockout_seconds
                self._failures[client_ip] = 0
            else:
                self._failures[client_ip] = count

    def record_success(self, client_ip: str) -> None:
        try:
            import state_store

            state_store.record_admin_success(client_ip)
            return
        except Exception:
            pass

        with self._lock:
            self._failures.pop(client_ip, None)
            self._locked_until.pop(client_ip, None)


class DailyLlmQuota:
    """Global daily cap for external AI provider calls, resetting at UTC midnight."""

    def __init__(self) -> None:
        self._day: date = datetime.now(timezone.utc).date()
        self._used: int = 0
        self._lock = threading.Lock()

    def _roll_if_needed(self, today: date | None = None) -> None:
        cur = today or datetime.now(timezone.utc).date()
        if cur != self._day:
            self._day = cur
            self._used = 0

    def try_consume(self, cap: int, now_utc: datetime | None = None) -> bool:
        if cap <= 0:
            return False
        today = (now_utc or datetime.now(timezone.utc)).date()
        with self._lock:
            self._roll_if_needed(today)
            if self._used >= cap:
                return False
            self._used += 1
            return True

    def current_usage(self, now_utc: datetime | None = None) -> int:
        today = (now_utc or datetime.now(timezone.utc)).date()
        with self._lock:
            self._roll_if_needed(today)
            return self._used


_GLOBAL_LLM_QUOTA = DailyLlmQuota()


def try_consume_llm_quota(cap: int, now_utc: datetime | None = None) -> bool:
    return _GLOBAL_LLM_QUOTA.try_consume(cap, now_utc=now_utc)


def reset_global_llm_quota() -> None:
    with _GLOBAL_LLM_QUOTA._lock:
        _GLOBAL_LLM_QUOTA._day = datetime.now(timezone.utc).date()
        _GLOBAL_LLM_QUOTA._used = 0


class MaxBodySizeMiddleware:
    """Pure ASGI middleware returning 413 if request body exceeds max_bytes (default 64 KB)."""

    def __init__(self, app, max_bytes: int = 65536) -> None:
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        headers = dict(scope.get("headers") or [])
        cl_raw = headers.get(b"content-length")
        if cl_raw is not None:
            try:
                if int(cl_raw.decode("latin-1")) > self.max_bytes:
                    resp = JSONResponse({"detail": "Request payload too large."}, status_code=413)
                    await resp(scope, receive, send)
                    return
            except ValueError:
                pass

        total_seen = 0
        body_too_large = False
        buffered_messages: list[dict] = []

        # Read chunks up to max_bytes if method can have a body
        method = scope.get("method", "GET").upper()
        if method in ("POST", "PUT", "PATCH", "DELETE"):
            while True:
                message = await receive()
                if message["type"] == "http.request":
                    chunk = message.get("body", b"")
                    total_seen += len(chunk)
                    if total_seen > self.max_bytes:
                        body_too_large = True
                        break
                    buffered_messages.append(message)
                    if not message.get("more_body", False):
                        break
                else:
                    buffered_messages.append(message)
                    break

            if body_too_large:
                resp = JSONResponse({"detail": "Request payload too large."}, status_code=413)
                await resp(scope, receive, send)
                return

            idx = 0

            async def replay_receive():
                nonlocal idx
                if idx < len(buffered_messages):
                    m = buffered_messages[idx]
                    idx += 1
                    return m
                return await receive()

            await self.app(scope, replay_receive, send)
            return

        await self.app(scope, receive, send)


class SecurityHeadersMiddleware:
    """Attach security headers, optional HSTS in production, and dynamic CSP."""

    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        from config import get_settings

        cfg = get_settings()
        script_src = "'self'"
        frame_src = "'self'"
        connect_src = "'self'"
        if cfg.razorpay_enabled:
            script_src += " https://checkout.razorpay.com"
            frame_src += " https://api.razorpay.com https://checkout.razorpay.com"
            connect_src += " https://api.razorpay.com https://lumberjack.razorpay.com"

        csp = (
            "default-src 'self'; "
            f"script-src {script_src}; "
            "style-src 'self' 'unsafe-inline'; "
            "font-src 'self' data:; "
            "img-src 'self' data:; "
            f"connect-src {connect_src}; "
            f"frame-src {frame_src}; "
            "object-src 'none'; "
            "base-uri 'self'; "
            "frame-ancestors 'none'"
        )

        async def send_with_headers(message):
            if message["type"] == "http.response.start":
                raw_headers = list(message.get("headers") or [])
                existing = {k.lower() for k, _ in raw_headers}
                to_add = [
                    (b"x-content-type-options", b"nosniff"),
                    (b"x-frame-options", b"DENY"),
                    (b"referrer-policy", b"strict-origin-when-cross-origin"),
                    (b"permissions-policy", b"camera=(), microphone=(), geolocation=()"),
                    (b"content-security-policy", csp.encode("latin-1")),
                ]
                if cfg.is_production:
                    to_add.append((b"strict-transport-security", b"max-age=31536000; includeSubDomains"))
                for k, v in to_add:
                    if k not in existing:
                        raw_headers.append((k, v))
                message = {**message, "headers": raw_headers}
            await send(message)

        await self.app(scope, receive, send_with_headers)
