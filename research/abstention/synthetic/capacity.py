"""Capacity of the gap test under an exponential null tail (PROOFS.md, Proposition 4).

With ``n`` null items, one related item of hardness ``x`` and ``lambda = n x`` fixed, the
probability that the related item ranks first and the ``j = 1`` test fires at level
``alpha`` converges to

    pi_{k,alpha}(lambda) = E[ Q_k( lambda * exp(r_alpha * Vbar + sum_i Y_i / i) ) ],
    Vbar = (1 / (k - 1)) sum_{i=1}^{k-1} ((i + 1) / i) Y_i,   Y_i i.i.d. Exp(1),

where ``Q_k`` is the Gamma(k, 1) survival function. ``capacity_limit`` is the
``k -> infinity`` limit ``exp(-lambda / alpha)``; ``simulate_capacity`` is a brute-force
check that does not use the formula, and ``simulate_capacity_sampled`` repeats it with
exact order-statistic sampling for large ``n`` and for non-exponential null families.
"""

from __future__ import annotations

import numpy as np
from numpy.typing import ArrayLike, NDArray
from scipy import special

from research.abstention.stats import block_pvalue, block_statistic, critical_ratio
from research.abstention.synthetic.families import NullFamily
from research.abstention.synthetic.order_stats import exponential_top_order_statistics

FloatArray = NDArray[np.float64]


def _capacity_draws(
    lambdas: ArrayLike, k: int, alpha: float, rng: np.random.Generator, n_mc: int
) -> FloatArray:
    """``Q_k(lambda exp(r_alpha Vbar + sum Y_i / i))`` per lambda (rows) and draw (columns)."""
    lam = np.asarray(lambdas, dtype=np.float64)
    r_alpha = critical_ratio(alpha, k=k)
    ranks = np.arange(1, k, dtype=np.float64)
    y = rng.standard_exponential((n_mc, k - 1))
    v_bar = (y * (ranks + 1.0) / ranks).mean(axis=1)
    log_shift = r_alpha * v_bar + (y / ranks).sum(axis=1)
    arguments = lam[:, None] * np.exp(log_shift)[None, :]
    return np.asarray(special.gammaincc(k, arguments), dtype=np.float64)


def capacity_pi(
    lambdas: ArrayLike, k: int, alpha: float, rng: np.random.Generator, n_mc: int
) -> FloatArray:
    """Monte Carlo estimate of ``pi_{k,alpha}(lambda)`` for each lambda."""
    return np.asarray(_capacity_draws(lambdas, k, alpha, rng, n_mc).mean(axis=1), dtype=np.float64)


def capacity_pi_with_error(
    lambdas: ArrayLike, k: int, alpha: float, rng: np.random.Generator, n_mc: int
) -> tuple[FloatArray, FloatArray]:
    """``capacity_pi`` and its Monte Carlo standard error."""
    draws = _capacity_draws(lambdas, k, alpha, rng, n_mc)
    mean = np.asarray(draws.mean(axis=1), dtype=np.float64)
    error = np.asarray(draws.std(axis=1, ddof=1) / np.sqrt(n_mc), dtype=np.float64)
    return mean, error


def capacity_limit(lambdas: ArrayLike, alpha: float) -> FloatArray:
    """The ``k -> infinity`` limit ``exp(-lambda / alpha)``."""
    return np.asarray(np.exp(-np.asarray(lambdas, dtype=np.float64) / alpha), dtype=np.float64)


def simulate_capacity(
    rng: np.random.Generator, lam: float, k: int, alpha: float, n_nulls: int, trials: int
) -> float:
    """Brute force: Exp(1) nulls plus one item at ``log(n / lambda)``; fraction where the
    related item ranks first and the test fires."""
    related = np.log(n_nulls / lam)
    batch = max(1, 5_000_000 // n_nulls)
    hits = 0
    for start in range(0, trials, batch):
        rows = min(batch, trials - start)
        nulls = rng.standard_exponential((rows, n_nulls))
        scores = np.concatenate([nulls, np.full((rows, 1), related)], axis=1)
        p_value = block_pvalue(block_statistic(scores, k=k), k=k)
        on_top = nulls.max(axis=1) < related
        hits += int(np.count_nonzero(on_top & (p_value <= alpha)))
    return hits / trials


def simulate_capacity_sampled(
    rng: np.random.Generator,
    null: NullFamily,
    lam: float,
    k: int,
    alpha: float,
    n_nulls: int,
    trials: int,
) -> float:
    """As ``simulate_capacity``, for any null family and large ``n``, with exact sampling.

    The related item has hardness ``lam / n_nulls``, that is cumulative hazard
    ``log(n_nulls / lam)``, so its score is ``phi(log(n_nulls / lam))``.
    """
    null_hazards = exponential_top_order_statistics(rng, n_nulls, k, trials)
    nulls = np.asarray(null.phi(null_hazards), dtype=np.float64)
    related = float(null.phi(np.array([np.log(n_nulls / lam)]))[0])
    scores = np.concatenate([np.full((trials, 1), related), nulls], axis=1)
    p_value = block_pvalue(block_statistic(scores, k=k), k=k)
    on_top = nulls[:, 0] < related
    return float(np.count_nonzero(on_top & (p_value <= alpha)) / trials)
