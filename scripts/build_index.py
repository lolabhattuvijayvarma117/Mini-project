#!/usr/bin/env python3
"""Build normalized embedding index (backend/data/rag_index.npz + rag_meta.json) on CPU."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
APP_DIR = ROOT / "backend" / "app"
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

from exemplars import SENSITIVE_EXEMPLARS, TOPIC_EXEMPLARS  # noqa: E402
from rag_embedder import (  # noqa: E402
    DEFAULT_MODEL_DIR,
    MODEL_LICENSE,
    MODEL_REPO,
    CompactE5Embedder,
    prepare_compact_model,
)

ALLOWED_LICENSES = {"public-domain", "cc-by", "owner-written", "licensed"}
DEFAULT_PASSAGES_DIR = ROOT / "data" / "passages"
DEFAULT_INDEX_NPZ = ROOT / "backend" / "data" / "rag_index.npz"
DEFAULT_META_JSON = ROOT / "backend" / "data" / "rag_meta.json"


def load_indexable_passages(passages_dir: Path = DEFAULT_PASSAGES_DIR) -> list[dict]:
    items: list[dict] = []
    for path in sorted(passages_dir.glob("*.jsonl")):
        with open(path, encoding="utf-8") as fh:
            for raw in fh:
                line = raw.strip()
                if not line:
                    continue
                row = json.loads(line)
                if row.get("verified") is True and row.get("license") in ALLOWED_LICENSES:
                    items.append(row)
    return items


def build_index(
    passages_dir: Path = DEFAULT_PASSAGES_DIR,
    model_dir: Path = DEFAULT_MODEL_DIR,
    index_npz: Path = DEFAULT_INDEX_NPZ,
    meta_json: Path = DEFAULT_META_JSON,
    prepare_model: bool = True,
) -> dict:
    if prepare_model:
        prepare_compact_model(model_dir)

    embedder = CompactE5Embedder(model_dir)
    passages = load_indexable_passages(passages_dir)

    texts_en = [p.get("text_en", "").strip() for p in passages]
    texts_hi = [(p.get("text_hi") or "").strip() for p in passages]
    has_hi = np.array([bool(t) for t in texts_hi], dtype=bool)

    vecs_en = embedder.encode(texts_en, prefix="passage: ")
    vecs_hi = np.zeros_like(vecs_en)
    hi_indices = [i for i, flag in enumerate(has_hi) if flag]
    if hi_indices:
        hi_vecs = embedder.encode([texts_hi[i] for i in hi_indices], prefix="passage: ")
        for slot, orig_i in enumerate(hi_indices):
            vecs_hi[orig_i] = hi_vecs[slot]

    topic_texts: list[str] = []
    topic_labels: list[str] = []
    for topic, examples in TOPIC_EXEMPLARS.items():
        for ex in examples:
            topic_texts.append(ex)
            topic_labels.append(topic)
    topic_vecs = embedder.encode(topic_texts, prefix="query: ")

    sens_texts = [s["text"] for s in SENSITIVE_EXEMPLARS]
    sens_cats = [s["category"] for s in SENSITIVE_EXEMPLARS]
    sens_vecs = embedder.encode(sens_texts, prefix="query: ")

    index_npz.parent.mkdir(parents=True, exist_ok=True)
    np.savez(
        index_npz,
        passage_vecs_en=vecs_en,
        passage_vecs_hi=vecs_hi,
        passage_has_hi=has_hi,
        topic_vecs=topic_vecs,
        sensitive_vecs=sens_vecs,
    )

    meta = {
        "model": MODEL_REPO,
        "license": MODEL_LICENSE,
        "dim": 384,
        "passages": passages,
        "topic_labels": topic_labels,
        "topic_exemplars": topic_texts,
        "sensitive_categories": sens_cats,
        "sensitive_exemplars": sens_texts,
    }
    meta_json.write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")

    return {
        "model": MODEL_REPO,
        "license": MODEL_LICENSE,
        "passages_indexed": len(passages),
        "topic_exemplars": len(topic_texts),
        "sensitive_exemplars": len(sens_texts),
        "index_kb": round(index_npz.stat().st_size / 1024, 1),
        "meta_kb": round(meta_json.stat().st_size / 1024, 1),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Build normalized vector index for Jyoti RAG.")
    parser.add_argument("--passages-dir", type=Path, default=DEFAULT_PASSAGES_DIR)
    parser.add_argument("--model-dir", type=Path, default=DEFAULT_MODEL_DIR)
    parser.add_argument("--index-npz", type=Path, default=DEFAULT_INDEX_NPZ)
    parser.add_argument("--meta-json", type=Path, default=DEFAULT_META_JSON)
    args = parser.parse_args()

    summary = build_index(
        passages_dir=args.passages_dir,
        model_dir=args.model_dir,
        index_npz=args.index_npz,
        meta_json=args.meta_json,
    )
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
