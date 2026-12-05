"""Samplers for the largest order statistics of i.i.d. scores.

``exponential_top_order_statistics`` draws the ``m`` largest of ``n`` i.i.d. Exp(1)
variables exactly, at a cost independent of ``n``:

    E_(m) = -log U_(m),  U_(m) ~ Beta(m, n - m + 1)   (the m-th smallest uniform)
    E_(i) = E_(m) + sum_{l=i}^{m-1} W_l / l,          W_l i.i.d. Exp(1)

which is Renyi's representation (docs/research/PROOFS.md, Lemma 2). Combined with the
hazard transform X = phi(E) (Lemma 1) it gives the top order statistics of any
continuous distribution. ``brute_force_top`` is the independent reference used to
validate it.
"""

from __future__ import annotations

from collections.abc import Callable

import numpy as np
from numpy.typing import NDArray

FloatArray = NDArray[np.float64]
Sampler = Callable[[np.random.Generator, tuple[int, int]], FloatArray]

_BRUTE_FORCE_BATCH_ELEMENTS = 20_000_000


def exponential_top_order_statistics(
    rng: np.random.Generator, n: int, m: int, size: int
) -> FloatArray:
    """The ``m`` largest of ``n`` i.i.d. Exp(1), shape ``(size, m)``, decreasing."""
    if not 1 <= m <= n:
        raise ValueError(f"need 1 <= m <= n, got m={m}, n={n}")
    smallest_uniform = rng.beta(m, n - m + 1, size=size)
    lowest = -np.log(smallest_uniform)
    if m == 1:
        return lowest[:, None]
    ranks = np.arange(1, m, dtype=np.float64)
    increments = rng.standard_exponential((size, m - 1)) / ranks
    # E_(i) - E_(m) = sum_{l=i}^{m-1} W_l / l: reverse cumulative sum over l.
    above_lowest = np.cumsum(increments[:, ::-1], axis=1)[:, ::-1]
    return np.concatenate([lowest[:, None] + above_lowest, lowest[:, None]], axis=1)


def brute_force_top(
    rng: np.random.Generator, sampler: Sampler, n: int, m: int, size: int
) -> FloatArray:
    """The ``m`` largest of ``n`` draws from ``sampler``, by sampling all ``n``."""
    if not 1 <= m <= n:
        raise ValueError(f"need 1 <= m <= n, got m={m}, n={n}")
    rows_per_batch = max(1, _BRUTE_FORCE_BATCH_ELEMENTS // n)
    chunks = []
    for start in range(0, size, rows_per_batch):
        rows = min(rows_per_batch, size - start)
        draws = sampler(rng, (rows, n))
        top = np.partition(draws, n - m, axis=1)[:, n - m :]
        chunks.append(np.flip(np.sort(top, axis=1), axis=1))
    return np.concatenate(chunks, axis=0)


def exponential_top_order_statistics_varying(
    rng: np.random.Generator, counts: NDArray[np.int64], m: int
) -> FloatArray:
    """Row ``r`` holds the ``m`` largest of ``counts[r]`` i.i.d. Exp(1), decreasing.

    Rows with ``counts[r] < m`` hold all of their draws followed by ``-inf`` padding, so
    samples of different sizes can be merged by sorting.
    """
    sizes = np.asarray(counts, dtype=np.int64)
    if np.any(sizes < 0):
        raise ValueError("counts must be non-negative")
    if m < 1:
        raise ValueError(f"m must be positive, got {m}")
    top = np.full((sizes.size, m), -np.inf)
    large = sizes >= m
    if np.any(large):
        smallest_uniform = rng.beta(m, sizes[large] - m + 1)
        lowest = -np.log(smallest_uniform)
        ranks = np.arange(1, m, dtype=np.float64)
        increments = rng.standard_exponential((lowest.size, m - 1)) / ranks
        above_lowest = np.cumsum(increments[:, ::-1], axis=1)[:, ::-1]
        top[large, : m - 1] = lowest[:, None] + above_lowest
        top[large, m - 1] = lowest
    small = ~large
    if np.any(small):
        draws = rng.standard_exponential((int(small.sum()), m))
        present = np.arange(m)[None, :] < sizes[small][:, None]
        top[small] = -np.sort(-np.where(present, draws, -np.inf), axis=1)
    return top
