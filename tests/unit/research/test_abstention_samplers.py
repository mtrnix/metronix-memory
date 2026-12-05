"""Tests for the top-order-statistic samplers used by the Step 1 experiments."""

from __future__ import annotations

import numpy as np
import pytest
from scipy import stats as sps

from research.abstention.synthetic.families import family
from research.abstention.synthetic.mixtures import GaussianMixture
from research.abstention.synthetic.order_stats import (
    brute_force_top,
    exponential_top_order_statistics,
    exponential_top_order_statistics_varying,
)
from research.abstention.synthetic.samplers import (
    cluster_top,
    family_top,
    gapped_top,
    mixture_top,
)

KS_FLOOR = 1e-3


def _same_law(first: np.ndarray, second: np.ndarray) -> bool:
    return bool(sps.ks_2samp(first, second).pvalue > KS_FLOOR)


# --- varying sample sizes -----------------------------------------------------------


def test_varying_sampler_matches_fixed_sampler_when_counts_are_large() -> None:
    counts = np.full(20_000, 500)

    varying = exponential_top_order_statistics_varying(np.random.default_rng(3), counts, m=5)
    fixed = exponential_top_order_statistics(np.random.default_rng(4), n=500, m=5, size=20_000)

    assert varying.shape == (20_000, 5)
    for column in (0, 4):
        assert _same_law(varying[:, column], fixed[:, column])


def test_varying_sampler_pads_small_counts_with_minus_infinity() -> None:
    counts = np.array([0, 1, 3, 7])

    top = exponential_top_order_statistics_varying(np.random.default_rng(5), counts, m=5)

    assert np.array_equal(np.isfinite(top).sum(axis=1), [0, 1, 3, 5])
    finite_rows = top[2, :3]
    assert np.all(np.diff(finite_rows) < 0)


def test_varying_sampler_small_counts_follow_the_order_statistics_of_all_draws() -> None:
    counts = np.full(20_000, 3)

    top = exponential_top_order_statistics_varying(np.random.default_rng(6), counts, m=6)
    reference = brute_force_top(
        np.random.default_rng(7), lambda r, s: r.standard_exponential(s), 3, 3, 20_000
    )

    for column in range(3):
        assert _same_law(top[:, column], reference[:, column])


def test_varying_sampler_rejects_negative_counts() -> None:
    with pytest.raises(ValueError):
        exponential_top_order_statistics_varying(np.random.default_rng(0), np.array([2, -1]), 3)


# --- families -----------------------------------------------------------------------


def test_family_top_returns_scores_and_their_hazards() -> None:
    gaussian = family("gaussian")

    sample = family_top(np.random.default_rng(8), gaussian, n=1_000, m=6, size=50)

    assert sample.scores.shape == sample.hazards.shape == (50, 6)
    assert np.all(np.diff(sample.hazards, axis=1) < 0)
    np.testing.assert_allclose(sample.scores, gaussian.phi(sample.hazards))


# --- mixtures -----------------------------------------------------------------------


def _direct_mixture_draws(mixture: GaussianMixture):  # type: ignore[no-untyped-def]
    def draw(rng: np.random.Generator, shape: tuple[int, int]) -> np.ndarray:
        high = rng.random(shape) < mixture.eps
        bulk = rng.standard_normal(shape)
        cluster = mixture.mean + mixture.sd * rng.standard_normal(shape)
        return np.where(high, cluster, bulk)

    return draw


def test_mixture_top_matches_brute_force_sampling() -> None:
    mixture = GaussianMixture(eps=0.05, mean=3.0)

    fast = mixture_top(np.random.default_rng(9), mixture, n=300, m=6, size=20_000)
    slow = brute_force_top(
        np.random.default_rng(10), _direct_mixture_draws(mixture), 300, 6, 20_000
    )

    for column in (0, 5):
        assert _same_law(fast[:, column], slow[:, column])
    assert _same_law(fast[:, 0] - fast[:, 1], slow[:, 0] - slow[:, 1])


def test_mixture_top_matches_the_hazard_transform_of_the_mixture() -> None:
    mixture = GaussianMixture(eps=0.01, mean=3.0, sd=1.5)
    hazards = exponential_top_order_statistics(np.random.default_rng(11), 2_000, 4, 5_000)

    fast = mixture_top(np.random.default_rng(12), mixture, n=2_000, m=4, size=5_000)
    via_phi = mixture.phi(hazards)

    for column in (0, 3):
        assert _same_law(fast[:, column], via_phi[:, column])


# --- fixed clusters -----------------------------------------------------------------


def test_cluster_of_size_zero_is_the_plain_gaussian() -> None:
    clustered = cluster_top(
        np.random.default_rng(13), n=1_000, cluster_size=0, mean=3.0, m=4, size=20_000
    )
    plain = family_top(np.random.default_rng(14), family("gaussian"), n=1_000, m=4, size=20_000)

    assert _same_law(clustered[:, 0], plain.scores[:, 0])


def test_far_cluster_occupies_exactly_its_size_at_the_top() -> None:
    top = cluster_top(np.random.default_rng(15), n=1_000, cluster_size=3, mean=50.0, m=5, size=100)

    assert np.all(top[:, :3] > 40.0)
    assert np.all(top[:, 3:] < 10.0)


def test_cluster_larger_than_memory_is_rejected() -> None:
    with pytest.raises(ValueError):
        cluster_top(np.random.default_rng(0), n=10, cluster_size=11, mean=1.0, m=3, size=2)


# --- gapped distribution ------------------------------------------------------------


@pytest.mark.parametrize("tail", ["exponential", "halfnormal"])
def test_gapped_top_separates_tail_from_body(tail: str) -> None:
    scores, tail_counts = gapped_top(np.random.default_rng(16), tail, n=30, m=8, size=5_000)

    assert scores.shape == (5_000, 8)
    assert sps.binomtest(int(tail_counts.sum()), 30 * 5_000, 0.5).pvalue > KS_FLOOR
    in_tail = np.arange(8)[None, :] < np.minimum(tail_counts, 8)[:, None]
    assert np.all(scores[in_tail] >= 0.0)
    assert np.all((scores[~in_tail] > -101.0) & (scores[~in_tail] < -100.0))


def test_gapped_exponential_tail_has_exponential_top_scores() -> None:
    scores, tail_counts = gapped_top(
        np.random.default_rng(17), "exponential", n=400, m=3, size=20_000
    )
    reference = exponential_top_order_statistics(np.random.default_rng(18), 200, 3, 20_000)

    assert np.all(tail_counts >= 3)
    assert _same_law(scores[:, 0] - scores[:, 1], reference[:, 0] - reference[:, 1])


def test_gapped_top_rejects_unknown_tail() -> None:
    with pytest.raises(ValueError):
        gapped_top(np.random.default_rng(0), "pareto", n=10, m=3, size=2)  # type: ignore[arg-type]
