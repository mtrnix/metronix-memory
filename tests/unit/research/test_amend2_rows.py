"""Tests for the Amendment 2 row readings (PROPOSAL.md 8.2.8, Ties and Committed results)."""

from __future__ import annotations

import hashlib

import numpy as np
import pytest
from numpy.typing import NDArray

from research.abstention.amendment2.rows import (
    SCORE_COLUMNS,
    TOP,
    nested_readings,
    pair_reading,
    score_columns,
    top_reading,
)
from research.abstention.data.memories import MemorySpec
from research.abstention.experiments import step2_pilot

TEXTS = tuple(f"t{i}" for i in range(40))
READING_COLUMNS = (
    *SCORE_COLUMNS,
    "top_is_evidence",
    "n_top_ties",
    "evidence_best_score",
    "evidence_best_rank",
    "top_item_sha",
)
CUTS = {"N0": 21, "3x": 63, "10x": 210, "30x": 630, "100x": 2100}


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _flags(size: int, *evidence: int) -> NDArray[np.bool_]:
    flags = np.zeros(size, dtype=np.bool_)
    flags[list(evidence)] = True
    return flags


def _descending(size: int = len(TEXTS)) -> NDArray[np.float64]:
    """Distinct scores 1.0, 0.99, ... so that item i has rank i + 1."""
    return 1.0 - 0.01 * np.arange(size, dtype=np.float64)


def _scores(row: dict[str, object]) -> list[object]:
    return [row[column] for column in SCORE_COLUMNS]


def test_columns_are_the_pilot_score_columns_and_the_committed_reading_columns() -> None:
    row = top_reading(_descending(), _flags(40, 0), TEXTS, require_positive_top=False)

    assert TOP == 21
    assert SCORE_COLUMNS == step2_pilot.SCORE_COLUMNS
    assert tuple(row) == READING_COLUMNS


def test_top_reading_keeps_the_top_21_scores_in_decreasing_order() -> None:
    scores = np.random.default_rng(5).normal(size=40)

    row = top_reading(scores, _flags(40), TEXTS, require_positive_top=False)

    assert _scores(row) == sorted(scores.tolist(), reverse=True)[:TOP]
    assert all(type(value) is float for value in _scores(row))


def test_top_reading_matches_the_pilot_score_memory_on_toy_vectors() -> None:
    rng = np.random.default_rng(3)
    vectors = rng.normal(size=(len(TEXTS), 8)).astype(np.float32)
    vectors /= np.linalg.norm(vectors, axis=1, keepdims=True)
    query = vectors[7].copy()
    evidence = frozenset({"t7", "t9"})
    pilot = step2_pilot.score_memory(
        MemorySpec("III", "N0", "q", "q", TEXTS),
        vectors,
        {t: i for i, t in enumerate(TEXTS)},
        query,
        evidence,
    )
    scores = vectors.astype(np.float64) @ query.astype(np.float64)
    flags = np.array([t in evidence for t in TEXTS], dtype=np.bool_)

    row = top_reading(scores, flags, TEXTS, require_positive_top=False)

    assert _scores(row) == [pilot[column] for column in SCORE_COLUMNS]
    assert row["top_is_evidence"] is pilot["top_is_evidence"] is True
    assert row["top_item_sha"] == _sha("t7")


def test_top_is_evidence_when_the_unique_top_item_is_evidence() -> None:
    row = top_reading(_descending(), _flags(40, 0, 5), TEXTS, require_positive_top=False)

    assert row["top_is_evidence"] is True
    assert row["n_top_ties"] == 0
    assert row["top_item_sha"] == _sha("t0")


def test_top_is_not_evidence_when_the_top_item_is_not_evidence() -> None:
    row = top_reading(_descending(), _flags(40, 1), TEXTS, require_positive_top=False)

    assert row["top_is_evidence"] is False


def test_top_is_not_evidence_when_a_non_evidence_item_ties_the_top() -> None:
    scores = _descending()
    scores[6] = scores[0]

    row = top_reading(scores, _flags(40, 0), TEXTS, require_positive_top=False)

    assert row["top_is_evidence"] is False
    assert row["n_top_ties"] == 1


def test_top_is_not_evidence_when_the_evidence_ties_an_earlier_non_evidence_item() -> None:
    scores = _descending()
    scores[6] = scores[0]

    row = top_reading(scores, _flags(40, 6), TEXTS, require_positive_top=False)

    assert row["top_is_evidence"] is False
    assert row["top_item_sha"] == _sha("t0")


def test_top_is_evidence_when_only_evidence_items_tie_the_top() -> None:
    scores = _descending()
    scores[[3, 8]] = 2.0

    row = top_reading(scores, _flags(40, 3, 8), TEXTS, require_positive_top=False)

    assert row["top_is_evidence"] is True
    assert row["n_top_ties"] == 1
    assert row["top_item_sha"] == _sha("t3")


def test_n_top_ties_counts_every_item_equal_to_the_top_score_beyond_the_first() -> None:
    scores = np.zeros(40)
    scores[[2, 11, 30, 39]] = 0.5

    row = top_reading(scores, _flags(40), TEXTS, require_positive_top=False)

    assert row["n_top_ties"] == 3
    assert row["top_item_sha"] == _sha("t2")


@pytest.mark.parametrize(("non_evidence", "expected"), [(30, False), (None, True)])
def test_tie_rule_and_n_top_ties_cover_every_item_at_the_top_past_the_first_21(
    non_evidence: int | None, expected: bool
) -> None:
    scores = np.ones(40)
    flags = np.arange(40) != (-1 if non_evidence is None else non_evidence)

    row = top_reading(scores, flags, TEXTS, require_positive_top=False)

    assert _scores(row) == [1.0] * TOP
    assert row["top_is_evidence"] is expected
    assert row["n_top_ties"] == 39
    assert row["top_item_sha"] == _sha("t0")
    assert row["evidence_best_rank"] == 1


@pytest.mark.parametrize("size", [40, CUTS["100x"]])
def test_a_bm25_memory_without_query_overlap_ties_every_item_at_zero(size: int) -> None:
    scores = np.zeros(size)
    flags = np.ones(size, dtype=np.bool_)
    texts = tuple(f"t{i}" for i in range(size))

    strict = top_reading(scores, flags, texts, require_positive_top=True)
    dense = top_reading(scores, flags, texts, require_positive_top=False)

    assert strict["top_is_evidence"] is False
    assert dense["top_is_evidence"] is True
    assert strict["n_top_ties"] == dense["n_top_ties"] == size - 1
    assert strict["top_item_sha"] == dense["top_item_sha"] == _sha("t0")


@pytest.mark.parametrize("top", [0.0, -0.25])
def test_require_positive_top_rejects_a_top_score_that_is_not_positive(top: float) -> None:
    scores = np.full(40, top - 1.0)
    scores[4] = top
    flags = _flags(40, 4)

    strict = top_reading(scores, flags, TEXTS, require_positive_top=True)
    dense = top_reading(scores, flags, TEXTS, require_positive_top=False)

    assert strict["top_is_evidence"] is False
    assert dense["top_is_evidence"] is True


def test_require_positive_top_keeps_a_positive_evidence_top() -> None:
    scores = np.zeros(40)
    scores[4] = 1e-300

    row = top_reading(scores, _flags(40, 4), TEXTS, require_positive_top=True)

    assert row["top_is_evidence"] is True
    assert row["n_top_ties"] == 0


def test_evidence_best_rank_counts_items_strictly_above_over_the_whole_memory() -> None:
    scores = _descending()
    scores[30] = scores[28]

    row = top_reading(scores, _flags(40, 30, 35), TEXTS, require_positive_top=False)

    assert row["evidence_best_score"] == scores[28]
    assert type(row["evidence_best_score"]) is float
    assert row["evidence_best_rank"] == 29
    assert type(row["evidence_best_rank"]) is int


def test_evidence_fields_are_none_when_the_memory_holds_no_evidence() -> None:
    row = top_reading(_descending(), _flags(40), TEXTS, require_positive_top=False)

    assert row["top_is_evidence"] is False
    assert row["evidence_best_score"] is None
    assert row["evidence_best_rank"] is None


def test_top_reading_accepts_exactly_21_items() -> None:
    row = top_reading(_descending(21), _flags(21, 20), TEXTS[:21], require_positive_top=False)

    assert row["s21"] == pytest.approx(0.8)
    assert row["evidence_best_rank"] == 21


def test_top_reading_rejects_a_memory_smaller_than_21_items() -> None:
    with pytest.raises(ValueError, match="fewer than 21"):
        top_reading(_descending(20), _flags(20), TEXTS[:20], require_positive_top=False)


@pytest.mark.parametrize(
    ("flags", "texts"),
    [(np.zeros(39, dtype=np.bool_), TEXTS), (np.zeros(40, dtype=np.bool_), TEXTS[:39])],
)
def test_top_reading_rejects_inputs_of_different_lengths(
    flags: NDArray[np.bool_], texts: tuple[str, ...]
) -> None:
    with pytest.raises(ValueError, match="length"):
        top_reading(_descending(), flags, texts, require_positive_top=False)


@pytest.mark.parametrize("bad", [np.nan, np.inf])
def test_top_reading_rejects_non_finite_scores(bad: float) -> None:
    scores = _descending()
    scores[12] = bad

    with pytest.raises(ValueError, match="finite"):
        top_reading(scores, _flags(40), TEXTS, require_positive_top=False)


def test_top_reading_rejects_a_two_dimensional_score_array() -> None:
    with pytest.raises(ValueError, match="one-dimensional"):
        top_reading(_descending().reshape(2, 20), _flags(40), TEXTS, require_positive_top=False)


def test_top_reading_leaves_its_inputs_unchanged() -> None:
    scores = np.random.default_rng(9).normal(size=40)
    flags = _flags(40, 3, 17)
    before = (scores.copy(), flags.copy())

    top_reading(scores, flags, TEXTS, require_positive_top=False)

    np.testing.assert_array_equal(scores, before[0])
    np.testing.assert_array_equal(flags, before[1])


def _tied_memory(seed: int) -> tuple[NDArray[np.float64], NDArray[np.bool_], tuple[str, ...]]:
    """BM25-like scores with many exact ties and zeros; evidence sparse and late."""
    rng = np.random.default_rng(seed)
    size = CUTS["100x"]
    scores = rng.integers(0, 8, size=size).astype(np.float64) / 4.0
    flags = rng.random(size) < 0.004
    flags[: CUTS["N0"]] = False
    return scores, flags, tuple(f"item {seed} {i}" for i in range(size))


@pytest.mark.parametrize("seed", range(6))
@pytest.mark.parametrize("require_positive_top", [False, True])
def test_nested_readings_equal_top_reading_of_every_prefix(
    seed: int, require_positive_top: bool
) -> None:
    scores, flags, texts = _tied_memory(seed)

    nested = nested_readings(scores, flags, texts, CUTS, require_positive_top=require_positive_top)

    expected = {
        size: top_reading(
            scores[:cut], flags[:cut], texts[:cut], require_positive_top=require_positive_top
        )
        for size, cut in CUTS.items()
    }
    assert nested == expected
    assert nested["N0"]["evidence_best_rank"] is None


def test_nested_readings_on_continuous_scores_equal_top_reading_of_every_prefix() -> None:
    rng = np.random.default_rng(11)
    scores = rng.normal(size=CUTS["100x"])
    flags = rng.random(CUTS["100x"]) < 0.01
    texts = tuple(f"x{i}" for i in range(CUTS["100x"]))

    nested = nested_readings(scores, flags, texts, CUTS, require_positive_top=False)

    for size, cut in CUTS.items():
        assert nested[size] == top_reading(
            scores[:cut], flags[:cut], texts[:cut], require_positive_top=False
        )


def test_nested_readings_count_the_ties_at_the_top_over_each_whole_prefix() -> None:
    size = CUTS["100x"]
    first_non_evidence = 300
    flags = np.arange(size) != first_non_evidence
    texts = tuple(f"t{i}" for i in range(size))

    nested = nested_readings(np.zeros(size), flags, texts, CUTS, require_positive_top=False)

    observed = {
        name: (row["top_is_evidence"], row["n_top_ties"], row["top_item_sha"])
        for name, row in nested.items()
    }
    assert observed == {
        name: (cut <= first_non_evidence, cut - 1, _sha("t0")) for name, cut in CUTS.items()
    }


def test_nested_readings_keep_the_order_of_the_cuts() -> None:
    cuts = {"10x": 30, "N0": 21, "3x": 25}

    nested = nested_readings(
        _descending(), _flags(40, 22), TEXTS, cuts, require_positive_top=False
    )

    assert list(nested) == ["10x", "N0", "3x"]
    assert nested["N0"]["evidence_best_score"] is None
    assert nested["3x"]["evidence_best_rank"] == 23


@pytest.mark.parametrize("cut", [20, 41])
def test_nested_readings_reject_a_cut_outside_the_memory(cut: int) -> None:
    with pytest.raises(ValueError, match="cut"):
        nested_readings(
            _descending(), _flags(40), TEXTS, {"N0": 21, "x": cut}, require_positive_top=False
        )


def test_pair_reading_reports_top_scores_item_count_and_memory_sha() -> None:
    scores = np.random.default_rng(2).normal(size=40)

    row = pair_reading(scores, TEXTS)

    assert tuple(row) == (*SCORE_COLUMNS, "items", "memory_sha")
    assert _scores(row) == sorted(scores.tolist(), reverse=True)[:TOP]
    assert row["items"] == 40
    assert row["memory_sha"] == hashlib.sha256("\n".join(TEXTS).encode()).hexdigest()


def test_pair_reading_rejects_a_memory_smaller_than_21_items() -> None:
    with pytest.raises(ValueError, match="fewer than 21"):
        pair_reading(_descending(20), TEXTS[:20])


def test_pair_reading_rejects_scores_and_texts_of_different_lengths() -> None:
    with pytest.raises(ValueError, match="length"):
        pair_reading(_descending(), TEXTS[:39])


def test_pair_reading_stores_the_top_k_scores_at_a_greater_depth() -> None:
    scores = np.random.default_rng(11).normal(size=40)

    row = pair_reading(scores, TEXTS, depth=28)

    assert score_columns(28) == tuple(f"s{i:02d}" for i in range(1, 29))
    assert [row[c] for c in score_columns(28)] == sorted(scores.tolist(), reverse=True)[:28]
    assert row["items"] == 40
    assert {k: row[k] for k in (*SCORE_COLUMNS, "items", "memory_sha")} == pair_reading(
        scores, TEXTS
    )


@pytest.mark.parametrize("depth", [20, 41])
def test_pair_reading_rejects_a_depth_below_21_or_above_the_memory(depth: int) -> None:
    with pytest.raises(ValueError, match="depth"):
        pair_reading(_descending(), TEXTS, depth=depth)
