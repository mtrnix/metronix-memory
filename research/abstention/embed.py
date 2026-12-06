"""Dense encoder and on-disk embedding cache for the Step 2 pilot.

The encoder settings are fixed in ``docs/research/PROPOSAL.md``, Section 8.1. The cache
lives outside git; each vector is keyed by the model, its revision and the SHA-256 of the
exact input text, so a changed text or model can never reuse a stale vector.
"""

from __future__ import annotations

import hashlib
import logging
import os
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray

FloatArray = NDArray[np.float32]
Encode = Callable[[Sequence[str]], NDArray[np.floating]]

DEFAULT_CACHE = Path(
    os.environ.get("ABSTENTION_EMBEDDING_CACHE", Path.home() / ".cache" / "metronix-research")
)
_KEYS = "keys.txt"
_VECTORS = "vectors.npy"
SAVE_EVERY = 8192
DEFAULT_MAX_SEQ_LENGTH = 512
LOG = logging.getLogger("abstention-embed")


@dataclass(frozen=True)
class EncoderSpec:
    """A pinned dense encoder (8.1; ``item_prefix`` and the two extra models: 8.2.8).

    Callers prepend ``query_prefix`` / ``item_prefix`` themselves, so cache keys cover the
    exact prefixed text the model sees.
    """

    model: str = "BAAI/bge-small-en-v1.5"
    revision: str = "5c38ec7c405ec4b44b94cc5a9bb96e735b38267a"
    query_prefix: str = "Represent this sentence for searching relevant passages: "
    max_seq_length: int = DEFAULT_MAX_SEQ_LENGTH
    batch_size: int = 64
    item_prefix: str = ""

    @property
    def cache_name(self) -> str:
        """Cache directory name; ``-L{length}`` only for a non-default length (8.2.8)."""
        name = f"{self.model.replace('/', '--')}@{self.revision[:12]}"
        if self.max_seq_length == DEFAULT_MAX_SEQ_LENGTH:
            return name
        return f"{name}-L{self.max_seq_length}"


BGE_SMALL = EncoderSpec()
MINILM = EncoderSpec(
    "sentence-transformers/all-MiniLM-L6-v2",
    "1110a243fdf4706b3f48f1d95db1a4f5529b4d41",
    query_prefix="",
    item_prefix="",
    max_seq_length=256,
    batch_size=64,
)
E5_BASE = EncoderSpec(
    "intfloat/e5-base-v2",
    "f52bf8ec8c7124536f0efb74aca902b2995e5bcd",
    query_prefix="query: ",
    item_prefix="passage: ",
    max_seq_length=512,
    batch_size=32,
)


def text_key(spec: EncoderSpec, text: str) -> str:
    return hashlib.sha256(f"{spec.model}@{spec.revision}\n{text}".encode()).hexdigest()


def _load(directory: Path) -> tuple[list[str], FloatArray | None]:
    keys_path, vectors_path = directory / _KEYS, directory / _VECTORS
    if not keys_path.exists():
        return [], None
    keys = keys_path.read_text().split()
    vectors = np.load(vectors_path).astype(np.float32, copy=False)
    if len(keys) != vectors.shape[0]:
        raise ValueError(f"embedding cache {directory} is inconsistent; delete it and rerun")
    return keys, vectors


def _save(directory: Path, keys: list[str], vectors: FloatArray) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    np.save(directory / f"{_VECTORS}.tmp.npy", vectors)
    (directory / f"{_KEYS}.tmp").write_text("\n".join(keys) + "\n")
    (directory / f"{_VECTORS}.tmp.npy").replace(directory / _VECTORS)
    (directory / f"{_KEYS}.tmp").replace(directory / _KEYS)


def embed_cached(
    texts: Sequence[str], spec: EncoderSpec, encode: Encode, directory: Path
) -> FloatArray:
    """Vectors for ``texts`` (rows in the same order), encoding only those not cached."""
    keys = [text_key(spec, text) for text in texts]
    if len(set(keys)) != len(keys):
        raise ValueError("duplicate texts passed to embed_cached")
    known_keys, known = _load(directory)
    cached = set(known_keys)
    missing = [i for i, key in enumerate(keys) if key not in cached]
    for start in range(0, len(missing), SAVE_EVERY):
        chunk = missing[start : start + SAVE_EVERY]
        fresh = np.asarray(encode([texts[i] for i in chunk]), dtype=np.float32)
        known = fresh if known is None else np.vstack([known, fresh])
        known_keys = [*known_keys, *(keys[i] for i in chunk)]
        _save(directory, known_keys, known)
        LOG.info("embedded %d of %d new texts", start + len(chunk), len(missing))
    if known is None:
        return np.empty((0, 0), dtype=np.float32)
    row = {key: i for i, key in enumerate(known_keys)}
    return known[[row[key] for key in keys]]


def missing_count(texts: Sequence[str], spec: EncoderSpec, directory: Path) -> int:
    """How many of ``texts`` the cache does not hold yet."""
    cached = set(_load(directory)[0])
    return sum(text_key(spec, text) not in cached for text in texts)


def default_device() -> str:
    import torch

    return "mps" if torch.backends.mps.is_available() else "cpu"


def sentence_transformer_encoder(spec: EncoderSpec, device: str) -> Encode:
    """The pinned model as an ``Encode`` function, loaded on first use."""
    loaded: list[Any] = []

    def encode(texts: Sequence[str]) -> NDArray[np.floating]:
        if not loaded:
            from sentence_transformers import SentenceTransformer

            model = SentenceTransformer(spec.model, revision=spec.revision, device=device)
            if model.max_seq_length != spec.max_seq_length:  # 8.2.8: the download verifies it
                raise ValueError(
                    f"{spec.model}@{spec.revision}: pinned max_seq_length "
                    f"{model.max_seq_length} differs from the spec's {spec.max_seq_length}"
                )
            loaded.append(model)
        vectors = loaded[0].encode(
            list(texts),
            batch_size=spec.batch_size,
            normalize_embeddings=True,
            convert_to_numpy=True,
            show_progress_bar=False,
        )
        return np.asarray(vectors, dtype=np.float32)

    return encode
