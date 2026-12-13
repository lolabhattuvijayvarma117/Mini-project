"""Unit tests for Hybrid RAG retrieval, safety gate, follow-up resolution, faithfulness, and fallbacks."""

from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path

import numpy as np
import pytest

import chart as chart_mod
import cities
import narrator
import rag as rag_mod
import rules as rules_mod
import security
import shop as shop_mod
from verify import GENERAL_TAG, verify_faithfulness

ROOT = Path(__file__).resolve().parents[2]
FORBIDDEN_WORDS = [
    "demo", "mock", "lorem", "offline", "template",
    "streamlit", "claude", "anthropic", "api key", "not connected", "coming soon",
]
FORBIDDEN_RE = re.compile(
    r"\b(?:" + "|".join(re.escape(w) for w in FORBIDDEN_WORDS) + r")\b",
    re.IGNORECASE,
)


def _sample_chart():
    return chart_mod.calculate_chart("Asha", datetime(1995, 8, 15, 10, 30), cities.city_info("Delhi"))


def test_chart_condition_filtering_and_ranking():
    engine = rag_mod.get_rag_engine()
    if engine is None:
        pytest.skip("RAG index not present")
    sample_chart = _sample_chart()

    q_vec = engine.embed_query("Will my career and 10th house discipline bring growth?")
    passages = engine.retrieve_passages(q_vec, sample_chart, ["career"], top_k=6)
    assert len(passages) > 0
    # Every returned passage with a condition MUST hold on sample_chart
    for p in passages:
        if p.get("condition"):
            assert rules_mod.condition_holds(p["condition"], sample_chart)
    # Every returned passage must be verified and have allowed license
    for p in passages:
        assert p["verified"] is True
        assert p["license"] in rag_mod.ALLOWED_LICENSES

    # Verify compute_chart_fit rewards matching dasha_lord & topic
    fit_match = rag_mod.compute_chart_fit(
        {"topic": "career", "dasha_lord": sample_chart["mahadasha"], "planet": "", "house": None, "sign": ""},
        sample_chart,
        ["career"],
    )
    fit_mismatch = rag_mod.compute_chart_fit(
        {"topic": "travel", "dasha_lord": "Ketu" if sample_chart["mahadasha"] != "Ketu" else "Mars", "planet": "", "house": None, "sign": ""},
        sample_chart,
        ["career"],
    )
    assert fit_match > fit_mismatch


def test_hindi_query_retrieves_english_only_passage(tmp_path):
    from rag_embedder import CompactE5Embedder

    model_dir = ROOT / "backend" / "data" / "rag_model"
    if not (model_dir / "model_compact.onnx").exists():
        pytest.skip("RAG model not present")
    embedder = CompactE5Embedder(model_dir)

    passages = [
        {
            "id": "P9001",
            "type": "modern",
            "topic": "career",
            "planet": "Sun",
            "sign": "",
            "house": 10,
            "nakshatra": "",
            "dasha_lord": "",
            "condition": "",
            "text_en": "Work and public responsibility are often a visible theme in your professional career.",
            "text_hi": "",  # Intentionally English-only!
            "source_title": "Owner Study Note",
            "source_author": "Owner",
            "source_locator": "Sec. 1",
            "source_url": "",
            "license": "owner-written",
            "verified": True,
        },
        {
            "id": "P9002",
            "type": "modern",
            "topic": "travel",
            "planet": "Rahu",
            "sign": "",
            "house": 9,
            "nakshatra": "",
            "dasha_lord": "",
            "condition": "",
            "text_en": "Long journeys abroad often bring unfamiliar food and cultures.",
            "text_hi": "",
            "source_title": "Owner Study Note",
            "source_author": "Owner",
            "source_locator": "Sec. 2",
            "source_url": "",
            "license": "owner-written",
            "verified": True,
        },
        {
            "id": "P9003",
            "type": "modern",
            "topic": "career",
            "planet": "",
            "sign": "",
            "house": None,
            "nakshatra": "",
            "dasha_lord": "",
            "condition": "",
            "text_en": "Unverified draft passage that must never be returned.",
            "text_hi": "",
            "source_title": "Draft",
            "source_author": "Owner",
            "source_locator": "Sec. 3",
            "source_url": "",
            "license": "owner-written",
            "verified": False,
        },
    ]

    vecs_en = embedder.encode([p["text_en"] for p in passages], prefix="passage: ")
    npz_path = tmp_path / "mini_idx.npz"
    meta_path = tmp_path / "mini_meta.json"
    np.savez(
        npz_path,
        passage_vecs_en=vecs_en,
        passage_vecs_hi=np.zeros_like(vecs_en),
        passage_has_hi=np.zeros(len(passages), dtype=bool),
        topic_vecs=embedder.encode(["career job work", "travel abroad"], prefix="query: "),
        sensitive_vecs=embedder.encode(["medical medicine diagnosis"], prefix="query: "),
    )
    meta_path.write_text(json.dumps({
        "passages": passages,
        "topic_labels": ["career", "travel"],
        "sensitive_categories": ["medical"],
    }), encoding="utf-8")

    mini_engine = rag_mod.RagEngine(index_npz=npz_path, meta_json=meta_path, embedder=embedder)
    q_vec = mini_engine.embed_query("मेरा करियर और नौकरी का काम कैसा रहेगा?")
    res = mini_engine.retrieve_passages(q_vec, _sample_chart(), ["career"], top_k=6)
    ids = [r["id"] for r in res]
    assert "P9001" in ids
    assert "P9003" not in ids  # unverified must be ignored!


def test_followup_resolution_and_forbidden_words_absent():
    sample_chart = _sample_chart()
    rules_en = rules_mod.load_rules(lang="en")
    rules_hi = rules_mod.load_rules(lang="hi")
    allowed = {r["rule_id"] for r in rules_en}
    prods_en = shop_mod.load_products(lang="en")
    prods_hi = shop_mod.load_products(lang="hi")

    # Follow-up question with previous user message & topics
    reply, topics = narrator.grounded_chat_reply(
        prompt="what about next year?",
        chart=sample_chart,
        rules=rules_en,
        allowed_ids=allowed,
        products=prods_en,
        latest_topics=["career"],
        history=[{"role": "user", "content": "Will my career be stable?"}],
        lang="en",
        use_ai=False,
    )
    assert reply["is_referral"] is False
    assert "career" in topics
    assert any("Mahadasha" in s["text"] or "Antardasha" in s["text"] for s in reply["sentences"])

    # No forbidden words in EN/HI topical, sensitive, off-topic replies
    checks = [
        ("en", rules_en, prods_en, "Will my career be stable?"),
        ("hi", rules_hi, prods_hi, "मेरा करियर कैसा रहेगा?"),
        ("en", rules_en, prods_en, "Should I invest all my savings in mutual funds?"),
        ("hi", rules_hi, prods_hi, "मैं बहुत निराश हूँ और आत्महत्या करने का सोच रहा हूँ"),
        ("en", rules_en, prods_en, "What is the weather forecast today?"),
    ]
    for lang, rset, pset, prompt in checks:
        out, _ = narrator.grounded_chat_reply(prompt, sample_chart, rset, allowed, pset, lang=lang, use_ai=False)
        blob = json.dumps(out, ensure_ascii=False)
        assert not FORBIDDEN_RE.search(blob), f"Forbidden word in {prompt}: {blob}"


def test_faithfulness_drop_fallback_missing_index_and_daily_cap(monkeypatch):
    sample_chart = _sample_chart()
    rules_en = rules_mod.load_rules(lang="en")
    allowed = {r["rule_id"] for r in rules_en} | rag_mod.load_verified_passage_ids()
    prods_en = shop_mod.load_products(lang="en")

    # 1. Faithfulness verifier drops unsupported sentence claiming something unrelated to R01
    evidence = {"R01": {"interpretation": "A direct, action-oriented outlook often shapes how you start new things."}}
    bad_sents = [{"text": "You will buy a silver yacht next Wednesday afternoon.", "rule_ids": ["R01"]}]
    kept, warns = verify_faithfulness(bad_sents, evidence)
    assert kept == []
    assert warns

    # 2. Missing RAG index silently falls back to keyword pipeline with identical response shape
    orig_engine = rag_mod.get_rag_engine()
    try:
        rag_mod.reset_rag_cache(engine=None, mark_loaded=True)
        fb_reply, _ = narrator.grounded_chat_reply(
            "Will my career be stable?",
            sample_chart, rules_en, allowed, prods_en, lang="en", use_ai=False,
        )
        assert fb_reply["role"] == "assistant"
        assert fb_reply["is_referral"] is False
        assert "sentences" in fb_reply and "picked" in fb_reply and "sources" in fb_reply
    finally:
        rag_mod.reset_rag_cache(engine=orig_engine, mark_loaded=(orig_engine is not None))

    # 3. Daily cap reached falls back silently to built-in output
    security.reset_global_llm_quota()
    monkeypatch.setenv("ANTHROPIC_API_KEY", "fake-key")
    monkeypatch.setenv("LLM_DAILY_CALL_CAP", "0")
    cap_reply, _ = narrator.grounded_chat_reply(
        "Will my career be stable?",
        sample_chart, rules_en, allowed, prods_en, lang="en", use_ai=True,
    )
    assert cap_reply["role"] == "assistant"
    assert cap_reply["sentences"]
    assert all(s["rule_ids"][0] in allowed or s["rule_ids"] == [GENERAL_TAG] for s in cap_reply["sentences"])
