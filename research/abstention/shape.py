"""Shape-corrected gap statistic (PROPOSAL Section 6, defined in Section 8.2.12).

Model, per memory and conditional on ``t = s(k+1)``: the ``k`` scores above ``t`` are
independent with a bounded power tail, survival ``((y* - y) / (y* - t))**gamma`` on
``(t, y*)``. Rank 1 is censored at ``s(2)``, because it may be the related item. Then
``z = -log(y* - s)`` has an exponential tail, and the gap ratio of Section 5.1 applied to
``z`` is the statistic.

- ``gamma`` is pooled across memories by maximising, over ``GAMMA_GRID``, the summed
  likelihood of the location- and scale-free ratios ``w_i = (s(i) - t) / (s(2) - t)``,
  ``i = 3..k``. The unknown endpoint is integrated out:
  ``log f(w) = log k! + (k-1) log gamma
  + log int_0^1 u^(k-2) (1-u)^(2 gamma - 1) prod_i (1 - u w_i)^(gamma - 1) du``.
  At ``gamma = inf`` (exponential tail) this is ``log k! + log (k-2)! - (k-1) log(2 + sum w)``.
- With ``gamma`` fixed, each memory's endpoint is the maximum-likelihood value from ranks
  ``2..k+1``. In units of ``d = s(2) - t`` with ``v = (y* - s(2)) / d`` and
  ``delta_i = (s(2) - s(i)) / d``, the log-likelihood is
  ``(gamma - 1) sum_{i=2..k} log(v + delta_i) + gamma log v - k gamma log(1 + v)``.
- If ``s(1) >= y*`` the statistic is ``+inf``; a memory with ``s(2) = s(k+1)`` is undefined
  (``NaN``) and is left out of the pooling. At ``gamma = inf`` the statistic is the plain
  gap ratio.
"""

from __future__ import annotations

import math

import numpy as np
from numpy.typing import NDArray
from scipy.special import gammaln, logsumexp

K = 20
GAMMA_GRID: tuple[float, ...] = (*(10.0 ** (j / 40) for j in range(161)), math.inf)

_LOG_X = np.linspace(-25.0, 10.0, 701)  # u = x / (1 + x)
_U = np.exp(_LOG_X) / (1.0 + np.exp(_LOG_X))
_LOG_U = np.log(_U)
_LOG_1MU = -np.log1p(np.exp(_LOG_X))
_LOG_STEP = math.log(_LOG_X[1] - _LOG_X[0])
_THETA = np.linspace(-10.0, 12.0, 221)  # log v
_GOLDEN = (math.sqrt(5.0) - 1.0) / 2.0
_GOLDEN_STEPS = 40

FloatArray = NDArray[np.float64]


def _spread(top: FloatArray, k: int) -> tuple[FloatArray, NDArray[np.bool_]]:
    d = top[:, 1] - top[:, k]
    valid = d > 0
    return np.where(valid, d, 1.0), valid


def _ratios(top: FloatArray, k: int) -> tuple[FloatArray, NDArray[np.bool_]]:
    """``w_i = (s(i) - s(k+1)) / (s(2) - s(k+1))`` for ``i = 3..k``."""
    d, valid = _spread(top, k)
    return (top[:, 2:k] - top[:, k : k + 1]) / d[:, None], valid


def _shape_sums(w: FloatArray) -> FloatArray:
    """``sum_i log(1 - u w_i)`` on the integration grid, one row per memory."""
    sums = np.zeros((w.shape[0], _U.size))
    for column in range(w.shape[1]):
        sums += np.log1p(-_U[None, :] * w[:, column : column + 1])
    return sums


def _loglik(sums: FloatArray, w: FloatArray, gamma: float, k: int) -> FloatArray:
    if math.isinf(gamma):
        return np.asarray(gammaln(k + 1) + gammaln(k - 1) - (k - 1) * np.log(2.0 + w.sum(axis=1)))
    log_integrand = (k - 1) * _LOG_U + 2.0 * gamma * _LOG_1MU + (gamma - 1.0) * sums
    integral = logsumexp(log_integrand, axis=1) + _LOG_STEP
    return np.asarray(gammaln(k + 1) + (k - 1) * math.log(gamma) + integral)


def loglik_table(top: FloatArray, grid: tuple[float, ...] = GAMMA_GRID, k: int = K) -> FloatArray:
    """Invariant log-likelihood of every memory (rows) at every grid ``gamma`` (columns)."""
    w, valid = _ratios(np.asarray(top, dtype=np.float64), k)
    sums = _shape_sums(w[valid])
    table = np.full((w.shape[0], len(grid)), np.nan)
    for column, gamma in enumerate(grid):
        table[valid, column] = _loglik(sums, w[valid], gamma, k)
    return table


def invariant_loglik(top: FloatArray, gamma: float, k: int = K) -> FloatArray:
    return loglik_table(top, (gamma,), k)[:, 0]


def pooled_gamma_index(table: FloatArray) -> int:
    """Grid column with the largest summed log-likelihood over the defined memories."""
    return int(np.argmax(np.nansum(table, axis=0)))


def pooled_gamma(top: FloatArray, k: int = K) -> float:
    return GAMMA_GRID[pooled_gamma_index(loglik_table(top, GAMMA_GRID, k))]


def _profile(theta: FloatArray, delta: FloatArray, gamma: float, k: int) -> FloatArray:
    v = np.exp(theta)
    body = np.log(v[..., None] + delta[:, None, :]).sum(axis=2)
    return np.asarray((gamma - 1.0) * body + gamma * theta - k * gamma * np.log1p(v))


def _endpoint(delta: FloatArray, gamma: float, k: int) -> FloatArray:
    """Maximum-likelihood ``v`` per memory: grid search over ``log v``, then golden section."""
    rows = delta.shape[0]
    values = _profile(np.broadcast_to(_THETA, (rows, _THETA.size)), delta, gamma, k)
    best = np.argmax(values, axis=1)
    low = _THETA[np.clip(best - 1, 0, _THETA.size - 1)]
    high = _THETA[np.clip(best + 1, 0, _THETA.size - 1)]
    for _ in range(_GOLDEN_STEPS):
        a, c = high - _GOLDEN * (high - low), low + _GOLDEN * (high - low)
        left = (
            _profile(a[:, None], delta, gamma, k)[:, 0]
            >= _profile(c[:, None], delta, gamma, k)[:, 0]
        )
        high, low = np.where(left, c, high), np.where(left, low, a)
    return np.asarray(np.exp((low + high) / 2.0))


def shape_statistic(top: FloatArray, gamma: float, k: int = K) -> FloatArray:
    """Gap ratio on ``z = -log(y* - s)``; ``+inf`` beyond the fitted endpoint."""
    scores = np.asarray(top, dtype=np.float64)
    d, valid = _spread(scores, k)
    # e_i = (s(2) - s(i)) / d for i = 1..k+1, so e_1 <= 0 = e_2 <= ... <= e_{k+1} = 1
    e = (scores[:, 1:2] - scores[:, : k + 1]) / d[:, None]
    if math.isinf(gamma):
        z = -e
        beyond = np.zeros(scores.shape[0], dtype=bool)
    else:
        v = np.full(scores.shape[0], np.inf)
        v[valid] = _endpoint(e[valid, 1:k], gamma, k)
        beyond = valid & (v + e[:, 0] <= 0.0)
        with np.errstate(invalid="ignore", divide="ignore"):
            z = -np.log(np.where(beyond[:, None], 1.0, v[:, None] + e))
    with np.errstate(invalid="ignore", divide="ignore"):
        spacings = np.arange(1, k + 1) * (z[:, :k] - z[:, 1 : k + 1])
        numerator, denominator = spacings[:, 0], spacings[:, 1:k].mean(axis=1)
        ratio = np.where(denominator > 0.0, numerator / denominator, np.nan)
    ratio = np.where(beyond, np.inf, ratio)
    return np.asarray(np.where(valid, ratio, np.nan))
