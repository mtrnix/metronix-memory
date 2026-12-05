"""Tests for the embedding cache of the Step 2 pilot (no model is loaded)."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

import numpy as np
import pytest

from research.abstention.embed import BGE_SMALL, EncoderSpec, embed_cached, text_key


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
