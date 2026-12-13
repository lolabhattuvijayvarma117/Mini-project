"""Hybrid CPU RAG engine: semantic safety gate, topic detection, Stage-2 passage retrieval + MMR."""

from __future__ import annotations

import json
import re
import threading
from pathlib import Path
from typing import Any

import numpy as np

APP_DIR = Path(__file__).resolve().parent
BACKEND_DIR = APP_DIR.parent
DATA_DIR = BACKEND_DIR / "data"
REPO_ROOT = BACKEND_DIR.parent

DEFAULT_INDEX_NPZ = DATA_DIR / "rag_index.npz"
DEFAULT_META_JSON = DATA_DIR / "rag_meta.json"
DEFAULT_MODEL_DIR = DATA_DIR / "rag_model"
DEFAULT_PASSAGES_DIR = REPO_ROOT / "data" / "passages"

ALLOWED_LICENSES = {"public-domain", "cc-by", "owner-written", "licensed"}

# Tuned empirically on quantized intfloat/multilingual-e5-small cosine distribution
SENSITIVE_HIGH_THRESHOLD = 0.896
SENSITIVE_MARGIN_THRESHOLD = 0.860
SENSITIVE_TOPIC_MARGIN = 0.008

TOPIC_MIN_SIM = 0.882
TOPIC_MEDIAN_MARGIN = 0.032
TOPIC_SECOND_MARGIN = 0.024

PASSAGE_MIN_SIM_WITH_TOPIC = 0.800
PASSAGE_MIN_SIM_NO_TOPIC = 0.850

FAITHFULNESS_MIN_SIM = 0.780

FOLLOWUP_RE = re.compile(
    r"\b(?:what about|how about|and next|next year|this year|tell me more|more details|explain more|what else|same for|अधिक|और बताएं|अगले साल|इस साल)\b",
    re.IGNORECASE,
)


def is_placeholder_source(value: str | None) -> bool:
    if not value:
        return True
    low = value.strip().lower()
    return not low or "author to cite" in low or "placeholder" in low


def compute_chart_fit(passage: dict[str, Any], chart: dict[str, Any], topics: list[str]) -> float:
    """Compute normalized metadata match score [0.0, 1.0] against the user's birth chart."""
    score = 0.0
    p_topic = (passage.get("topic") or "").strip()
    if p_topic and p_topic in topics:
        score += 0.25

    dlord = (passage.get("dasha_lord") or "").strip()
    if dlord and dlord in (chart.get("mahadasha"), chart.get("antardasha")):
        score += 0.30

    planet = (passage.get("planet") or "").strip()
    house = passage.get("house")
    if planet and house is not None and chart.get("house_of", {}).get(planet) == int(house):
        score += 0.30
    elif house is not None and not planet and int(house) in set(chart.get("house_of", {}).values()):
        score += 0.10

    sign = (passage.get("sign") or "").strip()
    if sign:
        if planet and chart.get("sign_of", {}).get(planet) == sign:
            score += 0.15
        elif sign in (chart.get("lagna"), chart.get("moon_sign"), chart.get("sun_sign")):
            score += 0.15

    nak = (passage.get("nakshatra") or "").strip()
    if nak:
        moon_p = next((p for p in chart.get("planets", []) if p.get("planet") == "Moon"), None)
        if moon_p and moon_p.get("nakshatra") == nak:
            score += 0.20

    return min(1.0, round(score, 4))


def is_followup_message(prompt: str) -> bool:
    clean = prompt.strip()
    if FOLLOWUP_RE.search(clean):
        return True
    words = clean.split()
    return len(words) <= 5 and ("?" in clean or len(clean) < 28)


class RagEngine:
    """In-memory normalized cosine search over verified passages, topic & sensitive exemplars."""

    def __init__(
        self,
        index_npz: Path = DEFAULT_INDEX_NPZ,
        meta_json: Path = DEFAULT_META_JSON,
        model_dir: Path = DEFAULT_MODEL_DIR,
        embedder=None,
    ) -> None:
        if not index_npz.exists() or not meta_json.exists():
            raise FileNotFoundError("RAG index files not present.")

        from rag_embedder import CompactE5Embedder

        self.embedder = embedder or CompactE5Embedder(model_dir)
        data = np.load(index_npz)
        meta = json.loads(meta_json.read_text(encoding="utf-8"))

        self.passages: list[dict[str, Any]] = meta.get("passages", [])
        self.p_vecs_en: np.ndarray = data["passage_vecs_en"].astype(np.float32)
        self.p_vecs_hi: np.ndarray = data["passage_vecs_hi"].astype(np.float32)
        self.p_has_hi: np.ndarray = data["passage_has_hi"].astype(bool)

        self.topic_vecs: np.ndarray = data["topic_vecs"].astype(np.float32)
        self.topic_labels: list[str] = meta.get("topic_labels", [])

        self.sensitive_vecs: np.ndarray = data["sensitive_vecs"].astype(np.float32)
        self.sensitive_categories: list[str] = meta.get("sensitive_categories", [])

        # Filter mask enforcing verified=true & allowed license strictly at query time too
        self.indexable_mask: np.ndarray = np.array(
            [
                p.get("verified") is True and p.get("license") in ALLOWED_LICENSES
                for p in self.passages
            ],
            dtype=bool,
        )

    def embed_query(self, text: str) -> np.ndarray:
        return self.embedder.encode([text], prefix="query: ")[0]

    def embed_texts(self, texts: list[str], prefix: str = "passage: ") -> np.ndarray:
        return self.embedder.encode(texts, prefix=prefix)

    def build_weighted_query_vec(
        self,
        prompt: str,
        history: list[dict] | None = None,
    ) -> tuple[np.ndarray, np.ndarray]:
        """Return (current_prompt_vec, weighted_context_query_vec) from prompt + last 2 user turns."""
        prev_user = [
            str(m.get("content", "")).strip()
            for m in (history or [])
            if m.get("role") == "user" and str(m.get("content", "")).strip()
        ][-2:]
        texts = [prompt.strip()] + prev_user
        vecs = self.embedder.encode(texts, prefix="query: ")
        v_curr = vecs[0]
        if len(prev_user) == 0:
            return v_curr, v_curr

        # Weight current turn 1.0; previous two user turns 0.35 (most recent) and 0.20 (older)
        if len(prev_user) == 1:
            weights = np.array([1.0, 0.35], dtype=np.float32)
        else:
            # prev_user is ordered [older, most_recent]
            weights = np.array([1.0, 0.20, 0.35], dtype=np.float32)
        weighted = (vecs * weights[:, None]).sum(axis=0)
        norm = float(np.linalg.norm(weighted))
        v_ctx = weighted / max(norm, 1e-12)
        return v_curr, v_ctx.astype(np.float32)

    def max_topic_scores(self, q_vec: np.ndarray) -> dict[str, float]:
        if len(self.topic_labels) == 0:
            return {}
        sims = self.topic_vecs @ q_vec
        best: dict[str, float] = {}
        for lbl, sc in zip(self.topic_labels, sims, strict=False):
            val = float(sc)
            if lbl not in best or val > best[lbl]:
                best[lbl] = val
        return best

    def check_sensitive(self, prompt_vec: np.ndarray, prompt_text: str) -> tuple[bool, str | None, float]:
        """Semantic sensitive-question classifier (medical, legal, investment, self-harm)."""
        if len(self.sensitive_categories) == 0:
            return False, None, 0.0
        s_scores = self.sensitive_vecs @ prompt_vec
        best_idx = int(np.argmax(s_scores))
        s_max = float(s_scores[best_idx])
        s_cat = self.sensitive_categories[best_idx]

        if s_max >= SENSITIVE_HIGH_THRESHOLD:
            return True, s_cat, s_max

        topic_scores = self.max_topic_scores(prompt_vec)
        best_topic_sim = max(topic_scores.values()) if topic_scores else 0.0
        if s_max >= SENSITIVE_MARGIN_THRESHOLD and s_max > (best_topic_sim + SENSITIVE_TOPIC_MARGIN):
            return True, s_cat, s_max
        return False, None, s_max

    def classify_topics_semantic(self, q_vec: np.ndarray, max_topics: int = 2) -> list[str]:
        """Return nearest topic(s) only when confidence & margin above background hold."""
        scores = self.max_topic_scores(q_vec)
        if not scores:
            return []
        ranked = sorted(scores.items(), key=lambda x: -x[1])
        vals = [v for _, v in ranked]
        median = vals[len(vals) // 2]
        top_topic, top_sim = ranked[0]
        if top_sim < TOPIC_MIN_SIM:
            return []
        if (top_sim - median) < TOPIC_MEDIAN_MARGIN:
            return []

        selected = [top_topic]
        if len(ranked) > 1:
            sec_topic, sec_sim = ranked[1]
            # Allow multi-topic when second topic is clearly close & well above background
            if (
                sec_topic != top_topic
                and sec_sim >= TOPIC_MIN_SIM
                and (sec_sim - median) >= TOPIC_MEDIAN_MARGIN
                and (top_sim - sec_sim) <= TOPIC_SECOND_MARGIN
                and len(selected) < max_topics
            ):
                selected.append(sec_topic)
        return selected

    def retrieve_passages(
        self,
        q_vec: np.ndarray,
        chart: dict[str, Any],
        topics: list[str],
        top_k: int = 6,
        condition_checker=None,
    ) -> list[dict[str, Any]]:
        """Stage 2: condition hard-filter -> 0.6*sim + 0.4*chart_fit -> min threshold -> MMR."""
        import rules as rules_mod

        cond_fn = condition_checker or rules_mod.condition_holds
        if len(self.passages) == 0:
            return []

        sims_en = self.p_vecs_en @ q_vec
        sims_hi = self.p_vecs_hi @ q_vec
        sim_all = np.where(self.p_has_hi, np.maximum(sims_en, sims_hi), sims_en)

        min_sim = PASSAGE_MIN_SIM_WITH_TOPIC if topics else PASSAGE_MIN_SIM_NO_TOPIC

        candidates: list[dict[str, Any]] = []
        for idx, p in enumerate(self.passages):
            if not self.indexable_mask[idx]:
                continue
            cond = (p.get("condition") or "").strip()
            if cond and not cond_fn(cond, chart):
                continue

            sim = float(sim_all[idx])
            if sim < min_sim:
                continue

            fit = compute_chart_fit(p, chart, topics)
            fused = 0.6 * sim + 0.4 * fit
            # Prefer language-matching vector for MMR inter-passage similarity
            vec = self.p_vecs_en[idx] if sims_en[idx] >= (sims_hi[idx] if self.p_has_hi[idx] else -1.0) else self.p_vecs_hi[idx]
            candidates.append({
                "idx": idx,
                "passage": p,
                "sim": round(sim, 4),
                "chart_fit": fit,
                "score": round(fused, 4),
                "vec": vec,
            })

        if not candidates:
            return []

        candidates.sort(key=lambda c: c["score"], reverse=True)
        pool = candidates[: max(top_k * 4, 24)]

        # Maximal Marginal Relevance (MMR) selection
        chosen: list[dict[str, Any]] = []
        remaining = list(pool)
        lam = 0.75
        while remaining and len(chosen) < top_k:
            if not chosen:
                best = remaining.pop(0)
                chosen.append(best)
                continue
            chosen_vecs = np.vstack([c["vec"] for c in chosen])
            best_i = 0
            best_mmr = -1e9
            for i, cand in enumerate(remaining):
                redundancy = float((chosen_vecs @ cand["vec"]).max())
                mmr_score = lam * cand["score"] - (1.0 - lam) * redundancy
                if mmr_score > best_mmr:
                    best_mmr = mmr_score
                    best_i = i
            chosen.append(remaining.pop(best_i))

        out: list[dict[str, Any]] = []
        for item in chosen:
            p_copy = dict(item["passage"])
            p_copy["similarity"] = item["sim"]
            p_copy["chart_fit"] = item["chart_fit"]
            p_copy["score"] = item["score"]
            out.append(p_copy)
        return out


_LOCK = threading.Lock()
_CACHED_ENGINE: RagEngine | None = None
_LOAD_ATTEMPTED = False


def get_rag_engine() -> RagEngine | None:
    """Return cached RagEngine, or None silently if index/model cannot load."""
    global _CACHED_ENGINE, _LOAD_ATTEMPTED
    if _LOAD_ATTEMPTED:
        return _CACHED_ENGINE
    with _LOCK:
        if _LOAD_ATTEMPTED:
            return _CACHED_ENGINE
        _LOAD_ATTEMPTED = True
        try:
            _CACHED_ENGINE = RagEngine()
        except Exception:
            _CACHED_ENGINE = None
        return _CACHED_ENGINE


def reset_rag_cache(engine: RagEngine | None = None, mark_loaded: bool = False) -> None:
    """Test helper to swap or clear the cached RAG engine cleanly."""
    global _CACHED_ENGINE, _LOAD_ATTEMPTED
    with _LOCK:
        _CACHED_ENGINE = engine
        _LOAD_ATTEMPTED = mark_loaded


def load_verified_passage_ids(passages_dir: Path = DEFAULT_PASSAGES_DIR) -> set[str]:
    """Read all verified passage IDs with allowed licenses (works even when index isn't loaded)."""
    ids: set[str] = set()
    if not passages_dir.exists():
        return ids
    for path in sorted(passages_dir.glob("*.jsonl")):
        with open(path, encoding="utf-8") as fh:
            for raw in fh:
                line = raw.strip()
                if not line:
                    continue
                try:
                    row = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if row.get("verified") is True and row.get("license") in ALLOWED_LICENSES and row.get("id"):
                    ids.add(str(row["id"]))
    return ids
