"""Gap-ratio test for "nothing related to the query is stored".

Implements the statistic of docs/research/PROOFS.md:

    D_i = i * (s_(i) - s_(i+1)),                     i = 1..k
    T_j = mean(D_1..D_j) / mean(D_{j+1}..D_k)         (R_k = T_1)
    p   = P(F(2j, 2(k-j)) >= T_j)

for the k + 1 largest scores of one query. Under independent scores with an exponential
tail the p-value is exactly uniform (Proposition 1); under a log-concave tail it is
super-uniform (Proposition 2). No fitting, labels or calibration data are involved.

All functions accept a single score vector of shape (N,) or a batch of shape (B, N) and
work row-wise on the last axis.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import ArrayLike, NDArray
from scipy import special, stats

FloatArray = NDArray[np.float64]

DEFAULT_K = 20
DEFAULT_J = 1


@dataclass(frozen=True)
class GapTestResult:
    """Statistic and p-value of the gap test, one entry per query."""

    statistic: FloatArray
    p_value: FloatArray
    k: int
    j: int


def _validate_kj(k: int, j: int) -> None:
    if k < 2:
        raise ValueError(f"k must be at least 2, got {k}")
    if not 1 <= j <= k - 1:
        raise ValueError(f"j must satisfy 1 <= j <= k - 1, got j={j}, k={k}")


def top_scores(scores: ArrayLike, m: int) -> FloatArray:
    """The ``m`` largest scores along the last axis, sorted in decreasing order."""
    values = np.asarray(scores, dtype=np.float64)
    if values.ndim == 0:
        raise ValueError("scores must have at least one dimension")
    n_items = values.shape[-1]
    if m < 1 or m > n_items:
        raise ValueError(f"cannot take the top {m} of {n_items} scores")
    if not np.all(np.isfinite(values)):
        raise ValueError("scores must be finite")
    if m < n_items:
        values = np.partition(values, n_items - m, axis=-1)[..., n_items - m :]
    return np.flip(np.sort(values, axis=-1), axis=-1)


def normalized_spacings(top: ArrayLike, k: int) -> FloatArray:
    """``D_i = i (s_(i) - s_(i+1))`` for ``i = 1..k`` from decreasingly sorted scores."""
    values = np.asarray(top, dtype=np.float64)
    if values.shape[-1] < k + 1:
        raise ValueError(f"need at least k + 1 = {k + 1} sorted scores, got {values.shape[-1]}")
    gaps = values[..., :k] - values[..., 1 : k + 1]
    ranks = np.arange(1, k + 1, dtype=np.float64)
    return np.asarray(ranks * gaps, dtype=np.float64)


def block_statistic(scores: ArrayLike, k: int = DEFAULT_K, j: int = DEFAULT_J) -> FloatArray:
    """``T_j`` for each row of ``scores``; ``NaN`` where the denominator is zero (ties)."""
    _validate_kj(k, j)
    spacings = normalized_spacings(top_scores(scores, k + 1), k)
    numerator = spacings[..., :j].mean(axis=-1)
    denominator = spacings[..., j:k].mean(axis=-1)
    with np.errstate(divide="ignore", invalid="ignore"):
        statistic = np.where(denominator > 0.0, numerator / denominator, np.nan)
    return np.asarray(statistic, dtype=np.float64)


def block_pvalue(statistic: ArrayLike, k: int = DEFAULT_K, j: int = DEFAULT_J) -> FloatArray:
    """``P(F(2j, 2(k-j)) >= t)``; closed form ``(1 + t/(k-1))^-(k-1)`` for ``j = 1``."""
    _validate_kj(k, j)
    t = np.asarray(statistic, dtype=np.float64)
    if np.any(t < 0.0):
        raise ValueError("the statistic is non-negative by construction")
    with np.errstate(over="ignore", divide="ignore", invalid="ignore"):
        if j == 1:
            p_value = np.exp(-(k - 1) * np.log1p(t / (k - 1)))
        else:
            x = (k - j) / ((k - j) + j * t)
            p_value = np.asarray(special.betainc(k - j, j, x), dtype=np.float64)
    return np.asarray(p_value, dtype=np.float64)


def critical_ratio(alpha: float, k: int = DEFAULT_K, j: int = DEFAULT_J) -> float:
    """The value ``r`` with ``P(F(2j, 2(k-j)) >= r) = alpha``; reject when ``T_j >= r``."""
    _validate_kj(k, j)
    if not 0.0 < alpha < 1.0:
        raise ValueError(f"alpha must lie in (0, 1), got {alpha}")
    if j == 1:
        return float((k - 1) * np.expm1(-np.log(alpha) / (k - 1)))
    return float(stats.f.isf(alpha, 2 * j, 2 * (k - j)))


def gap_test(scores: ArrayLike, k: int = DEFAULT_K, j: int = DEFAULT_J) -> GapTestResult:
    """Run the gap test on one query (shape ``(N,)``) or a batch (shape ``(B, N)``)."""
    statistic = block_statistic(scores, k=k, j=j)
    return GapTestResult(statistic=statistic, p_value=block_pvalue(statistic, k=k, j=j), k=k, j=j)
