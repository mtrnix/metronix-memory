"""Tests for the gap-ratio statistic and its p-value (docs/research/PROOFS.md, Sections 0-2)."""

from __future__ import annotations

import numpy as np
import pytest
from scipy import stats as sps

from research.abstention.stats import (
    block_pvalue,
    block_statistic,
    critical_ratio,
    gap_test,
    normalized_spacings,
    top_scores,
)


def test_top_scores_returns_largest_values_in_decreasing_order() -> None:
    scores = np.array([[0.1, 0.9, 0.5, 0.7, 0.3]])

    top = top_scores(scores, 3)

    np.testing.assert_array_equal(top, [[0.9, 0.7, 0.5]])


def test_normalized_spacings_weight_each_gap_by_its_rank() -> None:
    top = np.array([10.0, 7.0, 6.0, 5.5])

    spacings = normalized_spacings(top, 3)

    np.testing.assert_allclose(spacings, [3.0, 2.0, 1.5])


def test_gap_ratio_and_p_value_match_hand_computation() -> None:
    # D = (3, 2, 1.5); R = 3 / mean(2, 1.5) = 12/7; p = (1 + R/2)^-2.
    scores = np.array([5.0, 10.0, 5.5, 7.0, 6.0, 1.0, -3.0])

    stat = block_statistic(scores, k=3)
    p_value = block_pvalue(stat, k=3)

    assert stat == pytest.approx(12.0 / 7.0)
    assert p_value == pytest.approx((1.0 + 6.0 / 7.0) ** -2)


@pytest.mark.parametrize("k", [2, 3, 10, 20, 50])
def test_closed_form_p_value_equals_snedecor_f_survival(k: int) -> None:
    t = np.array([0.0, 0.3, 1.0, 2.5, 7.0, 40.0])

    p_value = block_pvalue(t, k=k, j=1)

    np.testing.assert_allclose(p_value, sps.f.sf(t, 2, 2 * (k - 1)), rtol=1e-12, atol=1e-300)


@pytest.mark.parametrize(("k", "j"), [(5, 2), (20, 2), (20, 3), (50, 10), (3, 2)])
def test_block_p_value_equals_snedecor_f_survival(k: int, j: int) -> None:
    t = np.array([0.0, 0.2, 1.0, 3.0, 9.0])

    p_value = block_pvalue(t, k=k, j=j)

    np.testing.assert_allclose(p_value, sps.f.sf(t, 2 * j, 2 * (k - j)), rtol=1e-10)


def test_p_value_is_one_at_zero_and_zero_at_infinity() -> None:
    p_value = block_pvalue(np.array([0.0, np.inf]), k=20, j=1)

    np.testing.assert_array_equal(p_value, [1.0, 0.0])


def test_statistic_is_invariant_to_positive_affine_maps_and_order() -> None:
    rng = np.random.default_rng(7)
    scores = rng.normal(size=200)
    shuffled = rng.permutation(scores)

    base = block_statistic(scores, k=20, j=2)
    transformed = block_statistic(3.7 * shuffled - 11.0, k=20, j=2)

    assert transformed == pytest.approx(base, rel=1e-10)


def test_statistic_ignores_scores_below_rank_k_plus_one() -> None:
    scores = np.array([9.0, 8.0, 7.5, 7.0, 6.0])
    extended = np.concatenate([scores, [-100.0, -50.0, 5.9]])

    assert block_statistic(extended, k=4) == pytest.approx(block_statistic(scores, k=4))


@pytest.mark.parametrize(("k", "j"), [(2, 1), (10, 1), (20, 1), (20, 3), (50, 5)])
@pytest.mark.parametrize("alpha", [0.001, 0.05, 0.2])
def test_critical_ratio_is_the_upper_alpha_quantile(k: int, j: int, alpha: float) -> None:
    r_alpha = critical_ratio(alpha, k=k, j=j)

    assert block_pvalue(np.array(r_alpha), k=k, j=j) == pytest.approx(alpha, rel=1e-9)


def test_closed_form_critical_ratio_for_single_gap() -> None:
    assert critical_ratio(0.05, k=50) == pytest.approx(49 * (0.05 ** (-1 / 49) - 1))


def test_statistic_is_computed_row_wise_for_a_batch() -> None:
    rng = np.random.default_rng(3)
    batch = rng.exponential(size=(4, 30))

    stats_batch = block_statistic(batch, k=10)
    stats_rows = [block_statistic(row, k=10) for row in batch]

    np.testing.assert_allclose(stats_batch, stats_rows)
    assert stats_batch.shape == (4,)


def test_tied_denominator_is_reported_as_degenerate() -> None:
    scores = np.array([5.0, 4.0, 4.0, 4.0, 4.0])

    stat = block_statistic(scores, k=3)

    assert np.isnan(stat)
    assert np.isnan(block_pvalue(stat, k=3))


@pytest.mark.parametrize(
    ("n_scores", "k", "j"),
    [(5, 5, 1), (10, 1, 1), (10, 5, 5), (10, 5, 0)],
)
def test_invalid_sizes_raise(n_scores: int, k: int, j: int) -> None:
    with pytest.raises(ValueError):
        block_statistic(np.arange(n_scores, dtype=float), k=k, j=j)


def test_non_finite_scores_raise() -> None:
    with pytest.raises(ValueError):
        block_statistic(np.array([1.0, np.nan, 0.5, 0.2]), k=2)


@pytest.mark.parametrize("alpha", [0.0, 1.0, -0.1, 1.5])
def test_invalid_alpha_raises(alpha: float) -> None:
    with pytest.raises(ValueError):
        critical_ratio(alpha, k=20)


def test_gap_test_bundles_statistic_and_p_value() -> None:
    scores = np.array([5.0, 10.0, 5.5, 7.0, 6.0, 1.0, -3.0])

    result = gap_test(scores, k=3)

    assert result.statistic == pytest.approx(12.0 / 7.0)
    assert result.p_value == pytest.approx(block_pvalue(np.array(12.0 / 7.0), k=3))
    assert result.k == 3
    assert result.j == 1


def test_exponential_null_rejects_at_the_nominal_rate() -> None:
    # Proposition 1: exact F(2, 2(k-1)) null for i.i.d. exponential scores.
    rng = np.random.default_rng(20261205)
    scores = rng.exponential(scale=0.04, size=(40_000, 300)) + 0.2

    p_values = block_pvalue(block_statistic(scores, k=20), k=20)

    rate = float(np.mean(p_values <= 0.05))
    standard_error = np.sqrt(0.05 * 0.95 / 40_000)
    assert abs(rate - 0.05) < 4 * standard_error
