"""Tests for the held-out pair readings (``docs/research/PROPOSAL.md`` 8.2.8, 8.2.10).

Toy scores only; nothing is loaded or embedded.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pytest

from research.abstention.amendment2.estimator import Calibration, frr_hat
from research.abstention.amendment2.heldout_pairs import (
    COUNT_FACTORS,
    HeldoutPairs,
    count_column,
    draws_guard,
    frr_hat_from_counts,
    growth_law_on_pairs,
    heldout_pair_reading,
    n0_rates,
    pair_thresholds,
)
from research.abstention.amendment2.memories import memory_sha
from research.abstention.experiments.common import read_csv_gz, write_csv_gz

DEPTH = 25
LOW = -5.0  # every score below the stored depth sits here, below every threshold


def _texts(count: int, tag: str = "t") -> tuple[str, ...]:
    return tuple(f"User: {tag} item {i}" for i in range(count))


def _frozen() -> dict[str, Any]:
    c = {
        "0.05": {"1": 0.5, "3": 0.6, "10": 0.7, "30": 0.8, "100": 0.9},
        "0.1": {"1": 0.45, "3": 0.55, "10": 0.65, "30": 0.75, "100": 0.85},
    }
    sizes = ("N0", "3x", "10x", "30x", "100x")
    return {
        "c": c,
        "margin_deployed": {"0.05": 0.1, "0.1": 0.04},
        "o_dev": {a: {s: 0.5 + 0.01 * i for i, s in enumerate(sizes)} for a in c},
        "bound_inversion": {"not_computed": "no fit"},
        "p3_shift": {a: {m: 0.6 for m in ("3", "10", "30", "100")} for a in c},
        "own_haystack": {a: {m: 0.96 for m in ("3", "10", "30", "100")} for a in c},
    }


def _pairs(rows: list[tuple[str, int, float, float]]) -> HeldoutPairs:
    """Pairs ``(query, items, s1, s2)`` with no count column."""
    return HeldoutPairs(
        query_id=np.array([r[0] for r in rows]),
        n0=np.array([r[1] for r in rows], dtype=np.int64),
        s1=np.array([r[2] for r in rows]),
        s2=np.array([r[3] for r in rows]),
        above={},
        thresholds={},
    )


def test_column_names_and_thresholds_cover_both_alphas_and_every_m_including_u() -> None:
    frozen = _frozen()

    thresholds = pair_thresholds(frozen)

    assert list(thresholds) == [
        f"above_{a}_m{m}" for a in ("0.05", "0.1") for m in (1, 3, 10, 30, 100)
    ]
    assert thresholds["above_0.05_m1"] == 0.5 and thresholds["above_0.1_m100"] == 0.85
    assert count_column("0.1", 30) == "above_0.1_m30"
    with pytest.raises(ValueError, match="m"):
        count_column("0.05", 2)


def test_pair_reading_counts_every_item_above_each_threshold() -> None:
    rng = np.random.default_rng(3)
    scores = rng.uniform(0.0, 1.0, 60)
    thresholds = {count_column(a, m): float(rng.uniform()) for a in ("0.05", "0.1") for m in
                  COUNT_FACTORS}  # fmt: skip

    reading = heldout_pair_reading(scores, _texts(60), thresholds)

    for column, tau in thresholds.items():
        assert reading[column] == sum(1 for s in scores.tolist() if s > tau)


def test_pair_reading_stores_s1_s2_with_ties_items_and_memory_sha() -> None:
    scores = np.full(23, 0.1)
    scores[[4, 17]] = 0.9
    texts = _texts(23)

    reading = heldout_pair_reading(scores, texts, {"above_0.05_m1": 0.5})

    assert list(reading) == ["s01", "s02", "items", "memory_sha", "above_0.05_m1"]
    assert reading["s01"] == 0.9 and reading["s02"] == 0.9
    assert reading["items"] == 23 and reading["memory_sha"] == memory_sha(texts)
    assert reading["above_0.05_m1"] == 2


def test_pair_reading_holds_no_text() -> None:
    texts = _texts(30, tag="secret")
    scores = np.linspace(1.0, 0.0, 30)

    reading = heldout_pair_reading(scores, texts, pair_thresholds(_frozen()))

    for value in reading.values():
        assert "secret" not in str(value)


def test_pair_reading_refuses_scores_it_cannot_read() -> None:
    texts = _texts(25)

    with pytest.raises(ValueError, match="finite"):
        heldout_pair_reading(np.full(25, np.nan), texts, {"above_0.05_m1": 0.5})
    with pytest.raises(ValueError, match="length"):
        heldout_pair_reading(np.zeros(24), texts, {"above_0.05_m1": 0.5})
    with pytest.raises(ValueError, match="threshold"):
        heldout_pair_reading(np.zeros(25), texts, {"above_0.05_m1": float("nan")})


def _toy_pairs(rng: np.random.Generator) -> tuple[list[tuple[str, np.ndarray]], Calibration]:
    """Rows of four questions with every score above ``LOW`` stored in the calibration."""
    rows, top = [], []
    for q, count in enumerate((4, 8, 12, 15)):
        for _ in range(count):
            n0 = int(rng.choice([25, 30, 40]))
            head = np.sort(rng.uniform(0.0, rng.uniform(0.6, 1.0), DEPTH))[::-1]
            rows.append((f"q{q}", np.concatenate([head, np.full(n0 - DEPTH, LOW)])))
            top.append(head)
    cal = Calibration(
        query_id=np.array([r[0] for r in rows]),
        n0=np.array([r[1].size for r in rows], dtype=np.int64),
        top=np.array(top),
    )
    return rows, cal


def test_frr_hat_from_counts_equals_estimator_frr_hat_with_every_score_stored(
    tmp_path: Path,
) -> None:
    rows, cal = _toy_pairs(np.random.default_rng(7))
    thresholds = {"above_0.05_m1": 0.6, "above_0.05_m3": 0.8, "above_0.1_m1": 0.93}
    written = [
        {"query_id": q, "haystack_id": f"h{i}",
         **heldout_pair_reading(scores, _texts(scores.size), thresholds)}
        for i, (q, scores) in enumerate(rows)
    ]  # fmt: skip
    write_csv_gz(tmp_path / "pairs.csv.gz", written)

    pairs = HeldoutPairs.from_rows(read_csv_gz(tmp_path / "pairs.csv.gz"), thresholds)

    for column, tau in thresholds.items():
        for m in (1, 3, 10):
            assert frr_hat_from_counts(pairs, column, m) == pytest.approx(
                frr_hat(cal, tau, m), rel=0, abs=1e-15
            )


def test_frr_hat_from_counts_at_m1_is_one_minus_the_question_mean_share_below() -> None:
    rows = [("a", 30, 0.5, 0.4), ("a", 30, 0.9, 0.8), ("b", 30, 0.1, 0.0), ("b", 30, 0.2, 0.1),
            ("b", 30, 0.95, 0.7)]  # fmt: skip
    above = np.array([0, 3, 0, 0, 2])
    pairs = HeldoutPairs(
        query_id=np.array([r[0] for r in rows]),
        n0=np.array([r[1] for r in rows]),
        s1=np.array([r[2] for r in rows]),
        s2=np.array([r[3] for r in rows]),
        above={"above_0.05_m1": above},
        thresholds={"above_0.05_m1": 0.6},
    )

    rate = frr_hat_from_counts(pairs, "above_0.05_m1", 1)

    assert rate == pytest.approx(1 - (1 / 2 + 2 / 3) / 2, rel=0, abs=1e-15)  # 5/12


def test_n0_rates_pooled_and_question_weighted_by_hand() -> None:
    pairs = _pairs([("a", 30, 0.95, 0.5), ("b", 30, 0.95, 0.94), ("b", 30, 0.4, 0.35),
                    ("b", 30, 0.3, 0.25)])  # fmt: skip

    rates = n0_rates(pairs, _frozen(), 0.05)["rates"]

    assert rates["c/m1"] == {"threshold": 0.5, "pooled": 0.5, "question_weighted": 2 / 3}
    assert rates["c/m100"]["pooled"] == 0.5
    assert rates["o_dev/N0"]["threshold"] == 0.5
    assert rates["own_haystack/m3"] == {"threshold": 0.96, "pooled": 0.0, "question_weighted": 0.0}
    assert rates["bound_inversion"] == {"not_computed": "no fit"}


def test_side_rule_n0_rates_use_each_m_s_own_threshold() -> None:
    pairs = _pairs([("a", 30, 0.95, 0.5), ("b", 30, 0.95, 0.94), ("b", 30, 0.4, 0.35),
                    ("b", 30, 0.3, 0.25)])  # fmt: skip
    by_m = {"3": 0.35, "10": 0.45, "30": 0.96, "100": 0.25}
    frozen = {**_frozen(), "p3_shift": {a: dict(by_m) for a in ("0.05", "0.1")}}

    rates = n0_rates(pairs, frozen, 0.05)["rates"]

    pooled = {"3": 3 / 4, "10": 2 / 4, "30": 0.0, "100": 4 / 4}
    for m, tau in by_m.items():
        assert rates[f"p3_shift/m{m}"]["threshold"] == tau
        assert rates[f"p3_shift/m{m}"]["pooled"] == pooled[m]


def test_margin_n0_rate_uses_s1_minus_s2() -> None:
    pairs = _pairs([("a", 30, 0.95, 0.5), ("b", 30, 0.95, 0.94), ("b", 30, 0.4, 0.35),
                    ("b", 30, 0.3, 0.25)])  # fmt: skip

    rates = n0_rates(pairs, _frozen(), 0.05)["rates"]

    assert rates["margin_deployed"] == {"threshold": 0.1, "pooled": 0.25, "question_weighted": 0.5}


def test_draws_guard_counts_rows_whose_draw_reaches_the_other_items() -> None:
    pairs = _pairs([("a", 10, 0.5, 0.4), ("a", 10, 0.5, 0.4), ("b", 5, 0.5, 0.4),
                    ("b", 30, 0.5, 0.4), ("b", 30, 0.5, 0.4)])  # fmt: skip

    counts = {m: draws_guard(pairs, m) for m in (1, 2, 3)}

    # a: n_q - N0 = 10 for both rows; b: 60, 35, 35. d = (m - 1) N0.
    assert counts == {1: 0, 2: 2, 3: 4}


def test_growth_law_reads_u_at_the_tau1_counts_and_c_at_its_own_tau_m() -> None:
    rows, _ = _toy_pairs(np.random.default_rng(11))
    thresholds = pair_thresholds(_frozen())
    written = [
        {k: str(v) for k, v in {"query_id": q, **heldout_pair_reading(
            scores, _texts(scores.size), thresholds)}.items()}
        for q, scores in rows
    ]  # fmt: skip
    pairs = HeldoutPairs.from_rows(written, thresholds)

    law = growth_law_on_pairs(pairs)

    assert set(law) == {"0.05", "0.1"}
    for alpha in ("0.05", "0.1"):
        for m in (3, 10, 30, 100):
            u = frr_hat_from_counts(pairs, f"above_{alpha}_m1", m)
            c = frr_hat_from_counts(pairs, f"above_{alpha}_m{m}", m)
            assert law[alpha]["u"][str(m)] == u and law[alpha]["c"][str(m)] == c
            assert law[alpha]["draws_guard"][str(m)] == draws_guard(pairs, m)


def test_from_rows_refuses_counts_that_are_not_whole_or_disagree_with_s1() -> None:
    thresholds = {"above_0.05_m1": 0.5}
    good = {"query_id": "a", "items": "30", "s01": "0.9", "s02": "0.2", "above_0.05_m1": "1"}

    HeldoutPairs.from_rows([good], thresholds)

    for bad in ({"above_0.05_m1": "1.0"}, {"above_0.05_m1": "0"}, {"above_0.05_m1": "31"},
                {"above_0.05_m1": "2"}, {"items": "-3"}, {"s01": "nan"}):  # fmt: skip
        with pytest.raises(ValueError):
            HeldoutPairs.from_rows([{**good, **bad}], thresholds)
    with pytest.raises(ValueError, match="column"):
        HeldoutPairs.from_rows([good], {"above_0.1_m1": 0.5})
