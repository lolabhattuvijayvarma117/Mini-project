"""Citation and faithfulness verifier: every sentence must cite valid IDs and be supported."""

from __future__ import annotations

import re
from typing import Any

GENERAL_TAG = "GENERAL"

_TOKEN_RE = re.compile(r"[a-zA-Z0-9\u0900-\u097F]{3,}")
_STOPWORDS = {
    "the", "and", "for", "with", "that", "this", "from", "your", "you", "are",
    "often", "may", "can", "into", "through", "about", "during", "over", "period",
    "tend", "tends", "their", "have", "will", "not", "only", "when", "what",
    "यह", "अक्सर", "आपकी", "आपके", "लिए", "और", "में", "से", "है", "हैं", "सकता",
}


def _content_tokens(text: str) -> set[str]:
    toks = {t.lower() for t in _TOKEN_RE.findall(text)}
    return {t for t in toks if t not in _STOPWORDS}


def verify_reading(sentences: list[dict], allowed_ids: set[str]) -> tuple[list[dict], list[str]]:
    """sentences: [{'text': str, 'rule_ids': [str, ...]}, ...]

    Returns (clean_sentences, warnings). Unknown rule IDs are removed and reported.
    A sentence left with no valid ID is tagged GENERAL, so the reader can see it is
    not backed by a rule."""
    clean, warnings = [], []
    for s in sentences:
        text = str(s.get("text", "")).strip()
        if not text:
            continue
        raw_ids = s.get("rule_ids") or []
        valid = [rid for rid in raw_ids if rid in allowed_ids]
        for rid in raw_ids:
            if rid not in allowed_ids:
                warnings.append(f"Removed unknown rule ID '{rid}' from a sentence.")
        clean.append({"text": text, "rule_ids": valid or [GENERAL_TAG]})
    return clean, warnings


def _lexical_supported(sent_text: str, cited_texts: list[str]) -> bool:
    s_toks = _content_tokens(sent_text)
    if not s_toks:
        return True
    ref_toks: set[str] = set()
    for rt in cited_texts:
        ref_toks |= _content_tokens(rt)
    if not ref_toks:
        return False
    overlap = s_toks & ref_toks
    if len(overlap) >= 2:
        return True
    jaccard = len(overlap) / max(1, len(s_toks))
    return jaccard >= 0.25


def verify_faithfulness(
    sentences: list[dict],
    evidence_by_id: dict[str, dict[str, Any]],
    embed_fn=None,
    sim_threshold: float = 0.78,
) -> tuple[list[dict], list[str]]:
    """Verify each cited sentence against its cited evidence items (embedding sim or lexical overlap).
    Unsupported cited sentences are dropped cleanly; GENERAL sentences remain allowed."""
    kept: list[dict] = []
    warnings: list[str] = []

    for s in sentences:
        text = str(s.get("text", "")).strip()
        if not text:
            continue
        rids = [rid for rid in (s.get("rule_ids") or []) if rid != GENERAL_TAG]
        if not rids:
            kept.append({"text": text, "rule_ids": [GENERAL_TAG]})
            continue

        cited_texts: list[str] = []
        valid_rids: list[str] = []
        for rid in rids:
            item = evidence_by_id.get(rid)
            if item:
                valid_rids.append(rid)
                for key in ("interpretation", "text_en", "text_hi"):
                    val = (item.get(key) or "").strip()
                    if val:
                        cited_texts.append(val)

        if not valid_rids or not cited_texts:
            warnings.append(f"Dropped sentence with unresolvable citations: {rids}")
            continue

        supported = _lexical_supported(text, cited_texts)
        if not supported and embed_fn is not None:
            try:
                vecs = embed_fn([text] + cited_texts)
                q = vecs[0]
                refs = vecs[1:]
                max_sim = float((refs @ q).max())
                supported = max_sim >= sim_threshold
            except Exception:
                supported = False

        if supported:
            kept.append({"text": text, "rule_ids": valid_rids})
        else:
            warnings.append(f"Dropped unsupported sentence citing {valid_rids}.")

    return kept, warnings
