"""SIMULATED: pooled-gamma estimators and N0 calibration / carried drift of three variants.

PI-profile : plug-in transform, gamma from the joint profile MLE (per-row endpoints free)
PI-marginal: plug-in transform, gamma from the affine-invariant marginal likelihood
CP-marginal: exact conditional p-value of the top gap, gamma from the marginal likelihood
plain-recal: plain R_k (gamma = inf) with the same conformal threshold
All thresholds: split-conformal on 995 synthetic I-a rows at N0 (alpha = 0.05), carried.
"""
from __future__ import annotations
import json, sys, time
import numpy as np
sys.path.insert(0, ".")
import shape_variant as sv
import invariant as iv
from sim_common import FAMILIES, null_rows

N_QUERIES, PER_QUERY = 199, 5
N0_RANGE = (418, 601)
TEST_ROWS = 4000
SCALES = (1, 10, 100)
REPS = int(sys.argv[1]) if len(sys.argv) > 1 else 20
ONLY = sys.argv[2:] if len(sys.argv) > 2 else list(FAMILIES)
GRID = np.concatenate([sv.GAMMA_GRID[:-1][::2], [np.inf]])   # 1..1e4 every 0.05 dex, inf


def stat_cp(rows: np.ndarray, gamma: float) -> np.ndarray:
    w, m, valid = iv.invariants(rows)
    p = iv.conditional_p(iv.shape_sum(w), w, m, gamma)
    return np.where(valid, -np.log(np.maximum(p, 1e-300)), np.nan), p


def stat_pi(rows: np.ndarray, gamma: float) -> np.ndarray:
    delta, m, valid = sv.normalise(rows)
    v, _ = sv.fit_endpoint(delta, gamma)
    return np.where(valid, sv.statistic(delta, m, v), np.nan)


def fires(stat: np.ndarray, t: float) -> np.ndarray:
    return np.nan_to_num(stat, nan=-np.inf) > t


def one_rep(family: str, rng) -> dict:
    sampler = FAMILIES[family][1]
    shapes = None if sampler is None else np.repeat(sampler(rng, N_QUERIES), PER_QUERY)
    n0 = np.repeat(rng.integers(N0_RANGE[0], N0_RANGE[1] + 1, N_QUERIES), PER_QUERY)
    cal = null_rows(family, shapes, n0, rng)
    # gamma estimators
    prof, _, _ = sv.profile_table(cal, GRID)
    g_prof = float(GRID[sv.pooled_gamma_index(prof)])
    w, m, valid = iv.invariants(cal)
    a = iv.shape_sum(w)
    marg = np.array([iv.marginal_loglik(a, w, float(g))[valid].sum() for g in GRID])
    g_marg = float(GRID[int(np.argmax(marg))])
    out = {"g_prof": g_prof, "g_marg": g_marg}
    variants = {
        "PI-profile": lambda r: stat_pi(r, g_prof),
        "PI-marginal": lambda r: stat_pi(r, g_marg),
        "CP-marginal": lambda r: stat_cp(r, g_marg)[0],
        "plain-recal": lambda r: stat_cp(r, np.inf)[0],
    }
    thresholds = {}
    for name, f in variants.items():
        s = f(cal)
        thresholds[name] = sv.conformal_threshold(s)
        out[f"{name}|cal_beyond"] = float(np.mean(np.isinf(s)))
        out[f"{name}|calibratable"] = float(np.isfinite(thresholds[name]))
    sampler_t = None if sampler is None else sampler(rng, TEST_ROWS)
    n0t = rng.integers(N0_RANGE[0], N0_RANGE[1] + 1, TEST_ROWS)
    for scale in SCALES:
        rows = null_rows(family, sampler_t, n0t * scale, rng)
        for name, f in variants.items():
            s = f(rows)
            out[f"{name}|frr_{scale}x"] = float(np.mean(fires(s, thresholds[name])))
            out[f"{name}|beyond_{scale}x"] = float(np.mean(np.isinf(s)))
        out[f"CP-marginal|nominal_{scale}x"] = float(np.mean(stat_cp(rows, g_marg)[1] <= 0.05))
        out[f"plain|nominal_{scale}x"] = float(np.mean(stat_cp(rows, np.inf)[1] <= 0.05))
    return out


def main() -> None:
    results = {}
    for family in ONLY:
        start = time.time()
        rng = np.random.default_rng(np.random.SeedSequence(20261205, spawn_key=[7, sum(map(ord, family))]))
        reps = [one_rep(family, rng) for _ in range(REPS)]
        summary = {}
        for key in reps[0]:
            vals = np.array([r[key] for r in reps])
            summary[key] = {"mean": float(np.mean(vals)), "sd": float(np.std(vals)),
                            "q25": float(np.percentile(vals, 25)), "q50": float(np.median(vals)), "q75": float(np.percentile(vals, 75))}
        results[family] = summary
        print(f"== {family} ({time.time()-start:.0f}s, {REPS} reps)")
        print("  gamma profile q25/50/75:", [round(summary['g_prof'][q], 2) for q in ('q25','q50','q75')],
              " marginal:", [round(summary['g_marg'][q], 2) for q in ('q25','q50','q75')])
        for name in ("PI-profile", "PI-marginal", "CP-marginal", "plain-recal"):
            row = {k.split('|')[1]: round(v['mean'], 4) for k, v in summary.items() if k.startswith(name + '|')}
            print("  ", name, row)
        print("   nominal:", {k: round(v['mean'], 4) for k, v in summary.items() if 'nominal' in k})
        sys.stdout.flush()
    tag = "_".join(x.replace(' ', '').replace('=', '').replace('~', '').replace('(', '').replace(')', '').replace(',', '') for x in ONLY) if len(ONLY) < len(FAMILIES) else "all"
    with open(f"sim_compare_{tag}.json", "w") as f:
        json.dump({"reps": REPS, "test_rows": TEST_ROWS, "grid": "1..1e4 step 0.05 dex + inf", "results": results}, f, indent=1)


if __name__ == "__main__":
    main()
