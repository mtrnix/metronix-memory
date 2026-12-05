"""Exact samplers for the top scores of the synthetic null scenarios of Step 1.

Every sampler returns the ``m`` largest scores of a memory of ``n`` items, decreasing,
without drawing the other ``n - m``. Components are sampled separately (their sizes are
binomial or fixed) with the exponential order-statistic sampler and the hazard transform
of Lemma 1, then merged.

- ``family_top``: i.i.d. scores from one null family; also returns the cumulative
  hazards, which the pathwise check of Proposition 2(1) needs.
- ``mixture_top``: i.i.d. scores from ``(1 - eps) N(0, 1) + eps N(mean, sd^2)``.
- ``cluster_top``: exactly ``cluster_size`` items from ``N(mean, 1)``, the rest from
  ``N(0, 1)``. Not i.i.d., so no proposition applies (PROOFS.md, Section 4.2).
- ``gapped_top``: half the mass in a tail above 0 (exponential or half-normal), half in a
  body ``U(-101, -100)``. ``H`` is affine or convex above ``u = 0`` and the body is far
  below, which makes the unconditional bound of Proposition 2(3) nearly tight.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

import numpy as np
from numpy.typing import NDArray
from scipy import special

from research.abstention.synthetic.families import NullFamily
from research.abstention.synthetic.mixtures import GaussianMixture
from research.abstention.synthetic.order_stats import (
    exponential_top_order_statistics,
    exponential_top_order_statistics_varying,
)

FloatArray = NDArray[np.float64]
IntArray = NDArray[np.int64]
GappedTail = Literal["exponential", "halfnormal"]
Transform = Callable[[FloatArray], FloatArray]

BODY_TOP = -100.0
_LOG_TWO = float(np.log(2.0))


@dataclass(frozen=True)
class TopSample:
    """Top scores and the cumulative hazards ``E = H(X)`` they were made from."""

    scores: FloatArray
    hazards: FloatArray


def family_top(rng: np.random.Generator, null: NullFamily, n: int, m: int, size: int) -> TopSample:
    """The ``m`` largest of ``n`` i.i.d. scores from ``null``."""
    hazards = exponential_top_order_statistics(rng, n, m, size)
    return TopSample(scores=np.asarray(null.phi(hazards), dtype=np.float64), hazards=hazards)


def _apply_finite(values: FloatArray, transform: Transform) -> FloatArray:
    """Apply ``transform`` to the finite entries, keep ``-inf`` padding."""
    finite = np.isfinite(values)
    safe = np.where(finite, values, 1.0)
    mapped = np.asarray(transform(safe), dtype=np.float64)
    return np.where(finite, mapped, -np.inf)


def _gaussian_from_hazard(hazards: FloatArray) -> FloatArray:
    return np.asarray(-special.ndtri_exp(-hazards), dtype=np.float64)


def _halfnormal_from_hazard(hazards: FloatArray) -> FloatArray:
    # P(|Z| > x) = 2 P(Z > x) = exp(-e)  =>  x = -ndtri(exp(-e) / 2).
    return np.asarray(-special.ndtri_exp(-hazards - _LOG_TWO), dtype=np.float64)


def _gaussian_component(
    rng: np.random.Generator, counts: IntArray, m: int, mean: float, sd: float
) -> FloatArray:
    hazards = exponential_top_order_statistics_varying(rng, counts, m)
    return mean + sd * _apply_finite(hazards, _gaussian_from_hazard)


def _merge_top(blocks: list[FloatArray], m: int) -> FloatArray:
    merged = np.concatenate(blocks, axis=1)
    return np.asarray(-np.sort(-merged, axis=1)[:, :m], dtype=np.float64)


def mixture_top(
    rng: np.random.Generator, mixture: GaussianMixture, n: int, m: int, size: int
) -> FloatArray:
    """The ``m`` largest of ``n`` i.i.d. scores from ``mixture``."""
    if not 1 <= m <= n:
        raise ValueError(f"need 1 <= m <= n, got m={m}, n={n}")
    high_counts = rng.binomial(n, mixture.eps, size=size).astype(np.int64)
    bulk = _gaussian_component(rng, n - high_counts, m, 0.0, 1.0)
    high = _gaussian_component(rng, high_counts, m, mixture.mean, mixture.sd)
    return _merge_top([bulk, high], m)


def cluster_top(
    rng: np.random.Generator, n: int, cluster_size: int, mean: float, m: int, size: int
) -> FloatArray:
    """The ``m`` largest scores when exactly ``cluster_size`` items come from N(mean, 1)."""
    if not 0 <= cluster_size <= n:
        raise ValueError(f"need 0 <= cluster_size <= n, got {cluster_size} and {n}")
    if not 1 <= m <= n:
        raise ValueError(f"need 1 <= m <= n, got m={m}, n={n}")
    bulk_counts = np.full(size, n - cluster_size, dtype=np.int64)
    cluster_counts = np.full(size, cluster_size, dtype=np.int64)
    bulk = _gaussian_component(rng, bulk_counts, m, 0.0, 1.0)
    cluster = _gaussian_component(rng, cluster_counts, m, mean, 1.0)
    return _merge_top([bulk, cluster], m)


def gapped_top(
    rng: np.random.Generator, tail: GappedTail, n: int, m: int, size: int
) -> tuple[FloatArray, IntArray]:
    """Top ``m`` scores and the number of items in the tail (above 0) for each row."""
    transforms: dict[str, Transform] = {
        "exponential": lambda e: e,
        "halfnormal": _halfnormal_from_hazard,
    }
    if tail not in transforms:
        raise ValueError(f"unknown tail {tail!r}; expected one of {sorted(transforms)}")
    if not 1 <= m <= n:
        raise ValueError(f"need 1 <= m <= n, got m={m}, n={n}")
    tail_counts = rng.binomial(n, 0.5, size=size).astype(np.int64)
    tail_hazards = exponential_top_order_statistics_varying(rng, tail_counts, m)
    body_hazards = exponential_top_order_statistics_varying(rng, n - tail_counts, m)
    tail_scores = _apply_finite(tail_hazards, transforms[tail])
    body_scores = _apply_finite(body_hazards, lambda e: BODY_TOP - np.exp(-e))
    return _merge_top([tail_scores, body_scores], m), tail_counts
