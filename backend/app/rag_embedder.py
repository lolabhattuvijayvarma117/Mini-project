"""Lightweight CPU-only multilingual embedder backed by quantized intfloat/multilingual-e5-small ONNX (MIT).

Uses a pruned English + Devanagari + Latin/punctuation Unigram vocabulary (~90k tokens)
with exact row-sliced word embeddings so server RSS stays well under 400 MB (~268 MB live)
and runtime requires zero external downloads.
"""

from __future__ import annotations

import json
import os
import re
import threading
import unicodedata
from pathlib import Path

import numpy as np

MODEL_REPO = "Xenova/multilingual-e5-small"
MODEL_LICENSE = "MIT"
DEFAULT_MODEL_DIR = Path(__file__).resolve().parent.parent / "data" / "rag_model"

KEEP_TOKEN_RE = re.compile(r"^[a-zA-Z0-9\u0900-\u097F▁\.,!?;:'\"()\-\/]+$")


def _read_varint(buf: bytes, pos: int) -> tuple[int, int]:
    val = 0
    shift = 0
    while True:
        b = buf[pos]
        pos += 1
        val |= (b & 0x7F) << shift
        if not (b & 0x80):
            return val, pos
        shift += 7


def _encode_varint(n: int) -> bytes:
    out = bytearray()
    while n >= 0x80:
        out.append((n & 0x7F) | 0x80)
        n >>= 7
    out.append(n)
    return bytes(out)


def prepare_compact_model(target_dir: Path = DEFAULT_MODEL_DIR, force: bool = False) -> Path:
    """Download Xenova/multilingual-e5-small quantized ONNX and compact it for EN/HI CPU runtime."""
    onnx_out = target_dir / "model_compact.onnx"
    vocab_out = target_dir / "vocab_compact.tsv"
    if not force and onnx_out.exists() and vocab_out.exists():
        return target_dir

    os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
    from huggingface_hub import hf_hub_download

    target_dir.mkdir(parents=True, exist_ok=True)
    tok_path = hf_hub_download(MODEL_REPO, "tokenizer.json")
    onnx_path = hf_hub_download(MODEL_REPO, "onnx/model_quantized.onnx")

    with open(tok_path, encoding="utf-8") as fh:
        raw_tok = json.load(fh)
    orig_vocab = raw_tok["model"]["vocab"]

    kept_items: list[tuple[int, str, float]] = []
    for idx, (piece, score) in enumerate(orig_vocab):
        if idx < 10 or (len(piece) == 1 and ord(piece) < 128) or KEEP_TOKEN_RE.match(piece):
            kept_items.append((idx, piece, float(score)))

    with open(onnx_path, "rb") as fh:
        model_bytes = fh.read()

    pos = 0
    graph_span = None
    while pos < len(model_bytes):
        tag, p2 = _read_varint(model_bytes, pos)
        fn, wt = tag >> 3, tag & 7
        if wt == 0:
            _, pos = _read_varint(model_bytes, p2)
        elif wt == 2:
            ln, p3 = _read_varint(model_bytes, p2)
            if fn == 7:
                graph_span = (pos, p3, ln)
                break
            pos = p3 + ln
        else:
            raise RuntimeError(f"Unsupported protobuf wire type {wt} in ONNX file.")

    assert graph_span is not None
    g_pos, g_start, g_len = graph_span
    g_end = g_start + g_len

    target_name = b"embeddings.word_embeddings.weight_quantized"
    p = g_start
    init_span = None
    while p < g_end:
        tag, p2 = _read_varint(model_bytes, p)
        fn, wt = tag >> 3, tag & 7
        if wt != 2:
            break
        ln, p3 = _read_varint(model_bytes, p2)
        if fn == 5 and target_name in model_bytes[p3 : p3 + ln] and ln > 1_000_000:
            init_span = (p, p3, ln)
            break
        p = p3 + ln

    assert init_span is not None
    i_tag_pos, i_start, i_len = init_span
    raw_marker = b"B+" + target_name + b"J"
    r_pos = model_bytes.find(raw_marker, i_start, i_start + i_len)
    assert r_pos != -1
    r_len, r_data_start = _read_varint(model_bytes, r_pos + len(raw_marker))
    rows_total = r_len // 384

    weights = np.frombuffer(model_bytes, dtype=np.uint8, count=r_len, offset=r_data_start).reshape(rows_total, 384)
    kept_orig_ids = np.array([x[0] for x in kept_items], dtype=np.int64)
    sliced_bytes = weights[kept_orig_ids].tobytes()

    new_tensor = (
        b"\x08" + _encode_varint(len(kept_items))
        + b"\x08" + _encode_varint(384)
        + b"\x10\x02"
        + b"B+" + target_name
        + b"J" + _encode_varint(len(sliced_bytes)) + sliced_bytes
    )
    new_init_entry = b"\x2a" + _encode_varint(len(new_tensor)) + new_tensor
    new_graph_body = (
        model_bytes[g_start:i_tag_pos]
        + new_init_entry
        + model_bytes[i_start + i_len : g_end]
    )
    new_model_bytes = (
        model_bytes[:g_pos]
        + b"\x3a" + _encode_varint(len(new_graph_body)) + new_graph_body
        + model_bytes[g_end:]
    )

    tmp_onnx = onnx_out.with_suffix(".onnx.tmp")
    tmp_onnx.write_bytes(new_model_bytes)
    os.replace(tmp_onnx, onnx_out)

    tmp_vocab = vocab_out.with_suffix(".tsv.tmp")
    with open(tmp_vocab, "w", encoding="utf-8") as fh:
        for new_id, (_, piece, score) in enumerate(kept_items):
            fh.write(f"{piece}\t{new_id}\t{score:.5f}\n")
    os.replace(tmp_vocab, vocab_out)
    return target_dir


class CompactE5Embedder:
    """Thread-safe local CPU embedder for normalized 384-dim embeddings (never makes network calls)."""

    def __init__(self, model_dir: Path = DEFAULT_MODEL_DIR) -> None:
        import onnxruntime as ort

        onnx_path = model_dir / "model_compact.onnx"
        vocab_path = model_dir / "vocab_compact.tsv"
        if not onnx_path.exists() or not vocab_path.exists():
            raise FileNotFoundError(f"Baked model files not found in {model_dir}")

        vocab: dict[str, tuple[int, float]] = {}
        with open(vocab_path, encoding="utf-8") as fh:
            for line in fh:
                piece, tid, sc = line.rstrip("\n").split("\t")
                vocab[piece] = (int(tid), float(sc))

        self._vocab = vocab
        self._max_len = min(24, max((len(k) for k in vocab), default=1))

        so = ort.SessionOptions()
        so.enable_cpu_mem_arena = False
        so.enable_mem_pattern = False
        so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_DISABLE_ALL
        so.add_session_config_entry("session.disable_prepacking", "1")
        so.intra_op_num_threads = 2
        so.inter_op_num_threads = 1
        self._sess = ort.InferenceSession(str(onnx_path), sess_options=so, providers=["CPUExecutionProvider"])
        self._lock = threading.Lock()

    def _encode_one(self, text: str, max_tokens: int = 256) -> list[int]:
        clean = unicodedata.normalize("NFC", text.strip())
        if not clean:
            return [0, 2]
        s = "▁" + re.sub(r"\s+", "▁", clean)
        n = len(s)
        best: list[tuple[float, int, int]] = [(-1e18, 0, 3)] * (n + 1)
        best[0] = (0.0, 0, 0)
        vocab = self._vocab
        max_len = self._max_len
        for i in range(n):
            cur = best[i][0]
            if cur <= -1e17:
                continue
            lim = min(n, i + max_len)
            for j in range(i + 1, lim + 1):
                entry = vocab.get(s[i:j])
                if entry is not None:
                    cand = cur + entry[1]
                    if cand > best[j][0]:
                        best[j] = (cand, i, entry[0])
            if best[i + 1][0] <= -1e17:
                best[i + 1] = (cur - 20.0, i, 3)

        ids: list[int] = []
        pos = n
        while pos > 0:
            _, prev, tid = best[pos]
            ids.append(tid)
            pos = prev
        ids.reverse()
        return [0] + ids[: max_tokens - 2] + [2]

    def encode(self, texts: list[str], prefix: str = "query: ", batch_size: int = 32) -> np.ndarray:
        if not texts:
            return np.zeros((0, 384), dtype=np.float32)

        all_vecs: list[np.ndarray] = []
        for start in range(0, len(texts), batch_size):
            batch = [f"{prefix}{t}" if prefix else t for t in texts[start : start + batch_size]]
            encoded = [self._encode_one(t) for t in batch]
            max_len = max(len(ids) for ids in encoded)
            input_ids = np.ones((len(encoded), max_len), dtype=np.int64)
            mask = np.zeros((len(encoded), max_len), dtype=np.int64)
            for row_i, ids in enumerate(encoded):
                input_ids[row_i, : len(ids)] = ids
                mask[row_i, : len(ids)] = 1
            tids = np.zeros_like(input_ids)

            with self._lock:
                out = self._sess.run(
                    None, {"input_ids": input_ids, "attention_mask": mask, "token_type_ids": tids}
                )[0]

            m = mask[..., None].astype(np.float32)
            pooled = (out * m).sum(axis=1) / np.maximum(m.sum(axis=1), 1e-9)
            norms = np.linalg.norm(pooled, axis=1, keepdims=True)
            all_vecs.append((pooled / np.maximum(norms, 1e-12)).astype(np.float32))

        return np.vstack(all_vecs)
