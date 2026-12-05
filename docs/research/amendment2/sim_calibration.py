"""SIMULATED check: N0 calibration and carried-threshold drift of the shape-corrected variant."""
from __future__ import annotations
import json, sys, time
import numpy as np
sys.path.insert(0, ".")
import shape_variant as sv
from sim_common import FAMILIES, null_rows

N_QUERIES, PER_QUERY = 199, 5          # dev I-a design: 995 rows (READ: brief / SUMMARY.md)
N0_RANGE = (418, 601)                   # dev N0 per memory (READ: brief)
TEST_ROWS = 4000
SCALES = (1, 10, 100)
REPS = int(sys.argv[1]) if len(sys.argv) > 1 else 20
GRID = sv.GAMMA_GRID[::2] if sv.GAMMA_GRID.size % 2 == 0 else np.concatenate([sv.GAMMA_GRID[:-1][::2], [np.inf]])


def one_rep(family: str, rng: np.random.Generator) -> dict:
    sampler = FAMILIES[family][1]
    q_shape = None if sampler is None else sampler(rng, N_QUERIES)
    shapes = None if q_shape is None else np.repeat(q_shape, PER_QUERY)
    n0 = np.repeat(rng.integers(N0_RANGE[0], N0_RANGE[1] + 1, N_QUERIES), PER_QUERY)
    cal = null_rows(family, shapes, n0, rng)
    prof, stat, _ = sv.profile_table(cal, GRID)
    g = sv.pooled_gamma_index(prof)
    gamma = float(GRID[g])
    t_hat = sv.conformal_threshold(stat[:, g])
    insample = float(np.mean(np.nan_to_num(stat[:, g], nan=-np.inf) > t_hat))
    cal_beyond = float(np.mean(np.isinf(stat[:, g])))
    t_plain = sv.conformal_threshold(stat[:, -1])  # gamma = inf: recalibrated plain statistic
    out = {"gamma": gamma, "t_hat": t_hat, "insample": insample, "cal_beyond": cal_beyond}
    t_shape = None if sampler is None else sampler(rng, TEST_ROWS)
    n0_test = rng.integers(N0_RANGE[0], N0_RANGE[1] + 1, TEST_ROWS)
    for scale in SCALES:
        rows = null_rows(family, t_shape, n0_test * scale, rng)
        delta, m, valid = sv.normalise(rows)
        v, _ = sv.fit_endpoint(delta, gamma)
        r = sv.statistic(delta, m, v)
        r_plain = sv.statistic(delta, m, np.full(rows.shape[0], np.inf))
        out[f"frr_{scale}x"] = float(np.mean(np.nan_to_num(r, nan=-np.inf) > t_hat))
        out[f"nominal_{scale}x"] = float(np.mean(sv.p_nominal(r) <= sv.ALPHA))
        out[f"beyond_{scale}x"] = float(np.mean(np.isinf(r)))
        out[f"plain_nominal_{scale}x"] = float(np.mean(sv.p_nominal(r_plain) <= sv.ALPHA))
        out[f"plain_recal_{scale}x"] = float(np.mean(np.nan_to_num(r_plain, nan=-np.inf) > t_plain))
    return out


def main() -> None:
    results = {}
    for family in FAMILIES:
        start = time.time()
        rng = np.random.default_rng(np.random.SeedSequence(20261205, spawn_key=[sum(map(ord, family))]))
        reps = [one_rep(family, rng) for _ in range(REPS)]
        keys = reps[0].keys()
        summary = {k: (float(np.mean([r[k] for r in reps])), float(np.std([r[k] for r in reps]))) for k in keys}
        summary["gamma_quartiles"] = [float(x) for x in np.percentile([r["gamma"] for r in reps], [25, 50, 75])]
        results[family] = summary
        print(family, f"{time.time()-start:.0f}s", json.dumps({k: round(v[0], 4) for k, v in summary.items() if k != "gamma_quartiles"}), summary["gamma_quartiles"], flush=True)
    with open("sim_calibration.json", "w") as f:
        json.dump({"reps": REPS, "test_rows": TEST_ROWS, "results": results}, f, indent=1)


if __name__ == "__main__":
    main()
