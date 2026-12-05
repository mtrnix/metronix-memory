"""Step 1 checks of the two laws: drift (Proposition 3) and capacity (Proposition 4).

Drift. Each query has Gaussian null scores with its own location and scale. A threshold
on the top score is calibrated at ``N0`` from the exact formula; a threshold on the
margin ``X_(1) - X_(2)`` is calibrated at ``N0`` by simulation; the gap test needs no
calibration. All three are then run at ``m * N0``. The top-score rule is compared with
``1 - E[a_q^m]`` and its bounds ``[alpha, 1 - (1 - alpha)^m]``.

Capacity. ``pi_{k,alpha}(lambda)`` is tabulated from its one-dimensional formula and
checked against simulation: brute force at small ``n``, exact order-statistic sampling at
large ``n``, and Gaussian and spherical-cosine nulls, where the formula is only an upper
reference.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
from scipy import optimize, stats

from research.abstention.experiments.common import cell_rng, clopper_pearson, rate_summary
from research.abstention.stats import block_pvalue, block_statistic
from research.abstention.synthetic.capacity import (
    capacity_limit,
    capacity_pi_with_error,
    simulate_capacity,
    simulate_capacity_sampled,
)
from research.abstention.synthetic.families import family
from research.abstention.synthetic.samplers import family_top

Row = dict[str, Any]
FloatArray = np.ndarray

DRIFT_N0 = 500
DRIFT_MULTIPLIERS = (1, 2, 5, 10, 20, 100)
DRIFT_ALPHAS = (0.05, 0.10)
DRIFT_K = 20
DRIFT_POPULATIONS = ("homogeneous", "heterogeneous")
HETEROGENEOUS_LOCATION_SD = 0.5
HETEROGENEOUS_LOG_SCALE_HALF_WIDTH = 0.5
THRESHOLD_BRACKET = (-10.0, 30.0)

CAPACITY_K = (5, 10, 20, 50, 100)
CAPACITY_ALPHAS = (0.01, 0.05, 0.10)
CAPACITY_LAMBDAS = (0.001, 0.002, 0.005, 0.01, 0.02, 0.05, 0.1, 0.2, 0.5, 1.0)
VALIDATION_K = (10, 20, 50)
VALIDATION_ALPHA = 0.05
VALIDATION_LAMBDAS = (0.01, 0.05, 0.2)
VALIDATION_MC = 200_000


# --- drift -------------------------------------------------------------------------------


def query_parameters(
    rng: np.random.Generator, population: str, size: int
) -> tuple[FloatArray, FloatArray]:
    """Per-query location and scale of the Gaussian null scores."""
    if population == "homogeneous":
        return np.zeros(size), np.ones(size)
    if population == "heterogeneous":
        location = rng.normal(0.0, HETEROGENEOUS_LOCATION_SD, size)
        half_width = HETEROGENEOUS_LOG_SCALE_HALF_WIDTH
        scale = np.exp(rng.uniform(-half_width, half_width, size))
        return location, scale
    raise ValueError(f"unknown population {population!r}; expected one of {DRIFT_POPULATIONS}")


def predicted_top_frr(mu: FloatArray, sigma: FloatArray, tau: float, n: int) -> float:
    """``1 - E_q[F_q(tau)^n]`` over the query sample ``(mu, sigma)``."""
    log_cdf = stats.norm.logcdf((tau - mu) / sigma)
    return float(1.0 - np.mean(np.exp(n * log_cdf)))


@dataclass(frozen=True)
class DriftThresholds:
    """Thresholds calibrated at ``N0`` and the query sample used for the prediction."""

    population: str
    top: dict[float, float]
    margin: dict[float, float]
    quadrature: tuple[FloatArray, FloatArray]


def _simulate_drift_tops(
    rng: np.random.Generator, population: str, n: int, trials: int
) -> FloatArray:
    mu, sigma = query_parameters(rng, population, trials)
    standard = family_top(rng, family("gaussian"), n, DRIFT_K + 1, trials).scores
    return np.asarray(mu[:, None] + sigma[:, None] * standard, dtype=np.float64)


def _solve_top_threshold(mu: FloatArray, sigma: FloatArray, alpha: float) -> float:
    """The top-score threshold whose predicted rate at ``N0`` is ``alpha``."""

    def excess(threshold: float) -> float:
        return predicted_top_frr(mu, sigma, threshold, DRIFT_N0) - alpha

    return float(optimize.brentq(excess, THRESHOLD_BRACKET[0], THRESHOLD_BRACKET[1]))


def calibrate_drift(
    population: str,
    alphas: tuple[float, ...] = DRIFT_ALPHAS,
    quadrature: int = 400_000,
    margin_trials: int = 200_000,
) -> DriftThresholds:
    """Top-score thresholds from the formula, margin thresholds from a calibration run."""
    mu, sigma = query_parameters(cell_rng("drift-quadrature", population), population, quadrature)
    top = {alpha: _solve_top_threshold(mu, sigma, alpha) for alpha in alphas}
    tops = _simulate_drift_tops(
        cell_rng("drift-calibration", population), population, DRIFT_N0, margin_trials
    )
    margins = tops[:, 0] - tops[:, 1]
    margin = {alpha: float(np.quantile(margins, 1.0 - alpha)) for alpha in alphas}
    return DriftThresholds(population, top, margin, (mu, sigma))


def drift_cell(
    population: str, multiplier: int, trials: int, thresholds: DriftThresholds
) -> list[Row]:
    """False-retrieval rates of the three rules at ``multiplier * N0``."""
    n = multiplier * DRIFT_N0
    tops = _simulate_drift_tops(cell_rng("drift", population, multiplier), population, n, trials)
    gap_p = block_pvalue(block_statistic(tops, k=DRIFT_K), k=DRIFT_K)
    mu, sigma = thresholds.quadrature
    rows: list[Row] = []
    for alpha, tau in thresholds.top.items():
        top_summary = rate_summary(tops[:, 0] > tau, alpha)
        predicted = predicted_top_frr(mu, sigma, tau, n)
        top_rate = float(top_summary["rate"])
        rows.append(
            {
                "population": population,
                "multiplier": multiplier,
                "n": n,
                "alpha": alpha,
                "trials": trials,
                "top_rate": top_rate,
                "top_ci_low": top_summary["ci_low"],
                "top_ci_high": top_summary["ci_high"],
                "top_predicted": predicted,
                "top_z_vs_prediction": (top_rate - predicted)
                / np.sqrt(predicted * (1.0 - predicted) / trials),
                "top_upper_bound": 1.0 - (1.0 - alpha) ** multiplier,
                "margin_rate": float(np.mean(tops[:, 0] - tops[:, 1] > thresholds.margin[alpha])),
                "gap_rate": float(np.mean(gap_p <= alpha)),
            }
        )
    return rows


# --- capacity ------------------------------------------------------------------------------


def capacity_table_cell(k: int, alpha: float, n_mc: int) -> list[Row]:
    """``pi_{k,alpha}`` over the lambda grid, with the large-k limit and top-1 success."""
    lambdas = np.array(CAPACITY_LAMBDAS)
    pi, error = capacity_pi_with_error(lambdas, k, alpha, cell_rng("capacity", k, alpha), n_mc)
    limit = capacity_limit(lambdas, alpha)
    return [
        {
            "k": k,
            "alpha": alpha,
            "lambda": float(lam),
            "pi": float(pi[i]),
            "pi_se": float(error[i]),
            "limit": float(limit[i]),
            "top1": float(np.exp(-lam)),
        }
        for i, lam in enumerate(lambdas)
    ]


def capacity_validation_cell(
    method: str, null_name: str, n: int, k: int, alpha: float, lam: float, trials: int
) -> Row:
    """Simulated ``P(related first and test fires)`` against the exponential formula."""
    rng = cell_rng("capacity-validation", method, null_name, n, k, alpha, lam)
    if method == "brute":
        if null_name != "exponential":
            raise ValueError("brute-force validation is only defined for exponential nulls")
        simulated = simulate_capacity(rng, lam, k, alpha, n, trials)
    elif method == "sampled":
        simulated = simulate_capacity_sampled(rng, family(null_name), lam, k, alpha, n, trials)
    else:
        raise ValueError(f"unknown method {method!r}; expected 'brute' or 'sampled'")
    predicted, error = capacity_pi_with_error(
        np.array([lam]), k, alpha, cell_rng("capacity-prediction", k, alpha, lam), VALIDATION_MC
    )
    hits = int(round(simulated * trials))
    low, high = clopper_pearson(hits, trials)
    return {
        "method": method,
        "null": null_name,
        "n": n,
        "k": k,
        "alpha": alpha,
        "lambda": lam,
        "trials": trials,
        "simulated": simulated,
        "ci_low": low,
        "ci_high": high,
        "predicted": float(predicted[0]),
        "predicted_se": float(error[0]),
        "top1": float(np.exp(-lam)),
    }
