"""Null score distributions for the synthetic study, parametrised by the hazard transform.

Each family is given by ``phi``, the map from cumulative hazard ``e = -log(1 - F(x))`` to
the score ``x`` (docs/research/PROOFS.md, Lemma 1), so ``phi(Exp(1))`` samples the
family and ``phi(E_(i))`` gives its order statistics. ``tail`` records the curvature that
Proposition 2 depends on:

- ``"ifr"``: log-concave survival on the whole support (phi concave), so the test is
  valid at every N;
- ``"exponential"``: the boundary case (phi affine), where the test is exact;
- ``"dfr"``: decreasing hazard in the tail (phi convex there), where the test over-fires.

Scores are only defined up to a positive affine map, which the statistic ignores. Where a
distribution has a finite right endpoint the scores are shifted so that the endpoint is 0,
which keeps the small top spacings accurate in floating point.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

import numpy as np
from numpy.typing import ArrayLike, NDArray
from scipy import special, stats

FloatArray = NDArray[np.float64]
Transform = Callable[[FloatArray], FloatArray]
Tail = Literal["ifr", "exponential", "dfr"]


@dataclass(frozen=True)
class NullFamily:
    """A continuous null distribution given through its hazard transform."""

    name: str
    tail: Tail
    phi: Transform
    cdf: Callable[[ArrayLike], FloatArray]


def _as_float(values: ArrayLike) -> FloatArray:
    return np.asarray(values, dtype=np.float64)


def _survival_probability(hazard: FloatArray) -> FloatArray:
    return np.exp(-hazard)


def _gaussian_phi(hazard: FloatArray) -> FloatArray:
    # isf(exp(-e)) = -ndtri(exp(-e)), computed without forming exp(-e).
    return _as_float(-special.ndtri_exp(-hazard))


def _logistic_phi(hazard: FloatArray) -> FloatArray:
    return _as_float(np.log(np.expm1(hazard)))


def _gumbel_max_phi(hazard: FloatArray) -> FloatArray:
    return _as_float(-np.log(-np.log1p(-np.exp(-hazard))))


def _weibull_phi(shape: float) -> Transform:
    return lambda hazard: _as_float(hazard ** (1.0 / shape))


def _scipy_isf_phi(distribution: stats.rv_continuous, *args: float) -> Transform:
    return lambda hazard: _as_float(distribution.isf(_survival_probability(hazard), *args))


def _complement_ppf_phi(distribution: stats.rv_continuous, *args: float) -> Transform:
    """Score ``-Y`` where ``Y`` is the distance to the right endpoint, with law ``dist``."""
    return lambda hazard: _as_float(-distribution.ppf(_survival_probability(hazard), *args))


def _complement_cdf(
    distribution: stats.rv_continuous, *args: float
) -> Callable[[ArrayLike], FloatArray]:
    return lambda x: _as_float(distribution.sf(-_as_float(x), *args))


def _cosine_family(dimension: int) -> NullFamily:
    # Cosine with a uniform direction in R^d: (1 + t) / 2 ~ Beta(a, a), a = (d - 1) / 2.
    # Score -2Y with Y = (1 - t) / 2 ~ Beta(a, a): t shifted by -1, same spacings.
    a = (dimension - 1) / 2.0
    return NullFamily(
        name=f"cosine_d{dimension}",
        tail="ifr",
        phi=lambda hazard: _as_float(-2.0 * stats.beta.ppf(_survival_probability(hazard), a, a)),
        cdf=lambda x: _as_float(stats.beta.sf(-_as_float(x) / 2.0, a, a)),
    )


def _hyperexponential_phi(hazard: FloatArray) -> FloatArray:
    # Survival 0.5 e^{-x} + 0.5 e^{-x/3}: a mixture of exponentials (decreasing hazard).
    low = np.zeros_like(hazard)
    high = 3.0 * hazard + 10.0
    for _ in range(200):
        middle = 0.5 * (low + high)
        survival = 0.5 * np.exp(-middle) + 0.5 * np.exp(-middle / 3.0)
        too_low = -np.log(survival) < hazard
        low = np.where(too_low, middle, low)
        high = np.where(too_low, high, middle)
    return _as_float(0.5 * (low + high))


def _hyperexponential_cdf(x: ArrayLike) -> FloatArray:
    values = np.maximum(_as_float(x), 0.0)
    return _as_float(1.0 - 0.5 * np.exp(-values) - 0.5 * np.exp(-values / 3.0))


def _build_families() -> dict[str, NullFamily]:
    families = [
        NullFamily("exponential", "exponential", lambda e: _as_float(e), stats.expon.cdf),
        NullFamily("gaussian", "ifr", _gaussian_phi, stats.norm.cdf),
        NullFamily("logistic", "ifr", _logistic_phi, stats.logistic.cdf),
        NullFamily("gumbel_max", "ifr", _gumbel_max_phi, stats.gumbel_r.cdf),
        NullFamily("gumbel_min", "ifr", lambda e: _as_float(np.log(e)), stats.gumbel_l.cdf),
        NullFamily(
            "uniform",
            "ifr",
            lambda e: _as_float(-np.exp(-e)),
            lambda x: _as_float(np.clip(_as_float(x) + 1.0, 0.0, 1.0)),
        ),
        NullFamily(
            "weibull_1.05", "ifr", _weibull_phi(1.05), lambda x: stats.weibull_min.cdf(x, 1.05)
        ),
        NullFamily(
            "weibull_1.5", "ifr", _weibull_phi(1.5), lambda x: stats.weibull_min.cdf(x, 1.5)
        ),
        NullFamily("weibull_3", "ifr", _weibull_phi(3.0), lambda x: stats.weibull_min.cdf(x, 3.0)),
        NullFamily(
            "gamma_2", "ifr", _scipy_isf_phi(stats.gamma, 2.0), lambda x: stats.gamma.cdf(x, 2.0)
        ),
        NullFamily(
            "beta_2_2",
            "ifr",
            _complement_ppf_phi(stats.beta, 2.0, 2.0),
            _complement_cdf(stats.beta, 2.0, 2.0),
        ),
        NullFamily(
            "beta_1_5",
            "ifr",
            _complement_ppf_phi(stats.beta, 5.0, 1.0),
            _complement_cdf(stats.beta, 5.0, 1.0),
        ),
        NullFamily(
            "beta_5_1",
            "ifr",
            _complement_ppf_phi(stats.beta, 1.0, 5.0),
            _complement_cdf(stats.beta, 1.0, 5.0),
        ),
        _cosine_family(16),
        _cosine_family(64),
        _cosine_family(384),
        NullFamily(
            "weibull_0.7", "dfr", _weibull_phi(0.7), lambda x: stats.weibull_min.cdf(x, 0.7)
        ),
        NullFamily(
            "pareto_3",
            "dfr",
            lambda e: _as_float(np.exp(e / 3.0)),
            lambda x: stats.pareto.cdf(x, 3.0),
        ),
        NullFamily(
            "student_t3", "dfr", _scipy_isf_phi(stats.t, 3.0), lambda x: stats.t.cdf(x, 3.0)
        ),
        NullFamily(
            "lognormal_1",
            "dfr",
            lambda e: _as_float(np.exp(-special.ndtri_exp(-e))),
            lambda x: stats.lognorm.cdf(x, 1.0),
        ),
        NullFamily("hyperexponential", "dfr", _hyperexponential_phi, _hyperexponential_cdf),
    ]
    return {item.name: item for item in families}


FAMILIES: dict[str, NullFamily] = _build_families()


def family(name: str) -> NullFamily:
    """Look up a null family by name."""
    if name not in FAMILIES:
        raise KeyError(f"unknown null family {name!r}; known: {sorted(FAMILIES)}")
    return FAMILIES[name]
