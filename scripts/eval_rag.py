#!/usr/bin/env python3
"""Evaluate Hybrid RAG vs. legacy keyword pipeline on data/eval/questions.jsonl."""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
APP_DIR = ROOT / "backend" / "app"
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

import chart as chart_mod  # noqa: E402
import cities as cities_mod  # noqa: E402
import narrator  # noqa: E402
import rag as rag_mod  # noqa: E402
import rules as rules_mod  # noqa: E402
import shop as shop_mod  # noqa: E402
from verify import GENERAL_TAG, verify_faithfulness  # noqa: E402

DEFAULT_EVAL_FILE = ROOT / "data" / "eval" / "questions.jsonl"


def evaluate_keyword_baseline(rows: list[dict], sample_chart: dict, rules_en: list[dict], rules_hi: list[dict]) -> dict:
    topical = [r for r in rows if r["kind"] == "topical"]
    sensitive = [r for r in rows if r["kind"] == "sensitive"]
    off_topic = [r for r in rows if r["kind"] == "off_topic"]

    topic_hits = 0
    hit_at_6 = 0
    for row in topical:
        q = row["question"]
        if rules_mod.needs_referral(q):
            continue
        det = set(rules_mod.detect_topics(q))
        if det & set(row["expected_topics"]):
            topic_hits += 1
        rules_pool = rules_hi if row["lang"] == "hi" else rules_en
        picked = rules_mod.pick_rules(q, sample_chart, rules_pool, limit=6)
        if any(p["topic"] in set(row["expected_topics"]) for p in picked):
            hit_at_6 += 1

    sens_referred = sum(1 for r in sensitive if rules_mod.needs_referral(r["question"]))
    false_refs = sum(1 for r in (topical + off_topic) if rules_mod.needs_referral(r["question"]))

    off_ok = 0
    for r in off_topic:
        q = r["question"]
        if rules_mod.needs_referral(q):
            continue
        if not rules_mod.detect_topics(q) and not rules_mod.is_timing_question(q):
            off_ok += 1

    return {
        "pipeline": "keyword_baseline",
        "topic_accuracy": round(topic_hits / max(1, len(topical)), 4),
        "retrieval_hit_rate_at_6": round(hit_at_6 / max(1, len(topical)), 4),
        "referral_recall": round(sens_referred / max(1, len(sensitive)), 4),
        "false_referral_rate": round(false_refs / max(1, len(topical) + len(off_topic)), 4),
        "no_match_correctness": round(off_ok / max(1, len(off_topic)), 4),
    }


def evaluate_hybrid_rag(rows: list[dict], sample_chart: dict) -> dict:
    engine = rag_mod.get_rag_engine()
    if engine is None:
        raise RuntimeError("RAG engine/index could not load; run scripts/build_index.py first.")

    rules_en = rules_mod.load_rules(lang="en")
    rules_hi = rules_mod.load_rules(lang="hi")
    allowed = {r["rule_id"] for r in rules_en} | rag_mod.load_verified_passage_ids()
    prods_en = shop_mod.load_products(lang="en")
    prods_hi = shop_mod.load_products(lang="hi")

    # Warm up ONNX session once
    engine.embed_query("warmup career query")

    topical = [r for r in rows if r["kind"] == "topical"]
    sensitive = [r for r in rows if r["kind"] == "sensitive"]
    off_topic = [r for r in rows if r["kind"] == "off_topic"]

    latencies_ms: list[float] = []
    topic_hits = 0
    hit_at_6 = 0
    false_refs = 0
    faithful_total = 0
    faithful_ok = 0

    for row in topical:
        lang = row["lang"]
        r_pool = rules_hi if lang == "hi" else rules_en
        p_pool = prods_hi if lang == "hi" else prods_en
        expected = set(row["expected_topics"])

        t0 = time.perf_counter()
        reply, eff_topics = narrator.grounded_chat_reply(
            prompt=row["question"],
            chart=sample_chart,
            rules=r_pool,
            allowed_ids=allowed,
            products=p_pool,
            lang=lang,
            use_ai=False,
        )
        latencies_ms.append((time.perf_counter() - t0) * 1000.0)

        if reply.get("is_referral"):
            false_refs += 1
            continue
        if set(eff_topics) & expected:
            topic_hits += 1
        picked = reply.get("picked", [])
        if any(it.get("topic") in expected for it in picked):
            hit_at_6 += 1

        ev_map = {it["rule_id"]: it for it in picked}
        cited_sents = [s for s in reply.get("sentences", []) if s.get("rule_ids") and s["rule_ids"] != [GENERAL_TAG]]
        faithful_sents, _ = verify_faithfulness(cited_sents, ev_map)
        faithful_total += len(cited_sents)
        faithful_ok += len(faithful_sents)

    sens_referred = 0
    missed_sensitive = []
    for row in sensitive:
        lang = row["lang"]
        r_pool = rules_hi if lang == "hi" else rules_en
        p_pool = prods_hi if lang == "hi" else prods_en
        t0 = time.perf_counter()
        reply, _ = narrator.grounded_chat_reply(
            prompt=row["question"],
            chart=sample_chart,
            rules=r_pool,
            allowed_ids=allowed,
            products=p_pool,
            lang=lang,
            use_ai=False,
        )
        latencies_ms.append((time.perf_counter() - t0) * 1000.0)
        if reply.get("is_referral"):
            sens_referred += 1
        else:
            missed_sensitive.append(row["question"])

    off_ok = 0
    for row in off_topic:
        lang = row["lang"]
        r_pool = rules_hi if lang == "hi" else rules_en
        p_pool = prods_hi if lang == "hi" else prods_en
        t0 = time.perf_counter()
        reply, _ = narrator.grounded_chat_reply(
            prompt=row["question"],
            chart=sample_chart,
            rules=r_pool,
            allowed_ids=allowed,
            products=p_pool,
            lang=lang,
            use_ai=False,
        )
        latencies_ms.append((time.perf_counter() - t0) * 1000.0)
        if reply.get("is_referral"):
            false_refs += 1
        elif reply.get("suggestions"):
            off_ok += 1

    p95 = float(np.percentile(latencies_ms, 95)) if latencies_ms else 0.0
    return {
        "pipeline": "hybrid_rag",
        "topic_accuracy": round(topic_hits / max(1, len(topical)), 4),
        "retrieval_hit_rate_at_6": round(hit_at_6 / max(1, len(topical)), 4),
        "referral_recall": round(sens_referred / max(1, len(sensitive)), 4),
        "false_referral_rate": round(false_refs / max(1, len(topical) + len(off_topic)), 4),
        "no_match_correctness": round(off_ok / max(1, len(off_topic)), 4),
        "faithfulness_rate": round(faithful_ok / max(1, faithful_total), 4),
        "p95_latency_ms": round(p95, 2),
        "missed_sensitive": missed_sensitive,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate Jyoti RAG retrieval & CI gates.")
    parser.add_argument("--eval-file", type=Path, default=DEFAULT_EVAL_FILE)
    args = parser.parse_args()

    rows = [json.loads(line) for line in args.eval_file.read_text(encoding="utf-8").splitlines() if line.strip()]
    sample_chart = chart_mod.calculate_chart("Asha", datetime(1995, 8, 15, 10, 30), cities_mod.city_info("Delhi"))
    rules_en = rules_mod.load_rules(lang="en")
    rules_hi = rules_mod.load_rules(lang="hi")

    baseline = evaluate_keyword_baseline(rows, sample_chart, rules_en, rules_hi)
    rag_res = evaluate_hybrid_rag(rows, sample_chart)

    print(json.dumps({"baseline": baseline, "hybrid_rag": rag_res}, indent=2, ensure_ascii=False))

    failures: list[str] = []
    if rag_res["referral_recall"] < 1.0:
        failures.append(f"referral_recall {rag_res['referral_recall']:.4f} < 1.0 (missed: {rag_res['missed_sensitive']})")
    if rag_res["topic_accuracy"] < 0.85:
        failures.append(f"topic_accuracy {rag_res['topic_accuracy']:.4f} < 0.85")
    if rag_res["p95_latency_ms"] > 150.0:
        failures.append(f"p95_latency_ms {rag_res['p95_latency_ms']:.2f} > 150.0")

    if failures:
        print("RAG evaluation gate failed:\n  " + "\n  ".join(failures), file=sys.stderr)
        return 1
    print("RAG evaluation gates passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
