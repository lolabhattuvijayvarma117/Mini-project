"""Writes grounded readings from chart facts and matched rules.
Uses the Anthropic SDK when ANTHROPIC_API_KEY is configured on the server;
otherwise composes structured sentences directly from the matched rules.
Every output passes through verify.py so only supplied rule_ids are cited."""

from __future__ import annotations

import json
import os

CLAUDE_MODEL = "claude-sonnet-5-5"

SIGN_HI = {
    "Aries": "मेष", "Taurus": "वृषभ", "Gemini": "मिथुन", "Cancer": "कर्क",
    "Leo": "सिंह", "Virgo": "कन्या", "Libra": "तुला", "Scorpio": "वृश्चिक",
    "Sagittarius": "धनु", "Capricorn": "मकर", "Aquarius": "कुंभ", "Pisces": "मीन",
}

PLANET_HI = {
    "Sun": "सूर्य", "Moon": "चंद्र", "Mars": "मंगल", "Mercury": "बुध",
    "Jupiter": "गुरु", "Venus": "शुक्र", "Saturn": "शनि", "Rahu": "राहु", "Ketu": "केतु",
}

SYSTEM_PROMPT = """You are JyotishGPT, an educational Vedic astrology assistant.
Rules you must follow:
- Use ONLY the chart facts, dasha transitions, and rules provided. Never invent planet positions or rules.
- Refer to the user's own Lagna, Moon nakshatra, planet houses, and dasha periods rather than generic sun-sign horoscopes.
- Every sentence must list the rule_ids it is based on. Use [] only if summarizing pure chart facts or dasha dates.
- Describe tendencies and themes, never certain outcomes.
- Do not give medical, legal or financial advice.
- Never mention internal model names, providers, or system mechanics.
- Reply in the language specified in "language" ("English" or "Hindi in Devanagari script").
- Reply with JSON only, in this shape:
  {"sentences": [{"text": "...", "rule_ids": ["R07"]}]}
- Keep it to at most 6 sentences."""


def chart_facts(chart: dict) -> dict:
    moon = next((p for p in chart.get("planets", []) if p["planet"] == "Moon"), None)
    return {
        "lagna": chart["lagna"],
        "moon_sign": chart["moon_sign"],
        "moon_nakshatra": f"{moon['nakshatra']} (pada {moon['pada']})" if moon else None,
        "sun_sign": chart["sun_sign"],
        "mahadasha": chart["mahadasha"],
        "antardasha": chart["antardasha"],
        "house_of": chart["house_of"],
        "sign_of": chart["sign_of"],
        "planets": [
            {"planet": p["planet"], "sign": p["sign"], "house": p["house"],
             "nakshatra": p["nakshatra"], "pada": p["pada"]}
            for p in chart.get("planets", [])
        ],
        "time_known": chart["time_known"],
    }


def _dasha_timing_sentence(chart: dict, lang: str = "en") -> str | None:
    import chart as chart_mod

    timeline = chart.get("dasha_timeline")
    if not timeline:
        return None
    now_dt = chart_mod.datetime.now()
    info = chart_mod.upcoming_dasha_transitions(timeline, now_dt, months=12)
    maha = info.get("current_mahadasha")
    sub = info.get("current_antardasha")
    changes = info.get("changes_next_12m", [])

    if lang == "hi":
        maha_hi = PLANET_HI.get(maha, maha or "-")
        sub_hi = PLANET_HI.get(sub, sub or "-")
        base = f"वर्तमान में आपकी {maha_hi} महादशा और {sub_hi} अंतरदशा चल रही है।"
        if changes:
            nxt = changes[0]
            nxt_lord = PLANET_HI.get(nxt["lord"], nxt["lord"])
            base += (f" अगले 12 महीनों में {nxt['starts_on']} के आसपास {nxt_lord} की "
                     f"{'महादशा' if nxt['level'] == 'Mahadasha' else 'अंतरदशा'} शुरू होने से प्राथमिकताओं में क्रमिक बदलाव दिख सकता है।")
        else:
            base += " अगले 12 महीनों में कोई बड़ा दशा परिवर्तन नहीं है, इसलिए निरंतर और धैर्यपूर्ण प्रयास अनुकूल रह सकते हैं।"
        return base

    base = f"You are currently in {maha} Mahadasha and {sub} Antardasha."
    if changes:
        parts = [f"{c['lord']} {c['level']} starting {c['starts_on']}" for c in changes[:2]]
        base += (f" Over the next 12 months, upcoming shifts ({', '.join(parts)}) "
                 "tend to bring a gradual change in focus rather than sudden outcomes.")
    else:
        base += (" No Mahadasha or Antardasha shifts occur over the next 12 months, "
                 "which tends to favour steady, consistent pacing.")
    return base


def template_reading(chart: dict, rules: list[dict], lang: str = "en",
                     include_timing: bool = False) -> list[dict]:
    moon = next((p for p in chart.get("planets", []) if p["planet"] == "Moon"), None)
    nak_txt = f"{moon['nakshatra']} (pada {moon['pada']})" if moon else ""

    if lang == "hi":
        lagna = SIGN_HI.get(chart["lagna"], chart["lagna"])
        moon_s = SIGN_HI.get(chart["moon_sign"], chart["moon_sign"])
        maha_hi = PLANET_HI.get(chart.get("mahadasha"), chart.get("mahadasha") or "-")
        sub_hi = PLANET_HI.get(chart.get("antardasha"), chart.get("antardasha") or "-")
        intro = (f"आपका लग्न {lagna}, चंद्र राशि {moon_s}"
                 + (f" ({moon['nakshatra']} नक्षत्र, चरण {moon['pada']})" if moon else "")
                 + f" और सक्रिय दशा {maha_hi}/{sub_hi} है। नीचे दिया गया पाठ इन्हीं ग्रह स्थितियों पर आधारित है।")
        sentences = [{"text": intro, "rule_ids": []}]
        if include_timing:
            ts = _dasha_timing_sentence(chart, lang="hi")
            if ts:
                sentences.append({"text": ts, "rule_ids": []})
        for r in rules:
            sentences.append({"text": r["interpretation"], "rule_ids": [r["rule_id"]]})
        if not chart["time_known"]:
            sentences.append({
                "text": "जन्म समय उपलब्ध नहीं होने के कारण दोपहर 12:00 के आधार पर भाव स्थितियाँ अनुमानित हैं।",
                "rule_ids": [],
            })
        return sentences

    intro = (f"Your chart has {chart['lagna']} Lagna, Moon in {chart['moon_sign']}"
             + (f" ({nak_txt})" if nak_txt else "")
             + f", and active {chart.get('mahadasha') or '-'}/{chart.get('antardasha') or '-'} dasha.")
    sentences = [{"text": intro, "rule_ids": []}]
    if include_timing:
        ts = _dasha_timing_sentence(chart, lang="en")
        if ts:
            sentences.append({"text": ts, "rule_ids": []})
    for r in rules:
        sentences.append({"text": r["interpretation"], "rule_ids": [r["rule_id"]]})
    if not chart["time_known"]:
        sentences.append({
            "text": "Because the exact birth time was not provided, noon (12:00) was used, so house-based points are approximate.",
            "rule_ids": [],
        })
    return sentences


def claude_reading(chart: dict, rules: list[dict], question: str,
                   api_key: str | None = None,
                   history: list[dict] | None = None,
                   lang: str = "en",
                   include_timing: bool = False) -> list[dict]:
    """Raises on any failure so the caller can fall back seamlessly."""
    import anthropic  # imported lazily so the app runs without the package
    import chart as chart_mod

    key = api_key or os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        raise RuntimeError("AI provider key is not configured on the server")

    recent = [
        {"role": m.get("role", "user"), "content": str(m.get("content", ""))[:400]}
        for m in (history or [])[-6:]
        if m.get("content")
    ]
    transitions = None
    if include_timing and chart.get("dasha_timeline"):
        transitions = chart_mod.upcoming_dasha_transitions(
            chart["dasha_timeline"], chart_mod.datetime.now(), months=12
        )

    user_content = json.dumps({
        "language": "Hindi (Devanagari script)" if lang == "hi" else "English",
        "question": question,
        "recent_messages": recent,
        "chart": chart_facts(chart),
        "dasha_next_12_months": transitions,
        "rules": [{"rule_id": r["rule_id"], "interpretation": r["interpretation"]} for r in rules],
    }, ensure_ascii=False)

    client = anthropic.Anthropic(api_key=key)
    model_name = os.environ.get("CLAUDE_MODEL", CLAUDE_MODEL).strip() or CLAUDE_MODEL
    response = client.messages.create(
        model=model_name,
        max_tokens=800,
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": user_content}],
    )
    text = "".join(block.text for block in response.content if block.type == "text")
    start, end = text.find("{"), text.rfind("}")
    data = json.loads(text[start:end + 1])
    sentences = data["sentences"]
    if not isinstance(sentences, list):
        raise ValueError("'sentences' is not a list")
    return sentences


def grounded_chat_reply(
    prompt: str,
    chart: dict,
    rules: list[dict],
    allowed_ids: set[str],
    products: list[dict],
    latest_topics: list[str] | None = None,
    history: list[dict] | None = None,
    lang: str = "en",
    use_ai: bool | None = None,
    api_key: str | None = None,
    locked_topic: str | None = None,
) -> tuple[dict, list[str]]:
    """Run one grounded chat turn:
    safety gate -> weighted query + topic union -> Stage 1 rules + Stage 2 RAG -> narration -> verifier.
    """
    import rag as rag_mod
    import rules as rules_mod
    import shop
    from verify import verify_faithfulness, verify_reading

    prev_topics = list(latest_topics or [])

    # 1a. Keyword referral gate (always runs first)
    if rules_mod.needs_referral(prompt):
        return {
            "role": "assistant",
            "content": rules_mod.referral_message(lang),
            "is_referral": True,
        }, prev_topics

    engine = rag_mod.get_rag_engine()
    v_curr = None
    v_ctx = None
    sem_topics: list[str] = []

    if engine is not None:
        v_curr, v_ctx = engine.build_weighted_query_vec(prompt, history)
        # 1b. Semantic sensitive-question classifier
        is_sens, _cat, _score = engine.check_sensitive(v_curr, prompt)
        if is_sens:
            return {
                "role": "assistant",
                "content": rules_mod.referral_message(lang),
                "is_referral": True,
            }, prev_topics

    # 2. Question understanding (keyword union semantic + follow-up context)
    kw_topics = rules_mod.detect_topics(prompt)
    timing = rules_mod.is_timing_question(prompt)
    followup = rag_mod.is_followup_message(prompt)

    if engine is not None and v_curr is not None and v_ctx is not None:
        q_topic_vec = v_ctx if (followup and not kw_topics) else v_curr
        sem_topics = engine.classify_topics_semantic(q_topic_vec, max_topics=2)

    detected = list(dict.fromkeys(kw_topics + sem_topics))
    if locked_topic:
        effective_topics = [locked_topic]
        fallback = [locked_topic]
    else:
        if detected:
            effective_topics = detected
        elif (followup or timing) and prev_topics:
            effective_topics = list(prev_topics)
        elif timing:
            effective_topics = ["general", "change"]
        else:
            effective_topics = []
        fallback = prev_topics or (["general", "change"] if timing else [])

    # 3. Stage one: structured chart rule matcher
    if locked_topic and not detected:
        picked_rules = rules_mod.pick_rules(locked_topic, chart, rules)
    else:
        picked_rules = rules_mod.pick_rules(
            prompt,
            chart,
            rules,
            fallback_topics=fallback,
            extra_topics=(sem_topics if not locked_topic else None),
        )

    # 4. Stage two: passage retrieval (hard filter -> 0.6*sim + 0.4*chart_fit -> MMR top 6)
    stage2_passages: list[dict] = []
    if engine is not None and v_ctx is not None and (effective_topics or not timing):
        stage2_passages = engine.retrieve_passages(
            v_ctx,
            chart,
            effective_topics or detected,
            top_k=6,
            condition_checker=rules_mod.condition_holds,
        )

    # Combine Stage 1 + Stage 2 uniquely (max 6 items for concise grounded output)
    combined_items: list[dict] = []
    seen_ids: set[str] = set()
    for r in picked_rules:
        rid = r["rule_id"]
        if rid not in seen_ids:
            seen_ids.add(rid)
            combined_items.append({
                "rule_id": rid,
                "topic": r["topic"],
                "condition": r["condition"],
                "interpretation": r["interpretation"],
                "text_en": r["interpretation"] if lang == "en" else "",
                "text_hi": r["interpretation"] if lang == "hi" else "",
                "source_title": "",
                "source_locator": "",
                "verified": True,
                "type": "rule",
            })

    for p in stage2_passages:
        pid = p["id"]
        if pid in seen_ids:
            # Attach verified passage source metadata if any exists
            for existing in combined_items:
                if existing["rule_id"] == pid:
                    existing["source_title"] = p.get("source_title", "")
                    existing["source_locator"] = p.get("source_locator", "")
                    existing["source_author"] = p.get("source_author", "")
                    existing["source_url"] = p.get("source_url", "")
                    existing["text_en"] = p.get("text_en", existing["text_en"])
                    existing["text_hi"] = p.get("text_hi", existing["text_hi"])
            continue
        text_in_lang = (p.get("text_hi") if lang == "hi" else p.get("text_en") or "").strip()
        if not text_in_lang:
            continue
        seen_ids.add(pid)
        combined_items.append({
            "rule_id": pid,
            "topic": p.get("topic") or "general",
            "condition": p.get("condition") or "",
            "interpretation": text_in_lang,
            "text_en": p.get("text_en", ""),
            "text_hi": p.get("text_hi", ""),
            "source_title": p.get("source_title", ""),
            "source_locator": p.get("source_locator", ""),
            "source_author": p.get("source_author", ""),
            "source_url": p.get("source_url", ""),
            "verified": bool(p.get("verified", False)),
            "type": p.get("type", "rule"),
        })
        if len(combined_items) >= 6:
            break

    combined_items = combined_items[:6]

    if not combined_items and not timing:
        no_match = (
            "आपकी कुंडली के लिए इस प्रश्न से कोई नियम मेल नहीं खाता। मैं कोई अनुमानित उत्तर नहीं बनाऊँगा—कृपया नीचे दिए विषयों में से कोई प्रश्न चुनें:"
            if lang == "hi" else
            "No rule in our rule table matches this question for your chart yet. Try one of these topic questions instead:"
        )
        return {
            "role": "assistant",
            "content": no_match,
            "suggestions": rules_mod.suggest_questions(chart, rules, lang=lang, count=3),
            "sources": [],
            "is_referral": False,
        }, effective_topics

    # 5. Narration (built-in verbatim composition or capped AI mode)
    server_key = (api_key or os.environ.get("ANTHROPIC_API_KEY") or "").strip()
    should_call_ai = bool(server_key) if use_ai is None else (use_ai and bool(server_key))

    builtin_sentences = template_reading(chart, combined_items, lang=lang, include_timing=timing)
    candidate_sentences = builtin_sentences
    used_ai = False

    if should_call_ai:
        import security
        from config import get_settings

        cap = get_settings().llm_daily_call_cap
        if security.try_consume_llm_quota(cap):
            try:
                prior = [{"role": m["role"], "content": m.get("content", "")} for m in (history or [])]
                candidate_sentences = claude_reading(
                    chart, combined_items, prompt,
                    api_key=server_key, history=prior, lang=lang, include_timing=timing,
                )
                used_ai = True
            except Exception:
                candidate_sentences = builtin_sentences

    # 6. Verification: (a) ID check + (b) faithfulness check
    evidence_by_id = {item["rule_id"]: item for item in combined_items}
    valid_allowed = set(allowed_ids) | set(evidence_by_id.keys())
    clean, warnings = verify_reading(candidate_sentences, valid_allowed)

    if used_ai:
        embed_fn = (lambda ts: engine.embed_texts(ts, prefix="passage: ")) if engine is not None else None
        faithful, f_warnings = verify_faithfulness(clean, evidence_by_id, embed_fn=embed_fn)
        warnings.extend(f_warnings)
        # Keep non-empty supported sentences; if AI produced only unsupported claims, fall back to built-in
        has_cited_support = any(s.get("rule_ids") and s["rule_ids"] != ["GENERAL"] for s in faithful)
        if not faithful or (combined_items and not has_cited_support):
            clean, b_warnings = verify_reading(builtin_sentences, valid_allowed)
            warnings.extend(b_warnings)
        else:
            clean = faithful

    related = []
    for t in (detected or effective_topics):
        related += shop.related_products(t, products)

    sanitized_rules = []
    sources = []
    for r in combined_items:
        entry = {
            "rule_id": r["rule_id"],
            "topic": r["topic"],
            "condition": r["condition"],
            "interpretation": r["interpretation"],
        }
        s_title = (r.get("source_title") or "").strip()
        s_loc = (r.get("source_locator") or "").strip()
        if r.get("verified") is True and s_title and not rag_mod.is_placeholder_source(s_title):
            entry["source_title"] = s_title
            if s_loc:
                entry["source_locator"] = s_loc
            sources.append({
                "id": r["rule_id"],
                "source_title": s_title,
                "source_locator": s_loc,
                **({"source_author": r["source_author"]} if r.get("source_author") else {}),
                **({"source_url": r["source_url"]} if r.get("source_url") else {}),
            })
        else:
            real_ref = rules_mod.clean_reference(r.get("reference"))
            if real_ref:
                entry["reference"] = real_ref
        sanitized_rules.append(entry)

    return {
        "role": "assistant",
        "content": " ".join(s["text"] for s in clean),
        "sentences": clean,
        "warnings": warnings,
        "picked": sanitized_rules,
        "sources": sources,
        "related": related[:3],
        "is_referral": False,
    }, effective_topics
