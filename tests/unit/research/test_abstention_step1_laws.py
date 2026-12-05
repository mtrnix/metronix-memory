"""Tests for the Step 1 drift (Proposition 3) and capacity (Proposition 4) experiments."""

from __future__ import annotations

import numpy as np
import pytest

from research.abstention.experiments.step1_laws import (
    DriftThresholds,
    calibrate_drift,
    capacity_table_cell,
    capacity_validation_cell,
    drift_cell,
    predicted_top_frr,
    query_parameters,
)


def test_query_parameters_are_constant_for_the_homogeneous_population() -> None:
    mu, sigma = query_parameters(np.random.default_rng(0), "homogeneous", 5)

    np.testing.assert_array_equal(mu, np.zeros(5))
    np.testing.assert_array_equal(sigma, np.ones(5))


def test_query_parameters_reject_unknown_population() -> None:
    with pytest.raises(ValueError):
        query_parameters(np.random.default_rng(0), "bimodal", 5)


def test_homogeneous_prediction_attains_the_upper_bound() -> None:
    mu, sigma = np.zeros(1), np.ones(1)
    thresholds = calibrate_drift("homogeneous", alphas=(0.05,), quadrature=1, margin_trials=2_000)
    tau = thresholds.top[0.05]

    predicted = predicted_top_frr(mu, sigma, tau, n=5_000)

    assert predicted == pytest.approx(1 - 0.95**10, rel=1e-6)


def test_calibrated_top_threshold_hits_alpha_at_the_base_size() -> None:
    thresholds = calibrate_drift(
        "heterogeneous", alphas=(0.05,), quadrature=50_000, margin_trials=2_000
    )
    mu, sigma = thresholds.quadrature

    assert predicted_top_frr(mu, sigma, thresholds.top[0.05], n=500) == pytest.approx(
        0.05, abs=1e-6
    )


def test_drift_cell_matches_prediction_and_keeps_gap_test_valid() -> None:
    thresholds = calibrate_drift(
        "heterogeneous", alphas=(0.05,), quadrature=50_000, margin_trials=20_000
    )

    rows = drift_cell("heterogeneous", multiplier=10, trials=20_000, thresholds=thresholds)
    row = rows[0]

    assert isinstance(thresholds, DriftThresholds)
    assert row["n"] == 5_000
    assert abs(float(row["top_z_vs_prediction"])) < 4.5
    assert row["alpha"] <= row["top_predicted"] <= row["top_upper_bound"]
    assert float(row["gap_rate"]) < 0.05 + 4 * np.sqrt(0.05 * 0.95 / 20_000)


def test_capacity_table_cell_lists_formula_limit_and_top_one() -> None:
    rows = capacity_table_cell(k=20, alpha=0.05, n_mc=20_000)

    assert len(rows) == 10
    for row in rows:
        assert row["pi"] <= row["top1"]
        assert row["pi_se"] > 0


def test_capacity_validation_cell_agrees_with_the_formula_for_exponential_nulls() -> None:
    row = capacity_validation_cell(
        "sampled", "exponential", n=100_000, k=20, alpha=0.05, lam=0.05, trials=20_000
    )

    error = np.sqrt(row["predicted"] * (1 - row["predicted"]) / 20_000) + row["predicted_se"]
    assert abs(row["simulated"] - row["predicted"]) < 4 * error
