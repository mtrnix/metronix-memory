"""Step 1 null experiments: Proposition 1, Proposition 2 and the DFR reversal.

- ``prop1_*``: exponential scores sampled in full (no order-statistic shortcut), the
  pre-registered checkpoint of PROPOSAL.md, Section 9, plus small ``N`` and ``j > 1``.
- ``family_cell``: every null family of ``synthetic.families`` with exact order-statistic
  sampling up to ``N = 10^6``. Besides the rejection rates it checks the pathwise
  inequality of Proposition 2(1), ``T_j <= T_j^E`` (reversed for DFR tails), on every
  sample.
- ``gapped_cell``: a distribution with A2 or A2' only above ``u = 0`` and a body far below,
  for the conditional statement 2(2) and the unconditional bound 2(3).
"""

from __future__ import annotations

from typing import Any

import numpy as np
from scipy import stats

from research.abstention.experiments.common import cell_rng, rate_summary
from research.abstention.stats import block_pvalue, block_statistic
from research.abstention.synthetic.families import family
from research.abstention.synthetic.order_stats import brute_force_top
from research.abstention.synthetic.samplers import GappedTail, family_top, gapped_top

Row = dict[str, Any]

ALPHAS = (0.01, 0.05, 0.10, 0.20)
K_VALUES = (10, 20, 50)
KEPT_SCORES = max(K_VALUES) + 1
PREREGISTERED_SIZES = (100, 1_000, 10_000, 100_000)
PROP1_SIZES = (11, 21, 51, *PREREGISTERED_SIZES)
FAMILY_SIZES = (11, 21, 40, 51, 100, 1_000, 10_000, 100_000, 1_000_000)
GAPPED_K = (5, 10, 20)
PATHWISE_RTOL = 1e-9

# Families whose hazard rises and then falls: (distribution, shape, grid for the peak).
_HAZARD_PEAK: dict[str, tuple[Any, float, tuple[float, float]]] = {
    "student_t3": (stats.t, 3.0, (-5.0, 100.0)),
    "lognormal_1": (stats.lognorm, 1.0, (1e-4, 100.0)),
}
_PEAK_GRID_POINTS = 400_001


def j_values(k: int) -> list[int]:
    """Block sizes checked for each ``k``: the first, middle and last block."""
    return sorted({1, max(1, k // 2), k - 1})


def _ks_uniform(p_value: np.ndarray) -> tuple[float, float]:
    finite = p_value[np.isfinite(p_value)]
    result = stats.kstest(finite, "uniform")
    return float(result.statistic), float(result.pvalue)


def _test_statistics(top: np.ndarray, k: int, j: int) -> tuple[np.ndarray, np.ndarray]:
    statistic = block_statistic(top[:, : k + 1], k=k, j=j)
    return statistic, block_pvalue(statistic, k=k, j=j)


def _alpha_rows(base: Row, p_value: np.ndarray) -> list[Row]:
    rows = []
    for alpha in ALPHAS:
        rejected = np.nan_to_num(p_value, nan=1.0) <= alpha
        rows.append({**base, "alpha": alpha, **rate_summary(rejected, alpha)})
    return rows


# --- Proposition 1 ------------------------------------------------------------------


def prop1_top(n: int, chunk: int, trials: int) -> np.ndarray:
    """Top ``min(n, 51)`` of ``n`` Exp(1) draws per trial, drawing all ``n``."""
    rng = cell_rng("prop1", n, chunk)
    kept = min(n, KEPT_SCORES)
    return brute_force_top(rng, lambda r, shape: r.standard_exponential(shape), n, kept, trials)


def prop1_rows(n: int, top: np.ndarray) -> list[Row]:
    """Rejection rates and a uniformity test of the p-value for every valid ``(k, j)``."""
    rows: list[Row] = []
    for k in K_VALUES:
        if k + 1 > min(n, top.shape[1]):
            continue
        for j in j_values(k):
            _, p_value = _test_statistics(top, k, j)
            ks_statistic, ks_pvalue = _ks_uniform(p_value)
            base: Row = {
                "n": n,
                "k": k,
                "j": j,
                "preregistered": j == 1 and n in PREREGISTERED_SIZES,
                "ks_statistic": ks_statistic,
                "ks_pvalue": ks_pvalue,
                "nan": int(np.count_nonzero(np.isnan(p_value))),
            }
            rows.extend(_alpha_rows(base, p_value))
    return rows


# --- Proposition 2 over the null families ---------------------------------------------


def curvature_start(name: str) -> float:
    """Smallest cumulative hazard from which ``phi`` has the family's declared curvature.

    Zero for families whose tail type holds on the whole support. For the Student-t and
    log-normal families, whose hazard rises and then falls, the hazard at its peak.
    """
    if name not in _HAZARD_PEAK:
        return 0.0
    distribution, shape, (low, high) = _HAZARD_PEAK[name]
    grid = np.linspace(low, high, _PEAK_GRID_POINTS)
    log_hazard = distribution.logpdf(grid, shape) - distribution.logsf(grid, shape)
    peak = grid[int(np.argmax(log_hazard))]
    return float(-distribution.logsf(peak, shape))


def _pathwise_check(
    tail: str, statistic: np.ndarray, hazard_statistic: np.ndarray, in_region: np.ndarray
) -> tuple[int, int, float]:
    """Violations of Proposition 2(1) (or its reversal), rows checked, worst log excess."""
    log_excess = np.log(statistic[in_region]) - np.log(hazard_statistic[in_region])
    if tail == "dfr":
        log_excess = -log_excess
    elif tail == "exponential":
        log_excess = np.abs(log_excess)
    finite = log_excess[np.isfinite(log_excess)]
    worst = float(finite.max()) if finite.size else float("nan")
    violations = int(np.count_nonzero(finite > np.log1p(PATHWISE_RTOL)))
    return violations, int(in_region.sum()), worst


def family_cell(name: str, n: int, trials: int) -> list[Row]:
    """Rates, uniformity and the pathwise check for one family and memory size."""
    null = family(name)
    kept = min(n, KEPT_SCORES)
    sample = family_top(cell_rng("family", name, n), null, n, kept, trials)
    start = curvature_start(name)
    rows: list[Row] = []
    for k in K_VALUES:
        if k + 1 > kept:
            continue
        in_region = sample.hazards[:, k] >= start
        for j in j_values(k):
            statistic, p_value = _test_statistics(sample.scores, k, j)
            hazard_statistic, _ = _test_statistics(sample.hazards, k, j)
            violations, checked, worst = _pathwise_check(
                null.tail, statistic, hazard_statistic, in_region
            )
            ks_statistic, ks_pvalue = _ks_uniform(p_value)
            base: Row = {
                "family": name,
                "tail": null.tail,
                "n": n,
                "k": k,
                "j": j,
                "ks_statistic": ks_statistic,
                "ks_pvalue": ks_pvalue,
                "pathwise_violations": violations,
                "pathwise_checked": checked,
                "pathwise_worst_log_excess": worst,
                "nan": int(np.count_nonzero(np.isnan(p_value))),
            }
            rows.extend(_alpha_rows(base, p_value))
    return rows


# --- Proposition 2(2)-(3): the conditional statement and the unconditional bound ------


def _conditional_summary(rejected: np.ndarray, alpha: float) -> Row:
    if rejected.size == 0:
        return {"conditional_trials": 0, "conditional_rate": float("nan"), "conditional_z": 0.0}
    summary = rate_summary(rejected, alpha)
    return {
        "conditional_trials": summary["trials"],
        "conditional_rate": summary["rate"],
        "conditional_z": summary["z"],
    }


def gapped_sizes(k: int) -> list[int]:
    """Memory sizes for the gapped distribution, from the smallest valid one upwards."""
    return [k + 1, k + 3, 2 * k, 3 * k, 4 * k, 6 * k]


def gapped_cell(tail: GappedTail, k: int, n: int, trials: int) -> list[Row]:
    """Conditional rate on ``A_0``, unconditional rate and the bound of Proposition 2(3)."""
    scores, tail_counts = gapped_top(cell_rng("gapped", tail, k, n), tail, n, k + 1, trials)
    event = tail_counts >= k + 1
    _, p_value = _test_statistics(scores, k, 1)
    event_probability = float(stats.binom.sf(k, n, 0.5))
    rows: list[Row] = []
    for alpha in ALPHAS:
        rejected = np.nan_to_num(p_value, nan=1.0) <= alpha
        rows.append(
            {
                "tail": tail,
                "n": n,
                "k": k,
                "j": 1,
                "alpha": alpha,
                "event_rate": float(event.mean()),
                "event_probability": event_probability,
                **_conditional_summary(rejected[event], alpha),
                **rate_summary(rejected, alpha),
                "bound": alpha + (1.0 - alpha) * (1.0 - event_probability),
            }
        )
    return rows
