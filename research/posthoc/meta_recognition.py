"""Meta-recognition (Scheirer, Rocha, Micheals and Boult, TPAMI 33(8), 2011) on top-21 scores.

Post hoc: written after the held-out outputs of Amendment 2 existed; not part of the frozen
code. ``docs/research/PROPOSAL.md`` 7.5 names the baseline as "Weibull fit to ranks
:math:`2..k+1`, same :math:`k`" and fixes nothing else, so the remaining choices follow the
paper's Algorithm 1 and its reference implementation libMR, both read on 2026-12-07:

- Algorithm 1: "Sort and retain the n largest scores", "Fit a GEV or Weibull distribution W
  to s2, ..., sn, skipping the hypothesized outlier", and reject the null when the fitted
  distribution puts ``s1`` beyond the level ``delta``. Here ``n = k + 1 = 21``.
- libMR (``MetaRecognition.cpp``, ``FitHigh``): the fitted scores are shifted so that their
  minimum equals ``translate_amount`` (default 1), a two-parameter Weibull (scale, shape) is
  fitted by maximum likelihood, and ``W(x) = 1 - exp(-((x + translate_amount -
  small_score) / scale) ** shape)``.

The statistic kept per memory is ``z = ((s1 + 1 - s21) / scale) ** shape``, so that
``W(s1) = 1 - exp(-z)``; it rises with ``W(s1)`` and does not round to 1. The shift by a
fixed amount makes the statistic depend on the score scale (not on its location).
"""

from __future__ import annotations

import math

import numpy as np
from numpy.typing import ArrayLike, NDArray

TRANSLATE_AMOUNT = 1.0  # libMR's default ``translate_amount``
TAIL = 21  # n = k + 1 with k = 20, the depth the held-out run stored
SHAPE_BRACKET = (1e-6, 1e12)
BISECTIONS = 120

FloatArray = NDArray[np.float64]


def _likelihood_score(log_x: FloatArray, shape: FloatArray) -> FloatArray:
    """The profile likelihood equation in the shape ``c``; it increases with ``c``.

    ``sum(x^c ln x) / sum(x^c) - 1/c - mean(ln x)``, with ``x^c`` scaled by its row maximum.
    """
    scaled = np.exp(shape[:, None] * (log_x - log_x.max(axis=1, keepdims=True)))
    weighted = (scaled * log_x).sum(axis=1) / scaled.sum(axis=1)
    return np.asarray(weighted - 1.0 / shape - log_x.mean(axis=1), dtype=np.float64)


def weibull_mle(sample: ArrayLike) -> tuple[FloatArray, FloatArray]:
    """Maximum-likelihood ``(scale, shape)`` of a two-parameter Weibull, one fit per row.

    Rows must be positive. A row with no spread has no finite fit: both values are NaN.
    """
    x = np.asarray(sample, dtype=np.float64)
    if x.ndim != 2 or x.shape[1] < 2 or np.any(x <= 0) or not np.all(np.isfinite(x)):
        raise ValueError("need rows of at least two positive, finite values")
    log_x = np.log(x)
    spread = log_x.max(axis=1) > log_x.min(axis=1)
    low = np.full(x.shape[0], math.log(SHAPE_BRACKET[0]))
    high = np.full(x.shape[0], math.log(SHAPE_BRACKET[1]))
    for _ in range(BISECTIONS):
        middle = (low + high) / 2
        positive = _likelihood_score(log_x, np.exp(middle)) > 0
        low, high = np.where(positive, low, middle), np.where(positive, middle, high)
    shape = np.exp((low + high) / 2)
    peak = log_x.max(axis=1)
    mean_power = np.exp(shape[:, None] * (log_x - peak[:, None])).mean(axis=1)
    scale = np.exp(peak + np.log(mean_power) / shape)
    return (
        np.asarray(np.where(spread, scale, np.nan), dtype=np.float64),
        np.asarray(np.where(spread, shape, np.nan), dtype=np.float64),
    )


def statistic(top: ArrayLike) -> FloatArray:
    """``z = ((s1 + 1 - s21) / scale) ** shape`` per row of decreasing top-21 scores.

    The Weibull is fitted to ranks 2..21 shifted so that rank 21 becomes 1. NaN where those
    ranks are all equal (no fit); such a memory never fires.
    """
    scores = np.asarray(top, dtype=np.float64)
    if scores.ndim != 2 or scores.shape[1] != TAIL:
        raise ValueError(f"need rows of {TAIL} scores, got shape {scores.shape}")
    if np.any(np.diff(scores, axis=1) > 0):
        raise ValueError("each row's scores must be in decreasing order")
    shift = TRANSLATE_AMOUNT - scores[:, TAIL - 1]
    scale, shape = weibull_mle(scores[:, 1:] + shift[:, None])
    with np.errstate(over="ignore", invalid="ignore"):
        z = np.exp(shape * (np.log(scores[:, 0] + shift) - np.log(scale)))
    return np.asarray(z, dtype=np.float64)


def fires(z: ArrayLike, alpha: float) -> NDArray[np.bool_]:
    """Whether ``W(s1) > delta`` with ``delta = 1 - alpha``: ``z > -log(alpha)``."""
    if not 0.0 < alpha < 1.0:
        raise ValueError(f"alpha must lie in (0, 1), got {alpha}")
    values = np.asarray(z, dtype=np.float64)
    return np.asarray(np.nan_to_num(values, nan=-math.inf) > -math.log(alpha), dtype=np.bool_)
