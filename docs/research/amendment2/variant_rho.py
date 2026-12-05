"""EXPLORATORY shape-corrected variant: the rho reading consistent with F3 (scratch spec).

Designed for research/abstention/results/step2/rows.csv.gz (dev only) but NOT run on it here.
Every input is an array: category, size, query_id, top (B, 21) decreasing, top_is_evidence.
"""
from __future__ import annotations
import sys
from fractions import Fraction
import numpy as np
sys.path.insert(0, ".")
import shape_variant as sv
import invariant as iv

ALPHA = 0.05
RHO_LIMIT = Fraction(4, 5)
GRID = sv.GAMMA_GRID                       # 10^(j/40), j = 0..160, then inf
RESAMPLES = 2_000


def precompute(top: np.ndarray) -> dict:
    """Per row: marginal log-lik and plug-in statistic at every grid gamma; margin; validity."""
    w, m, valid = iv.invariants(top)
    a = iv.shape_sum(w)
    marg = np.full((top.shape[0], GRID.size), np.nan)
    for g, gamma in enumerate(GRID):
        marg[valid, g] = iv.marginal_loglik(a[valid], w[valid], float(gamma))
    _, stat, _ = sv.profile_table(top, GRID)   # NaN on invalid rows, +inf beyond the endpoint
    return {"marg": marg, "stat": stat, "margin": top[:, 0] - top[:, 1], "valid": valid}


def fit(pre: dict, null_rows: np.ndarray) -> dict:
    """Pooled gamma (marginal likelihood) and split-conformal threshold on the given null rows."""
    total = np.nansum(pre["marg"][null_rows], axis=0)
    g = int(np.argmax(total))
    stat = pre["stat"][null_rows, g]
    t_hat = sv.conformal_threshold(stat, ALPHA)
    fired = np.nan_to_num(stat, nan=-np.inf) > t_hat
    return {"g": g, "gamma": float(GRID[g]), "t_hat": t_hat, "null_fires": int(fired.sum()),
            "n": int(null_rows.size), "lr_vs_plain": float(2 * (total[g] - total[-1]))}


def compare(pre: dict, null_rows, answer_rows, evidence) -> dict:
    f = fit(pre, null_rows)
    if not np.isfinite(f["t_hat"]):
        return {**f, "calibratable": False, "rho": None}
    stat = pre["stat"][:, f["g"]]
    fire = np.nan_to_num(stat, nan=-np.inf) > f["t_hat"]
    tau = sv.matched_threshold(pre["margin"][null_rows], f["null_fires"])
    margin_fire = pre["margin"] > tau
    fv, fm = int(fire[answer_rows].sum()), int(margin_fire[answer_rows].sum())
    return {**f, "calibratable": True, "tau_margin": tau,
            "frr_variant": f["null_fires"] / f["n"], "frr_margin": float(margin_fire[null_rows].mean()),
            "fires_variant": fv, "fires_margin": fm,
            "ar_variant": fv / answer_rows.size, "ar_margin": fm / answer_rows.size,
            "rho": None if fm == 0 else fv / fm,
            "below_limit": bool(fm > 0 and Fraction(fv, fm) < RHO_LIMIT),
            "strict_variant": float((fire[answer_rows] & evidence[answer_rows]).mean()),
            "strict_margin": float((margin_fire[answer_rows] & evidence[answer_rows]).mean()),
            "_fire": fire, "_margin_fire": margin_fire}


def analyse(category, size, query_id, top, evidence, draws: np.ndarray | None = None) -> dict:
    cell = lambda c, s: np.flatnonzero((category == c) & (size == s))
    ia0, ia10, iii0, iii10 = cell("I-a", "N0"), cell("I-a", "10x"), cell("III", "N0"), cell("III", "10x")
    pre = precompute(top)
    point = compare(pre, ia0, iii0, evidence)
    out = {k: v for k, v in point.items() if not k.startswith("_")}
    if point["calibratable"]:
        fire, mfire = point["_fire"], point["_margin_fire"]
        out["carried_10x"] = {"frr_variant": float(fire[ia10].mean()), "ar_variant": float(fire[iii10].mean()),
                              "frr_margin": float(mfire[ia10].mean()), "ar_margin": float(mfire[iii10].mean())}
    stat_g = pre["stat"][:, point["g"]]
    out["beyond_endpoint"] = {name: int(np.isinf(stat_g[rows]).sum()) for name, rows in
                              (("I-a N0", ia0), ("I-a 10x", ia10), ("III N0", iii0), ("III 10x", iii10))}
    out["invalid_rows"] = int((~pre["valid"]).sum())
    # decomposition: plain statistic with the same conformal wrapper (gamma = inf column)
    plain = dict(pre, marg=np.where(np.arange(GRID.size) == GRID.size - 1, 0.0, -np.inf) * np.ones_like(pre["marg"]))
    pc = compare(plain, ia0, iii0, evidence)
    out["plain_recalibrated"] = {k: pc[k] for k in ("frr_variant", "ar_variant", "fires_variant", "fires_margin", "rho")}
    if draws is not None:
        clusters = sorted(set(query_id.tolist()))
        pos = {q: i for i, q in enumerate(clusters)}
        groups = lambda rows: [rows[[pos[q] == c for q in query_id[rows]]] for c in range(len(clusters))]
        g_ia, g_iii = groups(ia0), groups(iii0)
        rhos, diffs, gammas = [], [], []
        for draw in draws:
            nr = np.concatenate([g_ia[c] for c in draw])
            ar = np.concatenate([g_iii[c] for c in draw])
            r = compare(pre, nr, ar, evidence)
            rhos.append(np.nan if r["rho"] is None else r["rho"])
            diffs.append(np.nan if not r["calibratable"] else r["ar_variant"] - r["ar_margin"])
            gammas.append(r["gamma"])
        rhos = np.array(rhos)
        out["rho_ci"] = [float(x) for x in np.nanpercentile(rhos, [2.5, 97.5])]
        out["rho_undefined_resamples"] = int(np.isnan(rhos).sum())
        out["difference_ci"] = [float(x) for x in np.nanpercentile(diffs, [2.5, 97.5])]
        out["gamma_resample_quartiles"] = [float(x) for x in np.percentile(gammas, [25, 50, 75])]
        out["rho_ci_contains_limit"] = bool(out["rho_ci"][0] <= 0.8 <= out["rho_ci"][1])
    return out
