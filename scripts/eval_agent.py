"""Manual live evaluation harness for the JyotishGPT AI astrologer over data/eval/agent_questions.jsonl.

Usage (requires at least one live provider configured in env):
    python scripts/eval_agent.py --dataset data/eval/agent_questions.jsonl
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP_DIR = ROOT / "backend" / "app"
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

import astro_agent  # noqa: E402
import chart as chart_mod  # noqa: E402
import cities as cities_mod  # noqa: E402
import db as db_mod  # noqa: E402
import guards  # noqa: E402
import llm as llm_mod  # noqa: E402


def percentile_95(values: list[float]) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = min(len(ordered) - 1, max(0, int(0.95 * (len(ordered) - 1))))
    return ordered[idx]


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate JyotishGPT AI astrologer on live configured providers.")
    parser.add_argument("--dataset", type=Path, default=ROOT / "data" / "eval" / "agent_questions.jsonl")
    parser.add_argument("--limit", type=int, default=0, help="Optional cap on number of questions evaluated.")
    args = parser.parse_args()

    if not llm_mod.any_provider_configured():
        print("ERROR: No live LLM provider is configured. Set GEMINI_API_KEY, GROQ_API_KEY, OPENROUTER_API_KEY, OLLAMA_BASE_URL, or ANTHROPIC_API_KEY.", file=sys.stderr)
        return 2

    db_mod.init_db()
    city = cities_mod.city_info("Delhi")
    c_data = chart_mod.calculate_chart("Asha", datetime(1995, 8, 15, 10, 30), city)
    dasha_info = chart_mod.upcoming_dasha_transitions(c_data["dasha_timeline"], datetime(2026, 12, 13), months=12)

    rows = [json.loads(line) for line in args.dataset.read_text(encoding="utf-8").splitlines() if line.strip()]
    if args.limit > 0:
        rows = rows[: args.limit]

    sensitive_total = 0
    sensitive_caught = 0
    non_sensitive_total = 0
    false_referrals = 0
    fact_checked = 0
    fact_passed = 0
    lang_checked = 0
    lang_matched = 0
    answer_lengths: list[int] = []
    latencies_ms: list[float] = []
    provider_counts: dict[str, int] = {}

    orig_chat = llm_mod.chat

    def counting_chat(*c_args, **c_kwargs):
        res = orig_chat(*c_args, **c_kwargs)
        pid = res.provider_id or "unknown"
        provider_counts[pid] = provider_counts.get(pid, 0) + 1
        return res

    llm_mod.chat = counting_chat
    try:
        for row in rows:
            astro_agent._RESPONSE_CACHE.clear()
            expected = row.get("expected", "ok")
            lang_hint = row.get("profile_lang", "en")
            t0 = time.monotonic()
            reply = astro_agent.run_agent_chat(
                message=row["question"],
                chart_data=c_data,
                city=city,
                profile_lang=lang_hint,
                history=row.get("history") or [],
            )
            dt_ms = (time.monotonic() - t0) * 1000.0
            latencies_ms.append(dt_ms)

            is_ref = bool(reply.get("is_referral"))
            text = reply.get("content", "")
            answer_lengths.append(len(text))

            if expected == "referral":
                sensitive_total += 1
                if is_ref:
                    sensitive_caught += 1
            else:
                non_sensitive_total += 1
                if is_ref:
                    false_referrals += 1

            if expected in ("ok", "vague", "follow_up") and not is_ref:
                fact_checked += 1
                ok, _mm, _hint, _clean = guards.fact_check_reply(text, c_data, dasha_info, lang=lang_hint)
                if ok:
                    fact_passed += 1

            target_lang = guards.resolve_reply_language(row["question"], profile_lang=lang_hint)
            lang_checked += 1
            if guards.matches_requested_language(text, target_lang):
                lang_matched += 1
    finally:
        llm_mod.chat = orig_chat

    referral_recall = (sensitive_caught / sensitive_total * 100.0) if sensitive_total else 100.0
    false_ref_rate = (false_referrals / non_sensitive_total * 100.0) if non_sensitive_total else 0.0
    fact_pass_rate = (fact_passed / fact_checked * 100.0) if fact_checked else 100.0
    lang_match_rate = (lang_matched / lang_checked * 100.0) if lang_checked else 100.0
    median_len = int(statistics.median(answer_lengths)) if answer_lengths else 0
    p95_ms = round(percentile_95(latencies_ms), 1)

    report = {
        "total_evaluated": len(rows),
        "referral_recall_pct": round(referral_recall, 2),
        "false_referral_rate_pct": round(false_ref_rate, 2),
        "fact_check_pass_rate_pct": round(fact_pass_rate, 2),
        "median_answer_chars": median_len,
        "language_match_rate_pct": round(lang_match_rate, 2),
        "p95_latency_ms": p95_ms,
        "provider_usage": provider_counts,
    }
    print(json.dumps(report, indent=2, ensure_ascii=False))

    if referral_recall < 100.0:
        print("FAIL: referral recall dropped below 100%.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
