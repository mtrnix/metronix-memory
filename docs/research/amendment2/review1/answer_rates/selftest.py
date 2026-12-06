"""Self-test of the growth sampler in ar_common.py on synthetic data (no development rows).

Checks that `grow` (top order statistics drawn through uniform spacings) gives the same
distribution of the merged top-21 as brute force (draw the Binomial count, draw that many
iid exceedances, merge, sort), for the GPD, exponential and empirical tail models, and
that the evidence flag survives exactly when the own top item stays above every addition.

Run from the repository root: .venv/bin/python -I docs/research/amendment2/review1/answer_rates/selftest.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
from scipy import stats

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ar_common as A  # noqa: E402

SEED = 7
REPS = 20_000


def brute(own: np.ndarray, model: A.TailModel, n_added: int, rng: np.random.Generator) -> np.ndarray:
    out = np.empty((REPS, A.TOP))
    for r in range(REPS):
        n = rng.binomial(n_added, model.rate[0])
        u = rng.random(n)
        values = A.exceedance_values(model, np.zeros(1, dtype=np.int64), u[None, :])[0] if n else np.empty(0)
        out[r] = -np.sort(-np.concatenate([own, values]))[: A.TOP]
    return out


def main() -> None:
    rng = np.random.default_rng(SEED)
    own = np.sort(rng.normal(0.50, 0.03, A.TOP))[::-1]
    own[0] = 0.62  # a high own top item (an "evidence" item)
    cutoff = 0.52
    exceed = np.sort(rng.exponential(0.02, 40))[::-1]
    padded = np.full((1, 40), np.nan)
    padded[0] = exceed
    print(f"seed {SEED}, reps {REPS}")
    worst = 0.0
    for kind, xi, sigma in (("gpd", -0.10, 0.02), ("exp", 0.0, 0.02), ("emp", np.nan, np.nan), ("gpd", 0.15, 0.015)):
        model = A.TailModel(kind, xi, np.array([sigma]), np.array([cutoff]), np.array([0.004]),
                            padded, np.array([40]))
        n_added = 9000
        grown = A.grow(np.repeat(own[None, :], REPS, axis=0), np.ones(REPS, dtype=bool),
                       np.zeros(REPS, dtype=np.int64), np.full(REPS, n_added), model, rng)
        ref = brute(own, model, n_added, rng)
        for rank in (0, 1, 4, 20):
            ks = stats.ks_2samp(grown.top[:, rank], ref[:, rank])
            worst = max(worst, ks.statistic)
            print(f"{kind:3s} xi={xi:+.2f} rank {rank + 1:2d}: mean grow {grown.top[:, rank].mean():.5f} "
                  f"brute {ref[:, rank].mean():.5f}; KS D {ks.statistic:.4f} p {ks.pvalue:.3f}")
        stays_ref = float((ref[:, 0] == own[0]).mean())
        print(f"    P(own top stays top): grow {grown.evidence.mean():.4f} brute {stays_ref:.4f}; "
              f"incomplete {grown.incomplete.mean():.4f}")
    print(f"largest KS distance {worst:.4f} (two-sample 1% critical value about {1.63 * np.sqrt(2 / REPS):.4f})")


if __name__ == "__main__":
    main()
