"""Tests for the pre-registered Step 2 readings (PROPOSAL.md, Section 8.1)."""

from __future__ import annotations

import numpy as np
import pytest

from research.abstention.experiments.step2_analysis import (
    PilotTable,
    analyse,
    bootstrap_draws,
    compare_matched,
    f1_holds,
    f2_holds,
    f3_holds,
    matched_threshold,
    percentile_interval,
    ratio,
    rows_of,
)
from research.abstention.synthetic.order_stats import exponential_top_order_statistics


def test_matched_threshold_is_the_smallest_null_value_allowing_that_many_above() -> None:
    null = np.array([0.4, 0.1, 0.3, 0.2])

    assert matched_threshold(null, allowed=1) == 0.3
    assert matched_threshold(null, allowed=2) == 0.2
    assert matched_threshold(null, allowed=0) == 0.4


def test_matched_threshold_counts_ties_strictly_above() -> None:
    null = np.array([0.1, 0.2, 0.2, 0.2])

    assert matched_threshold(null, allowed=2) == 0.2
    assert matched_threshold(null, allowed=3) == 0.1


def test_matched_threshold_rejects_a_negative_allowance() -> None:
    with pytest.raises(ValueError):
        matched_threshold(np.array([0.1]), allowed=-1)


def test_ratio_is_undefined_when_the_baseline_never_answers() -> None:
    assert ratio(0.5, 0.0) is None
    assert ratio(0.4, 0.5) == pytest.approx(0.8)


def test_compare_matched_holds_the_baseline_to_the_gap_tests_false_retrievals() -> None:
    null_fired = np.array([True, False, False, False, False])
    null_stat = np.array([0.9, 0.5, 0.4, 0.3, 0.2])
    answer_fired = np.array([True, False, True, False])
    answer_stat = np.array([0.95, 0.6, 0.45, 0.1])
    evidence = np.array([True, True, False, False])

    result = compare_matched(null_fired, null_stat, answer_fired, answer_stat, evidence)

    assert result["gap_frr"] == pytest.approx(0.2)
    assert result["tau"] == 0.5
    assert result["baseline_frr"] == pytest.approx(0.2)
    assert result["ar_gap"] == pytest.approx(0.5)
    assert result["ar_baseline"] == pytest.approx(0.5)
    assert result["rho"] == pytest.approx(1.0)
    assert result["strict_gap"] == pytest.approx(0.25)
    assert result["strict_baseline"] == pytest.approx(0.5)


def test_compare_matched_accepts_an_explicit_allowance() -> None:
    null_stat = np.arange(10, dtype=float)

    result = compare_matched(
        np.zeros(10, bool),
        null_stat,
        np.ones(2, bool),
        np.array([8.5, 1.0]),
        np.ones(2, bool),
        allowed=1,
    )

    assert result["tau"] == 8.0
    assert result["ar_baseline"] == pytest.approx(0.5)


def _frr(
    n0_05: float, n0_10: float, x10_05: float, x10_10: float
) -> dict[tuple[str, float], float]:
    return {("N0", 0.05): n0_05, ("N0", 0.10): n0_10, ("10x", 0.05): x10_05, ("10x", 0.10): x10_10}


def test_f1_holds_when_any_pinned_rate_exceeds_one_and_a_half_alpha() -> None:
    assert not f1_holds(_frr(0.05, 0.10, 0.075, 0.15))
    assert f1_holds(_frr(0.05, 0.10, 0.0751, 0.10))
    assert f1_holds(_frr(0.05, 0.151, 0.05, 0.10))


def test_f2_needs_both_levels_below_point_six_alpha_at_n0() -> None:
    assert f2_holds(_frr(0.029, 0.059, 0.05, 0.10))
    assert not f2_holds(_frr(0.029, 0.06, 0.0, 0.0))


def _counts(gap: int, baseline: int) -> dict[str, int]:
    return {"answer_fires_gap": gap, "answer_fires_baseline": baseline}


def test_f3_holds_below_point_eight_and_not_when_undefined() -> None:
    assert f3_holds(_counts(79, 100))
    assert not f3_holds(_counts(80, 100))
    assert not f3_holds(_counts(5, 0))


def test_f3_is_decided_from_counts_so_an_exact_tie_does_not_hold() -> None:
    n = 188
    answer_fired = np.arange(n) < 96
    answer_stat = np.where(np.arange(n) < 120, 1.0, 0.0)

    result = compare_matched(
        np.zeros(10, bool), np.zeros(10), answer_fired, answer_stat, np.zeros(n, bool)
    )

    assert result["rho"] == 0.8
    assert not f3_holds(result)


def test_analyse_counts_undefined_p_values() -> None:
    table = _synthetic_table()
    table.top[0, 1:] = table.top[0, 1]

    readings = analyse(table, resamples=50)

    assert readings["undefined_p_values"] == 1


def test_bootstrap_draws_are_reproducible_cluster_indices() -> None:
    first = bootstrap_draws(5, 100, np.random.default_rng(1))
    second = bootstrap_draws(5, 100, np.random.default_rng(1))

    np.testing.assert_array_equal(first, second)
    assert first.shape == (100, 5)
    assert first.min() >= 0 and first.max() <= 4


def test_rows_of_concatenates_whole_clusters_with_repetition() -> None:
    groups = [np.array([0, 1]), np.array([2]), np.array([], dtype=np.intp)]

    rows = rows_of(np.array([1, 0, 1, 2]), groups)

    np.testing.assert_array_equal(rows, [2, 0, 1, 2])


def test_percentile_interval_ignores_undefined_resamples() -> None:
    values = np.array([np.nan, *np.linspace(0, 1, 1001)])

    low, high = percentile_interval(values)

    assert low == pytest.approx(0.025)
    assert high == pytest.approx(0.975)


def _synthetic_table(queries: int = 40) -> PilotTable:
    """Exact exponential nulls for I-a and I-b; one dominant evidence item for III."""
    rng = np.random.default_rng(7)
    cells = [
        ("I-a", "N0", 5),
        ("I-a", "10x", 5),
        ("I-b", "N0", 1),
        ("III", "N0", 1),
        ("III", "10x", 1),
    ]
    labels, tops = [], []
    for q in range(queries):
        for category, size, repeats in cells:
            top = exponential_top_order_statistics(rng, 500, 21, repeats)
            if category == "III":
                top = np.concatenate([top[:, :1] + 10.0, top[:, :-1]], axis=1)
            labels += [(category, size, f"q{q:02d}")] * repeats
            tops.append(top)
    category, size, query = (np.array(column) for column in zip(*labels, strict=True))
    return PilotTable(category, size, query, np.vstack(tops), category == "III")


def test_analyse_reads_every_preregistered_quantity() -> None:
    readings = analyse(_synthetic_table(), resamples=200)

    rates = {(r["category"], r["size"], r["alpha"]): r for r in readings["rates"]}
    assert len(rates) == 5 * 4
    assert rates[("I-a", "N0", 0.05)]["trials"] == 200
    assert rates[("III", "N0", 0.05)]["rate"] == 1.0
    low, high = rates[("I-a", "N0", 0.20)]["ci_low"], rates[("I-a", "N0", 0.20)]["ci_high"]
    assert low < rates[("I-a", "N0", 0.20)]["rate"] < high
    margin = readings["comparisons"]["margin"]
    assert margin["rho"] == 1.0
    assert margin["baseline_frr"] <= margin["gap_frr"]
    assert readings["decisions"]["F3"] is False
    assert readings["clusters"] == 40
    assert set(readings["uniformity"]) == {"N0", "10x"}
