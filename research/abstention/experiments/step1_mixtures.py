"""Step 1 mixture experiments: where Proposition 2 stops holding (PROOFS.md, Section 4.2).

- ``mixture_cell``: i.i.d. scores from ``(1 - eps) N(0, 1) + eps N(mean, sd^2)``. Both
  components are log-concave, the mixture need not be. Each row carries the theoretical
  bound of Proposition 2(3) with ``u = u*``, so the run checks the bound as well as the
  nominal level.
- ``cluster_cell``: exactly ``cluster_size`` items from ``N(mean, 1)``, the rest from
  ``N(0, 1)``. The items are not identically distributed, so no proposition applies; this
  is the synthetic analogue of one on-topic session that does not answer the query.

Only the pre-registered statistic (``j = 1``) is run here.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import numpy as np
from scipy import stats

from research.abstention.experiments.common import cell_rng, rate_summary
from research.abstention.experiments.step1_null import ALPHAS, K_VALUES, KEPT_SCORES
from research.abstention.stats import block_pvalue, block_statistic
from research.abstention.synthetic.mixtures import GaussianMixture
from research.abstention.synthetic.samplers import cluster_top, mixture_top

Row = dict[str, Any]
ExtraColumns = Callable[[float, int], Row]

LOCATION_MEANS = (0.5, 1.0, 1.5, 2.0, 2.5, 3.0, 4.0, 5.0, 6.0)
LOCATION_EPS = (1e-4, 1e-3, 1e-2, 0.05, 0.2, 0.5)
SCALE_SDS = (1.5, 2.0, 3.0)
SCALE_EPS = (1e-3, 1e-2, 0.1, 0.5)
MIXTURE_SIZES = (21, 100, 1_000, 10_000, 100_000, 1_000_000)
CLUSTER_SIZES = (1, 2, 5, 10, 20, 50)
CLUSTER_MEANS = (1.0, 2.0, 3.0, 4.0, 5.0)
CLUSTER_MEMORY_SIZES = (500, 5_000, 50_000)


def mixture_grid() -> list[GaussianMixture]:
    """Location mixtures (unit variance) and scale mixtures (mean 0)."""
    location = [GaussianMixture(eps=e, mean=m) for m in LOCATION_MEANS for e in LOCATION_EPS]
    scale = [GaussianMixture(eps=e, mean=0.0, sd=s) for s in SCALE_SDS for e in SCALE_EPS]
    return location + scale


def mixture_theory(mixture: GaussianMixture) -> Row:
    """``u*`` and the tail mass above it; ``u* = -inf`` means IFR on the whole line."""
    u_star = mixture.last_decreasing_hazard()
    globally_ifr = u_star == float("-inf")
    survival = 0.0 if globally_ifr else float(mixture.survival(np.array([u_star]))[0])
    return {"u_star": u_star, "globally_ifr": globally_ifr, "u_star_survival": survival}


def _bound(alpha: float, n: int, k: int, survival_at_u_star: float, globally_ifr: bool) -> float:
    if globally_ifr:
        return alpha
    outside = float(stats.binom.cdf(k, n, survival_at_u_star))
    return alpha + (1.0 - alpha) * outside


def _rows_for_top(top: np.ndarray, base: Row, extra: ExtraColumns | None = None) -> list[Row]:
    rows: list[Row] = []
    for k in K_VALUES:
        if k + 1 > top.shape[1]:
            continue
        p_value = block_pvalue(block_statistic(top[:, : k + 1], k=k), k=k)
        for alpha in ALPHAS:
            rejected = np.nan_to_num(p_value, nan=1.0) <= alpha
            added = extra(alpha, k) if extra is not None else {}
            summary = rate_summary(rejected, alpha)
            rows.append({**base, "k": k, "j": 1, "alpha": alpha, **added, **summary})
    return rows


def mixture_cell(mixture: GaussianMixture, n: int, trials: int) -> list[Row]:
    """Rates and the Proposition 2(3) bound for one mixture and memory size."""
    theory = mixture_theory(mixture)
    rng = cell_rng("mixture", mixture.eps, mixture.mean, mixture.sd, n)
    top = mixture_top(rng, mixture, n, min(n, KEPT_SCORES), trials)
    base: Row = {"eps": mixture.eps, "mean": mixture.mean, "sd": mixture.sd, "n": n, **theory}

    def bound_column(alpha: float, k: int) -> Row:
        survival = theory["u_star_survival"]
        return {"bound": _bound(alpha, n, k, survival, theory["globally_ifr"])}

    return _rows_for_top(top, base, bound_column)


def cluster_cell(cluster_size: int, mean: float, n: int, trials: int) -> list[Row]:
    """Firing rates when exactly ``cluster_size`` items come from ``N(mean, 1)``."""
    rng = cell_rng("cluster", cluster_size, mean, n)
    top = cluster_top(rng, n, cluster_size, mean, min(n, KEPT_SCORES), trials)
    base: Row = {"cluster_size": cluster_size, "mean": mean, "n": n}
    return _rows_for_top(top, base)
