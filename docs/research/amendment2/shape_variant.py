"""Shape-corrected gap test: a runnable definition (scratch, not committed).

Input per memory: the top k+1 = 21 scores, decreasing (columns s01..s21 of rows.csv.gz).

Model (conditional on t = s(k+1)): the k exceedances are iid with survival
    G(y) = ((y* - y) / (y* - t))**gamma   on (t, y*),
i.e. a bounded power tail (Weibull max-domain, xi = -1/gamma). Rank 1 is censored at s(2)
(it may be the related item). gamma is pooled across rows; y* is per row.

Normalised units per row: d_t = s(2) - s(k+1) > 0, delta_i = (s(2) - s(i)) / d_t for
i = 2..k (delta_2 = 0), v = (y* - s(2)) / d_t > 0, margin m = (s(1) - s(2)) / d_t.

Censored log-likelihood (constant -(k-1) log d_t dropped, same for every gamma):
    l(v; gamma) = (k-1) log gamma + (gamma-1) sum_{i=2..k} log(v + delta_i)
                  + gamma log v - k gamma log(1 + v)
Exponential limit (gamma = inf): sigma' = (1 + sum_{i=2..k}(1 - delta_i)) / (k-1),
    l = -(k-1) (log sigma' + 1).
"""

from __future__ import annotations

import numpy as np
from numpy.typing import NDArray

FloatArray = NDArray[np.float64]

K = 20
ALPHA = 0.05
GAMMA_GRID = np.concatenate([10.0 ** (np.arange(0, 161) / 40.0), [np.inf]])  # 1..1e4, inf
THETA_GRID = np.linspace(-10.0, 12.0, 111)  # log v; v from 4.5e-5 to 1.6e5
GOLDEN_STEPS = 40
_PHI = (np.sqrt(5.0) - 1.0) / 2.0


def normalise(top: FloatArray, k: int = K) -> tuple[FloatArray, FloatArray, FloatArray]:
    """delta (B, k-1) for ranks 2..k, margin m (B,), and validity mask (d_t > 0)."""
    s2, t = top[:, 1], top[:, k]
    d_t = s2 - t
    valid = d_t > 0
    safe = np.where(valid, d_t, 1.0)
    delta = (s2[:, None] - top[:, 1:k]) / safe[:, None]
    margin = (top[:, 0] - s2) / safe
    return delta, margin, valid


def loglik(theta: FloatArray, gamma: float, delta: FloatArray) -> FloatArray:
    """l(v; gamma) at v = exp(theta); theta shape (B, G), delta shape (B, k-1)."""
    k = delta.shape[1] + 1
    v = np.exp(theta)
    body = np.log(v[:, :, None] + delta[:, None, :]).sum(axis=2)
    return (k - 1) * np.log(gamma) + (gamma - 1) * body + gamma * theta - k * gamma * np.log1p(v)


def fit_endpoint(delta: FloatArray, gamma: float) -> tuple[FloatArray, FloatArray]:
    """Per-row MLE of v given gamma: grid argmax over theta, then golden-section refine.

    Returns (v_hat, profile log-likelihood). gamma = inf returns v = inf and the
    exponential-limit likelihood.
    """
    b, k = delta.shape[0], delta.shape[1] + 1
    if np.isinf(gamma):
        sigma = (1.0 + (1.0 - delta).sum(axis=1)) / (k - 1)
        return np.full(b, np.inf), -(k - 1) * (np.log(sigma) + 1.0)
    grid = np.broadcast_to(THETA_GRID, (b, THETA_GRID.size))
    values = loglik(grid, gamma, delta)
    j = np.argmax(values, axis=1)
    lo = THETA_GRID[np.clip(j - 1, 0, THETA_GRID.size - 1)]
    hi = THETA_GRID[np.clip(j + 1, 0, THETA_GRID.size - 1)]
    for _ in range(GOLDEN_STEPS):
        a = hi - _PHI * (hi - lo)
        c = lo + _PHI * (hi - lo)
        fa = loglik(a[:, None], gamma, delta)[:, 0]
        fc = loglik(c[:, None], gamma, delta)[:, 0]
        left = fa >= fc
        hi = np.where(left, c, hi)
        lo = np.where(left, lo, a)
    theta = (lo + hi) / 2.0
    return np.exp(theta), loglik(theta[:, None], gamma, delta)[:, 0]


def statistic(delta: FloatArray, margin: FloatArray, v: FloatArray) -> FloatArray:
    """Gap ratio R_k on z = -log(y* - s); +inf when s(1) >= y*. Plain R_k when v = inf."""
    k = delta.shape[1] + 1
    b = delta.shape[0]
    # e_i = (s(2) - s(i)) / d_t for i = 1..k+1: e_1 = -m, e_2..e_k = delta, e_{k+1} = 1
    e = np.concatenate([-margin[:, None], delta, np.ones((b, 1))], axis=1)
    finite = np.isfinite(v)
    vv = np.where(finite, v, 1.0)[:, None]
    with np.errstate(divide="ignore", invalid="ignore"):
        z_bounded = -np.log(vv + e)  # -log(y* - s_i) - log d_t
    z = np.where(finite[:, None], z_bounded, -e)  # gamma = inf: plain scores, affine
    gaps = z[:, :k] - z[:, 1 : k + 1]
    ranks = np.arange(1, k + 1, dtype=np.float64)
    d = ranks * gaps
    num = d[:, 0]
    den = d[:, 1:k].mean(axis=1)
    beyond = finite & (margin >= v)
    with np.errstate(divide="ignore", invalid="ignore"):
        r = np.where(den > 0, num / den, np.nan)
    r = np.where(beyond, np.inf, r)
    return r


def p_nominal(r: FloatArray, k: int = K) -> FloatArray:
    with np.errstate(over="ignore", invalid="ignore"):
        return np.exp(-(k - 1) * np.log1p(r / (k - 1)))


def matched_threshold(null: FloatArray, allowed: int) -> float:
    """Committed rule (step2_analysis.matched_threshold); NaN treated as -inf."""
    values = np.where(np.isnan(null), -np.inf, null)
    ordered = np.sort(values)
    candidates = np.unique(ordered)
    above = ordered.size - np.searchsorted(ordered, candidates, side="right")
    return float(candidates[np.argmax(above <= allowed)])


def conformal_threshold(null_stat: FloatArray, alpha: float = ALPHA) -> float:
    """Split-conformal: fire iff stat > t_hat, t_hat = m-th largest, m = floor(alpha (n+1))."""
    n = null_stat.size
    m = int(np.floor(alpha * (n + 1)))
    if m < 1:
        return np.inf
    return matched_threshold(null_stat, m - 1)


def profile_table(top: FloatArray, gammas: FloatArray = GAMMA_GRID) -> tuple[FloatArray, FloatArray, FloatArray]:
    """Per row and grid gamma: profile log-lik (B, G), statistic R (B, G), v_hat (B, G)."""
    delta, margin, valid = normalise(top)
    b = top.shape[0]
    prof = np.full((b, gammas.size), np.nan)
    stat = np.full((b, gammas.size), np.nan)
    vhat = np.full((b, gammas.size), np.nan)
    dv, mv = delta[valid], margin[valid]
    for g, gamma in enumerate(gammas):
        v, ll = fit_endpoint(dv, float(gamma))
        prof[valid, g] = ll
        vhat[valid, g] = v
        stat[valid, g] = statistic(dv, mv, v)
    return prof, stat, vhat


def pooled_gamma_index(prof: FloatArray, rows: NDArray[np.intp] | None = None) -> int:
    """Grid index maximising the summed profile log-likelihood over (valid) rows."""
    p = prof if rows is None else prof[rows]
    total = np.nansum(p, axis=0)
    return int(np.argmax(total))
