"""Tests for the embedding cache of the Step 2 pilot (no model is loaded)."""

from __future__ import annotations

import hashlib
import sys
import types
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from research.abstention.embed import (
    BGE_SMALL,
    E5_BASE,
    MINILM,
    EncoderSpec,
    embed_cached,
    sentence_transformer_encoder,
    text_key,
)


class CountingEncoder:
    """Deterministic fake encoder that records what it was asked to encode."""

    def __init__(self) -> None:
        self.calls: list[list[str]] = []

    def __call__(self, texts: Sequence[str]) -> np.ndarray:
        self.calls.append(list(texts))
        return np.array([[len(t), t.count("a"), 1.0] for t in texts], dtype=np.float32)


def test_text_key_depends_on_model_revision_and_text() -> None:
    other = EncoderSpec(revision="0" * 40)

    assert text_key(BGE_SMALL, "a") != text_key(BGE_SMALL, "b")
    assert text_key(BGE_SMALL, "a") != text_key(other, "a")
    assert len(text_key(BGE_SMALL, "a")) == 64


def test_embed_cached_encodes_only_missing_texts(tmp_path: Path) -> None:
    encoder = CountingEncoder()

    first = embed_cached(["a", "bb"], BGE_SMALL, encoder, tmp_path)
    second = embed_cached(["bb", "aaa", "a"], BGE_SMALL, encoder, tmp_path)

    assert encoder.calls == [["a", "bb"], ["aaa"]]
    np.testing.assert_array_equal(second[0], first[1])
    np.testing.assert_array_equal(second[2], first[0])
    assert second.dtype == np.float32


def test_embed_cached_reloads_from_disk(tmp_path: Path) -> None:
    embed_cached(["a"], BGE_SMALL, CountingEncoder(), tmp_path)
    encoder = CountingEncoder()

    vectors = embed_cached(["a"], BGE_SMALL, encoder, tmp_path)

    assert encoder.calls == []
    assert vectors.shape == (1, 3)


def test_embed_cached_rejects_duplicate_texts(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="duplicate"):
        embed_cached(["a", "a"], BGE_SMALL, CountingEncoder(), tmp_path)


def test_bge_small_cache_name_is_unchanged_by_the_amendment() -> None:
    assert BGE_SMALL.item_prefix == ""
    assert BGE_SMALL.cache_name == "BAAI--bge-small-en-v1.5@5c38ec7c405e"


def test_minilm_spec_matches_section_8_2_8() -> None:
    assert MINILM.model == "sentence-transformers/all-MiniLM-L6-v2"
    assert MINILM.revision == "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"
    assert (MINILM.query_prefix, MINILM.item_prefix) == ("", "")
    assert (MINILM.max_seq_length, MINILM.batch_size) == (256, 64)
    assert MINILM.cache_name == "sentence-transformers--all-MiniLM-L6-v2@1110a243fdf4-L256"


def test_e5_base_spec_matches_section_8_2_8() -> None:
    assert E5_BASE.model == "intfloat/e5-base-v2"
    assert E5_BASE.revision == "f52bf8ec8c7124536f0efb74aca902b2995e5bcd"
    assert (E5_BASE.query_prefix, E5_BASE.item_prefix) == ("query: ", "passage: ")
    assert (E5_BASE.max_seq_length, E5_BASE.batch_size) == (512, 32)
    assert E5_BASE.cache_name == "intfloat--e5-base-v2@f52bf8ec8c71"


def test_text_key_hashes_model_revision_and_the_prefixed_text_as_passed() -> None:
    text = E5_BASE.item_prefix + "a memory"
    expected = hashlib.sha256(f"{E5_BASE.model}@{E5_BASE.revision}\n{text}".encode()).hexdigest()

    assert text_key(E5_BASE, text) == expected
    assert text_key(E5_BASE, text) != text_key(E5_BASE, "a memory")


def _fake_sentence_transformers(monkeypatch: pytest.MonkeyPatch, pinned_length: int) -> None:
    """A stand-in ``sentence_transformers`` whose model reports ``pinned_length``."""

    class FakeModel:
        max_seq_length = pinned_length

        def __init__(self, *args: Any, **kwargs: Any) -> None:
            pass

        def encode(self, texts: Sequence[str], **kwargs: Any) -> np.ndarray:
            return np.ones((len(texts), 3), dtype=np.float32)

    module = types.SimpleNamespace(SentenceTransformer=FakeModel)
    monkeypatch.setitem(sys.modules, "sentence_transformers", module)


def test_encoder_refuses_a_pinned_length_that_differs_from_the_spec(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _fake_sentence_transformers(monkeypatch, pinned_length=512)
    encode = sentence_transformer_encoder(MINILM, "cpu")

    with pytest.raises(ValueError, match="max_seq_length 512"):
        encode(["a"])


def test_encoder_accepts_the_pinned_length_of_the_spec(monkeypatch: pytest.MonkeyPatch) -> None:
    _fake_sentence_transformers(monkeypatch, pinned_length=256)
    encode = sentence_transformer_encoder(MINILM, "cpu")

    assert encode(["a", "b"]).shape == (2, 3)
