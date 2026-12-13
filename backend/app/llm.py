"""Provider-agnostic LLM layer (free-first with OpenAI-compatible client + Anthropic SDK).

Verified OpenAI-compatible base URLs:
- Google Gemini: https://generativelanguage.googleapis.com/v1beta/openai/
- Groq:          https://api.groq.com/openai/v1
- OpenRouter:    https://openrouter.ai/api/v1
- Ollama:        <OLLAMA_BASE_URL>/v1

Never hardcode model names here; configure models via environment variables.
Never log prompt contents, birth details, contact details, or API keys.
"""

from __future__ import annotations

import json
import logging
import time
from dataclasses import dataclass, field
from typing import Any, Iterator

import state_store
from config import Settings, get_settings

logger = logging.getLogger("jyotishgpt.llm")

OPENAI_COMPAT_BASE_URLS = {
    "gemini": "https://generativelanguage.googleapis.com/v1beta/openai/",
    "groq": "https://api.groq.com/openai/v1",
    "openrouter": "https://openrouter.ai/api/v1",
}

FREE_PROVIDERS = {"gemini", "groq", "openrouter", "ollama"}
TIMEOUT_SECONDS = 20.0
COOLDOWN_SECONDS = 60


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: dict[str, Any]


@dataclass
class LlmResult:
    text: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)
    provider_id: str = ""
    latency_ms: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    finish_reason: str = ""


class AllProvidersFailedError(RuntimeError):
    """Raised when every configured LLM provider failed, timed out, or hit soft caps/cooldowns."""


def _normalize_ollama_v1(raw: str) -> str:
    base = raw.strip().rstrip("/")
    if not base:
        return ""
    if not base.endswith("/v1"):
        base = f"{base}/v1"
    return base


def _provider_config(provider_id: str, cfg: Settings) -> tuple[bool, str, str, str]:
    """Return (is_configured, api_key, model, base_url)."""
    if provider_id == "gemini":
        return bool(cfg.gemini_api_key and cfg.gemini_model), cfg.gemini_api_key, cfg.gemini_model, OPENAI_COMPAT_BASE_URLS["gemini"]
    if provider_id == "groq":
        return bool(cfg.groq_api_key and cfg.groq_model), cfg.groq_api_key, cfg.groq_model, OPENAI_COMPAT_BASE_URLS["groq"]
    if provider_id == "openrouter":
        return bool(cfg.openrouter_api_key and cfg.openrouter_model), cfg.openrouter_api_key, cfg.openrouter_model, OPENAI_COMPAT_BASE_URLS["openrouter"]
    if provider_id == "ollama":
        url = _normalize_ollama_v1(cfg.ollama_base_url)
        return bool(url and cfg.ollama_model), "ollama", cfg.ollama_model, url
    if provider_id == "anthropic":
        return bool(cfg.anthropic_api_key and cfg.claude_model), cfg.anthropic_api_key, cfg.claude_model, ""
    return False, "", "", ""


def any_provider_configured(cfg: Settings | None = None) -> bool:
    s = cfg or get_settings()
    return any(_provider_config(pid, s)[0] for pid in s.llm_provider_order)


def default_max_tokens(provider_id: str, explicit: int | None) -> int:
    cap = 500 if provider_id in FREE_PROVIDERS else 700
    if explicit is not None and explicit > 0:
        return min(explicit, cap) if provider_id in FREE_PROVIDERS else explicit
    return cap


def _log_call(provider_id: str, latency_ms: int, status: str, in_tok: int = 0, out_tok: int = 0) -> None:
    logger.info(
        "llm_call provider=%s latency_ms=%d status=%s input_tokens=%d output_tokens=%d",
        provider_id,
        latency_ms,
        status,
        in_tok,
        out_tok,
    )


def _is_retryable_exception(exc: Exception) -> tuple[bool, str]:
    status_code = getattr(exc, "status_code", None)
    if status_code is None:
        resp = getattr(exc, "response", None)
        status_code = getattr(resp, "status_code", None)
    if status_code == 429:
        return True, "429"
    if isinstance(status_code, int) and status_code >= 500:
        return True, str(status_code)
    msg = str(exc).lower()
    if isinstance(exc, TimeoutError) or "timeout" in msg or "timed out" in msg:
        return True, "timeout"
    if "429" in msg or "quota" in msg or "rate limit" in msg or "resource_exhausted" in msg:
        return True, "quota"
    if "500" in msg or "502" in msg or "503" in msg or "504" in msg or "overloaded" in msg:
        return True, "5xx"
    if isinstance(status_code, int):
        return False, str(status_code)
    return True, "error"


def _parse_tool_args(raw: Any) -> dict[str, Any]:
    if isinstance(raw, dict):
        return raw
    if not raw or not isinstance(raw, str):
        return {}
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else {}
    except json.JSONDecodeError:
        return {}


def _build_openai_client(api_key: str, base_url: str, provider_id: str):
    from openai import OpenAI

    headers = {"X-Title": "JyotishGPT"} if provider_id == "openrouter" else None
    return OpenAI(
        api_key=api_key,
        base_url=base_url,
        timeout=TIMEOUT_SECONDS,
        max_retries=0,
        default_headers=headers,
    )


def _call_openai_compat(
    provider_id: str,
    api_key: str,
    model: str,
    base_url: str,
    messages: list[dict[str, Any]],
    tools: list[dict[str, Any]] | None,
    max_tokens: int,
    temperature: float,
) -> LlmResult:
    client = _build_openai_client(api_key, base_url, provider_id)
    kwargs: dict[str, Any] = {
        "model": model,
        "messages": messages,
        "max_tokens": max_tokens,
        "temperature": temperature,
    }
    if tools:
        kwargs["tools"] = tools
        kwargs["tool_choice"] = "auto"

    resp = client.chat.completions.create(**kwargs)
    choice = resp.choices[0]
    msg = choice.message
    tool_calls: list[ToolCall] = []
    for tc in getattr(msg, "tool_calls", None) or []:
        fn = getattr(tc, "function", None)
        if fn is None:
            continue
        tool_calls.append(
            ToolCall(
                id=str(getattr(tc, "id", "") or ""),
                name=str(getattr(fn, "name", "") or ""),
                arguments=_parse_tool_args(getattr(fn, "arguments", "")),
            )
        )
    usage = getattr(resp, "usage", None)
    in_tok = int(getattr(usage, "prompt_tokens", 0) or 0)
    out_tok = int(getattr(usage, "completion_tokens", 0) or 0)
    return LlmResult(
        text=str(getattr(msg, "content", None) or ""),
        tool_calls=tool_calls,
        provider_id=provider_id,
        input_tokens=in_tok,
        output_tokens=out_tok,
        finish_reason=str(getattr(choice, "finish_reason", "") or ""),
    )


def _anthropic_messages_payload(messages: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    system_blocks: list[dict[str, Any]] = []
    conv: list[dict[str, Any]] = []
    for m in messages:
        role = m.get("role")
        if role == "system":
            text = str(m.get("content") or "")
            if text:
                system_blocks.append({"type": "text", "text": text, "cache_control": {"type": "ephemeral"}})
        elif role == "assistant":
            tcs = m.get("tool_calls") or []
            if tcs:
                blocks: list[dict[str, Any]] = []
                if m.get("content"):
                    blocks.append({"type": "text", "text": str(m["content"])})
                for tc in tcs:
                    fn = tc.get("function") or {}
                    blocks.append({
                        "type": "tool_use",
                        "id": tc.get("id") or "tool_0",
                        "name": fn.get("name", ""),
                        "input": _parse_tool_args(fn.get("arguments")),
                    })
                conv.append({"role": "assistant", "content": blocks})
            else:
                conv.append({"role": "assistant", "content": str(m.get("content") or "")})
        elif role == "tool":
            tool_result_block = {
                "type": "tool_result",
                "tool_use_id": str(m.get("tool_call_id") or "tool_0"),
                "content": str(m.get("content") or ""),
            }
            if conv and conv[-1]["role"] == "user" and isinstance(conv[-1]["content"], list):
                conv[-1]["content"].append(tool_result_block)
            else:
                conv.append({"role": "user", "content": [tool_result_block]})
        else:
            conv.append({"role": "user", "content": str(m.get("content") or "")})
    return system_blocks, conv


def _call_anthropic(
    api_key: str,
    model: str,
    messages: list[dict[str, Any]],
    tools: list[dict[str, Any]] | None,
    max_tokens: int,
    temperature: float,
) -> LlmResult:
    from anthropic import Anthropic

    client = Anthropic(api_key=api_key, timeout=TIMEOUT_SECONDS)
    system_blocks, conv = _anthropic_messages_payload(messages)
    kwargs: dict[str, Any] = {
        "model": model,
        "max_tokens": max_tokens,
        "temperature": temperature,
        "messages": conv,
    }
    if system_blocks:
        kwargs["system"] = system_blocks
    if tools:
        kwargs["tools"] = [
            {
                "name": t["function"]["name"],
                "description": t["function"].get("description", ""),
                "input_schema": t["function"].get("parameters", {"type": "object", "properties": {}}),
            }
            for t in tools
        ]

    resp = client.messages.create(**kwargs)
    texts: list[str] = []
    tool_calls: list[ToolCall] = []
    for block in getattr(resp, "content", None) or []:
        btype = getattr(block, "type", "")
        if btype == "text":
            texts.append(str(getattr(block, "text", "") or ""))
        elif btype == "tool_use":
            tool_calls.append(
                ToolCall(
                    id=str(getattr(block, "id", "") or ""),
                    name=str(getattr(block, "name", "") or ""),
                    arguments=dict(getattr(block, "input", None) or {}),
                )
            )
    usage = getattr(resp, "usage", None)
    in_tok = int(getattr(usage, "input_tokens", 0) or 0)
    out_tok = int(getattr(usage, "output_tokens", 0) or 0)
    return LlmResult(
        text="".join(texts),
        tool_calls=tool_calls,
        provider_id="anthropic",
        input_tokens=in_tok,
        output_tokens=out_tok,
        finish_reason=str(getattr(resp, "stop_reason", "") or ""),
    )


def chat(
    messages: list[dict[str, Any]],
    tools: list[dict[str, Any]] | None = None,
    stream: bool = False,
    max_tokens: int | None = None,
    temperature: float = 0.3,
    provider_order: tuple[str, ...] | list[str] | None = None,
    model_override: str | None = None,
) -> LlmResult:
    """Invoke configured providers in order with cooldown + DB/Redis soft caps + normalized output."""
    if stream:
        chunks = list(
            chat_stream(
                messages=messages,
                tools=tools,
                max_tokens=max_tokens,
                temperature=temperature,
                provider_order=provider_order,
                model_override=model_override,
            )
        )
        text = "".join(c["delta"] for c in chunks if c.get("type") == "delta")
        final = next((c for c in reversed(chunks) if c.get("type") == "result"), None)
        if final:
            return final["result"]
        return LlmResult(text=text)

    cfg = get_settings()
    order = tuple(provider_order) if provider_order else cfg.llm_provider_order

    for provider_id in order:
        configured, api_key, model, base_url = _provider_config(provider_id, cfg)
        if model_override and configured:
            model = model_override
        if not configured:
            continue

        on_cd, _rem = state_store.is_provider_on_cooldown(provider_id)
        if on_cd:
            _log_call(provider_id, 0, "cooldown")
            continue

        soft_cap = cfg.provider_daily_cap(provider_id)
        if not state_store.try_consume_provider_cap(provider_id, soft_cap):
            _log_call(provider_id, 0, "soft_cap_reached")
            continue

        t0 = time.monotonic()
        effective_max = default_max_tokens(provider_id, max_tokens)
        try:
            if provider_id == "anthropic":
                res = _call_anthropic(api_key, model, messages, tools, effective_max, temperature)
            else:
                res = _call_openai_compat(provider_id, api_key, model, base_url, messages, tools, effective_max, temperature)
            res.latency_ms = int((time.monotonic() - t0) * 1000)
            _log_call(provider_id, res.latency_ms, "ok", res.input_tokens, res.output_tokens)
            return res
        except Exception as exc:
            latency_ms = int((time.monotonic() - t0) * 1000)
            retryable, reason = _is_retryable_exception(exc)
            _log_call(provider_id, latency_ms, reason)
            if retryable:
                state_store.set_provider_cooldown(provider_id, seconds=COOLDOWN_SECONDS, reason=reason)
            continue

    raise AllProvidersFailedError("No configured provider succeeded.")


def chat_stream(
    messages: list[dict[str, Any]],
    tools: list[dict[str, Any]] | None = None,
    max_tokens: int | None = None,
    temperature: float = 0.3,
    provider_order: tuple[str, ...] | list[str] | None = None,
    model_override: str | None = None,
) -> Iterator[dict[str, Any]]:
    """Stream text delta chunks with provider failover; falls back to non-streaming if stream unsupported."""
    cfg = get_settings()
    order = tuple(provider_order) if provider_order else cfg.llm_provider_order

    for provider_id in order:
        configured, api_key, model, base_url = _provider_config(provider_id, cfg)
        if model_override and configured:
            model = model_override
        if not configured:
            continue

        on_cd, _rem = state_store.is_provider_on_cooldown(provider_id)
        if on_cd:
            _log_call(provider_id, 0, "cooldown")
            continue

        soft_cap = cfg.provider_daily_cap(provider_id)
        if not state_store.try_consume_provider_cap(provider_id, soft_cap):
            _log_call(provider_id, 0, "soft_cap_reached")
            continue

        t0 = time.monotonic()
        effective_max = default_max_tokens(provider_id, max_tokens)
        try:
            if provider_id == "anthropic":
                # Use non-streaming create() when tools may run cleanly or single call, emitting chunked delta
                res = _call_anthropic(api_key, model, messages, tools, effective_max, temperature)
                res.latency_ms = int((time.monotonic() - t0) * 1000)
                _log_call(provider_id, res.latency_ms, "ok", res.input_tokens, res.output_tokens)
                if res.text:
                    yield {"type": "delta", "delta": res.text}
                yield {"type": "result", "result": res}
                return

            client = _build_openai_client(api_key, base_url, provider_id)
            kwargs: dict[str, Any] = {
                "model": model,
                "messages": messages,
                "max_tokens": effective_max,
                "temperature": temperature,
                "stream": True,
            }
            if tools:
                kwargs["tools"] = tools
                kwargs["tool_choice"] = "auto"

            stream_resp = client.chat.completions.create(**kwargs)
            parts: list[str] = []
            in_tok = 0
            out_tok = 0
            for chunk in stream_resp:
                usage = getattr(chunk, "usage", None)
                if usage:
                    in_tok = int(getattr(usage, "prompt_tokens", 0) or in_tok)
                    out_tok = int(getattr(usage, "completion_tokens", 0) or out_tok)
                for ch in getattr(chunk, "choices", None) or []:
                    delta = getattr(ch, "delta", None)
                    piece = getattr(delta, "content", None) if delta else None
                    if piece:
                        parts.append(piece)
                        yield {"type": "delta", "delta": piece}
            latency_ms = int((time.monotonic() - t0) * 1000)
            _log_call(provider_id, latency_ms, "ok", in_tok, out_tok)
            res = LlmResult(
                text="".join(parts),
                provider_id=provider_id,
                latency_ms=latency_ms,
                input_tokens=in_tok,
                output_tokens=out_tok,
                finish_reason="stop",
            )
            yield {"type": "result", "result": res}
            return
        except Exception as exc:
            latency_ms = int((time.monotonic() - t0) * 1000)
            retryable, reason = _is_retryable_exception(exc)
            _log_call(provider_id, latency_ms, reason)
            if retryable:
                state_store.set_provider_cooldown(provider_id, seconds=COOLDOWN_SECONDS, reason=reason)
            continue

    raise AllProvidersFailedError("No configured provider succeeded.")


def status_summary() -> list[dict[str, Any]]:
    """Owner-only health summary (no API keys, prompts, or secrets)."""
    cfg = get_settings()
    out: list[dict[str, Any]] = []
    for pid in cfg.llm_provider_order:
        configured, _key, model, _base = _provider_config(pid, cfg)
        cap = cfg.provider_daily_cap(pid)
        used = state_store.get_provider_daily_count(pid)
        on_cd, cd_rem = state_store.is_provider_on_cooldown(pid)
        out.append({
            "provider": pid,
            "configured": configured,
            "available": configured and not on_cd and used < cap,
            "on_cooldown": on_cd,
            "cooldown_remaining_seconds": cd_rem,
            "daily_used": used,
            "daily_cap": cap,
            "daily_remaining": max(0, cap - used),
            "has_model_configured": bool(model),
        })
    return out
