"""Affine-invariant (marginal) likelihood of the pooled tail exponent, and the exact
conditional p-value of the top gap under the bounded power-tail model.

Normalised data per row (k = 20): w_i = (s(i) - s(k+1)) / (s(2) - s(k+1)), i = 3..k
(k - 2 values in [0, 1]); m = (s(1) - s(2)) / (s(2) - s(k+1)).
u = (s(2) - s(k+1)) / (y* - s(k+1)) in (0, 1) is the unknown, integrated out.

  log f(w; gamma) = log k! + (k-1) log gamma
                    + log int_0^1 u^(k-2) (1-u)^(2 gamma - 1) prod_i (1 - u w_i)^(gamma-1) du
  gamma = inf:     log k! + log (k-2)! - (k-1) log(2 + sum_i w_i)
  p_gamma(m | w) = E[ ((1 - (1+m) u)_+ / (1 - u))^gamma | w ],  u ~ pi_gamma(u | w)
                   -> (1 + R_k/(k-1))^-(k-1) as gamma -> inf (the plain gap test).
"""
from __future__ import annotations
import numpy as np
from scipy.special import gammaln, logsumexp

K = 20
LOGX = np.linspace(-25.0, 10.0, 701)          # u = x / (1 + x)
_X = np.exp(LOGX)
U = _X / (1.0 + _X)
LOG_U = np.log(U)
LOG_1MU = -np.log1p(_X)                        # log(1 - u), accurate near u -> 1
STEP = LOGX[1] - LOGX[0]


def invariants(top: np.ndarray, k: int = K) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    t = top[:, k]
    d = top[:, 1] - t
    valid = d > 0
    safe = np.where(valid, d, 1.0)
    w = (top[:, 2:k] - t[:, None]) / safe[:, None]
    m = (top[:, 0] - top[:, 1]) / safe
    return w, m, valid


def shape_sum(w: np.ndarray) -> np.ndarray:
    """A(u) = sum_i log(1 - u w_i) on the u grid, shape (B, grid). Independent of gamma."""
    out = np.zeros((w.shape[0], U.size))
    for j in range(w.shape[1]):
        out += np.log1p(-U[None, :] * w[:, j : j + 1])
    return out


def log_integrand(a: np.ndarray, gamma: float, k: int = K) -> np.ndarray:
    """log of u^(k-2)(1-u)^(2g-1) prod(1-u w)^(g-1), times du = u (1-u) dlogx."""
    return (k - 1) * LOG_U[None, :] + 2.0 * gamma * LOG_1MU[None, :] + (gamma - 1.0) * a


def marginal_loglik(a: np.ndarray, w: np.ndarray, gamma: float, k: int = K) -> np.ndarray:
    if np.isinf(gamma):
        return gammaln(k + 1) + gammaln(k - 1) - (k - 1) * np.log(2.0 + w.sum(axis=1))
    li = log_integrand(a, gamma, k)
    return gammaln(k + 1) + (k - 1) * np.log(gamma) + logsumexp(li, axis=1) + np.log(STEP)


def conditional_p(a: np.ndarray, w: np.ndarray, m: np.ndarray, gamma: float, k: int = K) -> np.ndarray:
    if np.isinf(gamma):  # plain gap test: R/(k-1) = m / (2 + sum w)
        return np.exp(-(k - 1) * np.log1p(m / (2.0 + w.sum(axis=1))))
    li = log_integrand(a, gamma, k)
    arg = 1.0 - (1.0 + m[:, None]) * U[None, :]
    with np.errstate(divide="ignore", invalid="ignore"):
        lsurv = np.where(arg > 0, gamma * (np.log(np.where(arg > 0, arg, 1.0)) - LOG_1MU[None, :]), -np.inf)
    return np.exp(logsumexp(li + lsurv, axis=1) - logsumexp(li, axis=1))
