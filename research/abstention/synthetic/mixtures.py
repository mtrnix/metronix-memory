"""Two-component Gaussian mixtures as null score distributions (PROOFS.md, Section 4.2).

``(1 - eps) N(0, 1) + eps N(mean, sd^2)`` models a memory whose items split into a bulk and
a smaller group that is, on average, more similar to the query (``mean > 0``) or more
variable (``sd > 1``). Both components have log-concave densities, but the mixture can
have a decreasing hazard in the band where the top scores switch component:

    h' = w h0' + (1 - w) h1' - w (1 - w) (h0 - h1)^2,   w = (1 - eps) S0 / S.

``last_decreasing_hazard`` returns ``u*``, the last point where ``h' < 0``; above it the
cumulative hazard is convex, and Proposition 2(3) bounds the false-retrieval rate by

    alpha + (1 - alpha) P(Bin(N, S(u*)) <= k).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import ArrayLike, NDArray
from scipy import special, stats

FloatArray = NDArray[np.float64]

_BISECTION_STEPS = 200
_GRID_POINTS = 200_001


def _as_float(values: ArrayLike) -> FloatArray:
    return np.asarray(values, dtype=np.float64)


def _std_normal_hazard(z: FloatArray) -> FloatArray:
    return _as_float(np.exp(stats.norm.logpdf(z) - stats.norm.logsf(z)))


@dataclass(frozen=True)
class GaussianMixture:
    """``(1 - eps) N(0, 1) + eps N(mean, sd^2)``."""

    eps: float
    mean: float
    sd: float = 1.0

    def __post_init__(self) -> None:
        if not 0.0 < self.eps < 1.0:
            raise ValueError(f"eps must lie in (0, 1), got {self.eps}")
        if self.sd <= 0.0:
            raise ValueError(f"sd must be positive, got {self.sd}")

    def _log_component_survival(self, x: FloatArray) -> tuple[FloatArray, FloatArray]:
        log_s0 = np.log1p(-self.eps) + stats.norm.logsf(x)
        log_s1 = np.log(self.eps) + stats.norm.logsf((x - self.mean) / self.sd)
        return _as_float(log_s0), _as_float(log_s1)

    def log_survival(self, x: ArrayLike) -> FloatArray:
        log_s0, log_s1 = self._log_component_survival(_as_float(x))
        return _as_float(np.logaddexp(log_s0, log_s1))

    def survival(self, x: ArrayLike) -> FloatArray:
        return _as_float(np.exp(self.log_survival(x)))

    def cumulative_hazard(self, x: ArrayLike) -> FloatArray:
        return _as_float(-self.log_survival(x))

    def component_weight(self, x: ArrayLike) -> FloatArray:
        """``w(x)``: probability that an item scoring above ``x`` is from the bulk."""
        log_s0, log_s1 = self._log_component_survival(_as_float(x))
        return _as_float(special.expit(log_s0 - log_s1))

    def _component_hazards(self, x: FloatArray) -> tuple[FloatArray, ...]:
        z1 = (x - self.mean) / self.sd
        h0 = _std_normal_hazard(x)
        h1 = _std_normal_hazard(z1) / self.sd
        dh0 = h0 * (h0 - x)
        dh1 = _std_normal_hazard(z1) * (_std_normal_hazard(z1) - z1) / self.sd**2
        return h0, h1, dh0, dh1

    def hazard(self, x: ArrayLike) -> FloatArray:
        values = _as_float(x)
        w = self.component_weight(values)
        h0, h1, _, _ = self._component_hazards(values)
        return _as_float(w * h0 + (1.0 - w) * h1)

    def hazard_derivative(self, x: ArrayLike) -> FloatArray:
        """``h'`` from the mixture identity of PROOFS.md, Section 4.2."""
        values = _as_float(x)
        w = self.component_weight(values)
        h0, h1, dh0, dh1 = self._component_hazards(values)
        return _as_float(w * dh0 + (1.0 - w) * dh1 - w * (1.0 - w) * (h0 - h1) ** 2)

    def _bracket(self) -> tuple[float, float]:
        return -40.0, max(40.0, self.mean + 40.0 * self.sd)

    def phi(self, hazard: ArrayLike) -> FloatArray:
        """Inverse of the cumulative hazard, by vectorised bisection."""
        target = _as_float(hazard)
        lower, upper = self._bracket()
        low = np.full_like(target, lower)
        high = np.full_like(target, upper)
        for _ in range(_BISECTION_STEPS):
            middle = 0.5 * (low + high)
            below = self.cumulative_hazard(middle) < target
            low = np.where(below, middle, low)
            high = np.where(below, high, middle)
        return _as_float(0.5 * (low + high))

    def last_decreasing_hazard(self) -> float:
        """``u*``: the largest grid point with ``h' < 0``, or ``-inf`` if there is none."""
        lower, upper = self._bracket()
        grid = np.linspace(lower / 4.0, upper / 4.0 + 10.0, _GRID_POINTS)
        decreasing = np.flatnonzero(self.hazard_derivative(grid) < 0.0)
        if decreasing.size == 0:
            return float("-inf")
        return (
            float(grid[decreasing[-1] + 1]) if decreasing[-1] + 1 < grid.size else float(grid[-1])
        )

    def validity_bound(self, alpha: float, n_items: int, k: int) -> float:
        """Proposition 2(3) with ``u = u*``: ``alpha + (1 - alpha) P(Bin(N, S(u*)) <= k)``."""
        u_star = self.last_decreasing_hazard()
        if u_star == float("-inf"):
            return alpha
        tail_probability = float(self.survival(np.array([u_star]))[0])
        outside = float(stats.binom.cdf(k, n_items, tail_probability))
        return alpha + (1.0 - alpha) * outside
