"""Tests for the synthetic-study helpers (null families, samplers, mixtures, capacity)."""

from __future__ import annotations

import numpy as np
import pytest
from scipy import stats as sps

from research.abstention.synthetic.capacity import (
    capacity_limit,
    capacity_pi,
    capacity_pi_with_error,
    simulate_capacity,
    simulate_capacity_sampled,
)
from research.abstention.synthetic.families import FAMILIES, family
from research.abstention.synthetic.mixtures import GaussianMixture
from research.abstention.synthetic.order_stats import (
    brute_force_top,
    exponential_top_order_statistics,
)

# --- order statistics ---------------------------------------------------------------


def test_exact_sampler_matches_brute_force_exponential_order_statistics() -> None:
    rng_fast = np.random.default_rng(1)
    rng_slow = np.random.default_rng(2)

    fast = exponential_top_order_statistics(rng_fast, n=2_000, m=6, size=20_000)
    slow = brute_force_top(rng_slow, lambda r, s: r.standard_exponential(s), 2_000, 6, 20_000)

    assert fast.shape == slow.shape == (20_000, 6)
    assert np.all(np.diff(fast, axis=1) < 0)
    for column in (0, 2, 5):
        assert sps.ks_2samp(fast[:, column], slow[:, column]).pvalue > 1e-3
    gap_fast = fast[:, 3] - fast[:, 4]
    gap_slow = slow[:, 3] - slow[:, 4]
    assert sps.ks_2samp(gap_fast, gap_slow).pvalue > 1e-3


def test_exact_sampler_rejects_impossible_sizes() -> None:
    with pytest.raises(ValueError):
        exponential_top_order_statistics(np.random.default_rng(0), n=5, m=6, size=3)


# --- null families ------------------------------------------------------------------


@pytest.mark.parametrize("name", sorted(FAMILIES))
def test_family_transform_is_increasing(name: str) -> None:
    hazard = np.linspace(0.05, 20.0, 400)

    scores = family(name).phi(hazard)

    assert np.all(np.isfinite(scores))
    assert np.all(np.diff(scores) > 0)


@pytest.mark.parametrize("name", sorted(FAMILIES))
def test_family_transform_has_the_declared_curvature(name: str) -> None:
    # Proposition 2 needs phi = H^{-1} concave (IFR); DFR tails give a convex phi.
    null_family = family(name)
    hazard = np.linspace(0.5, 18.0, 300)
    scores = null_family.phi(hazard)
    second_difference = scores[2:] - 2 * scores[1:-1] + scores[:-2]
    scale = np.max(np.abs(np.diff(scores)))

    if null_family.tail == "ifr":
        assert np.all(second_difference <= 1e-9 * scale)
    elif null_family.tail == "dfr":
        assert np.all(second_difference[-100:] >= -1e-9 * scale)
    else:
        np.testing.assert_allclose(second_difference, 0.0, atol=1e-9 * scale)


@pytest.mark.parametrize(
    "name", ["gaussian", "logistic", "gumbel_max", "uniform", "weibull_1.5", "cosine_d64"]
)
def test_family_transform_reproduces_the_named_distribution(name: str) -> None:
    null_family = family(name)
    rng = np.random.default_rng(11)

    samples = null_family.phi(rng.standard_exponential(20_000))

    assert sps.kstest(samples, null_family.cdf).pvalue > 1e-3


def test_unknown_family_raises() -> None:
    with pytest.raises(KeyError):
        family("no-such-family")


# --- mixtures ------------------------------------------------------------------------


def test_mixture_hazard_derivative_identity_matches_finite_differences() -> None:
    mixture = GaussianMixture(eps=0.01, mean=3.0, sd=1.0)
    x = np.linspace(-2.0, 7.0, 301)
    step = 1e-5

    numeric = (mixture.hazard(x + step) - mixture.hazard(x - step)) / (2 * step)

    np.testing.assert_allclose(mixture.hazard_derivative(x), numeric, rtol=1e-5, atol=1e-6)


def test_mixture_transform_inverts_the_cumulative_hazard() -> None:
    mixture = GaussianMixture(eps=0.05, mean=2.5, sd=1.5)
    hazard = np.linspace(0.01, 25.0, 200)

    roundtrip = mixture.cumulative_hazard(mixture.phi(hazard))

    np.testing.assert_allclose(roundtrip, hazard, rtol=1e-9, atol=1e-10)


def test_unit_variance_mixture_with_small_separation_is_ifr_everywhere() -> None:
    assert GaussianMixture(eps=0.05, mean=1.0, sd=1.0).last_decreasing_hazard() == -np.inf


def test_separated_mixture_has_a_decreasing_hazard_band() -> None:
    mixture = GaussianMixture(eps=0.002, mean=4.0, sd=1.0)

    u_star = mixture.last_decreasing_hazard()

    assert np.isfinite(u_star)
    assert mixture.hazard_derivative(np.array([u_star - 1e-3]))[0] < 0.0
    grid = np.linspace(u_star + 1e-3, u_star + 15.0, 2_000)
    assert np.all(mixture.hazard_derivative(grid) >= 0.0)


def test_validity_bound_is_alpha_for_a_globally_ifr_mixture() -> None:
    mixture = GaussianMixture(eps=0.05, mean=1.0, sd=1.0)

    assert mixture.validity_bound(alpha=0.05, n_items=1_000, k=20) == pytest.approx(0.05)


# --- capacity (Proposition 4) ----------------------------------------------------------


def test_capacity_is_decreasing_in_lambda_and_below_top_one_success() -> None:
    rng = np.random.default_rng(5)
    lambdas = np.array([0.01, 0.05, 0.2, 1.0])

    pi = capacity_pi(lambdas, k=20, alpha=0.05, rng=rng, n_mc=50_000)

    assert np.all(np.diff(pi) < 0)
    assert np.all(pi <= np.exp(-lambdas))


def test_capacity_approaches_the_large_k_limit() -> None:
    rng = np.random.default_rng(6)
    lam = np.array([0.02])

    gap_small_k = abs(
        capacity_pi(lam, k=10, alpha=0.1, rng=rng, n_mc=50_000)[0]
        - capacity_limit(lam, alpha=0.1)[0]
    )
    gap_large_k = abs(
        capacity_pi(lam, k=2_000, alpha=0.1, rng=rng, n_mc=20_000)[0]
        - capacity_limit(lam, alpha=0.1)[0]
    )

    assert gap_large_k < gap_small_k
    assert gap_large_k < 0.02


def test_capacity_formula_matches_brute_force_simulation() -> None:
    lam, k, alpha, n_nulls, trials = 0.05, 20, 0.05, 2_000, 20_000

    simulated = simulate_capacity(np.random.default_rng(8), lam, k, alpha, n_nulls, trials)
    predicted = capacity_pi(np.array([lam]), k, alpha, np.random.default_rng(9), 200_000)[0]

    standard_error = np.sqrt(predicted * (1 - predicted) / trials)
    assert abs(simulated - predicted) < 4 * standard_error + 0.01


def test_simulated_capacity_uses_the_gap_test_decision() -> None:
    # With the related item far above the nulls (lambda tiny), the test nearly always fires.
    simulated = simulate_capacity(np.random.default_rng(10), 1e-6, 20, 0.05, 500, 2_000)

    assert simulated > 0.99


def test_capacity_with_error_reports_the_same_mean_and_a_positive_error() -> None:
    lambdas = np.array([0.01, 0.1])

    mean, error = capacity_pi_with_error(lambdas, 20, 0.05, np.random.default_rng(11), 40_000)
    plain = capacity_pi(lambdas, 20, 0.05, np.random.default_rng(11), 40_000)

    np.testing.assert_allclose(mean, plain)
    assert np.all(error > 0) and np.all(error < 0.01)


def test_sampled_capacity_with_exponential_nulls_matches_brute_force() -> None:
    lam, k, alpha, n_nulls, trials = 0.05, 20, 0.05, 2_000, 20_000

    sampled = simulate_capacity_sampled(
        np.random.default_rng(12), family("exponential"), lam, k, alpha, n_nulls, trials
    )
    brute = simulate_capacity(np.random.default_rng(13), lam, k, alpha, n_nulls, trials)

    standard_error = np.sqrt(2 * brute * (1 - brute) / trials)
    assert abs(sampled - brute) < 4 * standard_error


def test_sampled_capacity_is_lower_under_a_gaussian_null() -> None:
    lam, k, alpha, n_nulls, trials = 0.05, 20, 0.05, 10_000, 20_000

    gaussian = simulate_capacity_sampled(
        np.random.default_rng(14), family("gaussian"), lam, k, alpha, n_nulls, trials
    )
    exponential = simulate_capacity_sampled(
        np.random.default_rng(15), family("exponential"), lam, k, alpha, n_nulls, trials
    )

    assert gaussian < exponential - 0.05
