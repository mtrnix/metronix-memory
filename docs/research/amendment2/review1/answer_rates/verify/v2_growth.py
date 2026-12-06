"""V2: independent brute-force growth simulation (N0 -> 10x validation; 10x -> 100x prediction).

Independent of ar_common: own pooled-shape GPD fit (per-question scale MLE by scipy bounded
search on log sigma, shape grid 0.01), added items above c_q drawn as Binomial(n_added, K_q/n_q)
iid inverse-CDF GPD values (no spacings trick), explicit per-row sort and merge.

Variant `loo`: each I-a row's added items come from a tail fitted WITHOUT that row (cutoff kept,
K, n and scale from the question's other four I-a rows), so a row's own haystack does not feed
its own growth pool. III rows use the full fit.

Usage (repository root):
  .venv/bin/python -I .../verify/v2_growth.py STAGE MODEL LOO DRAWS
  STAGE in {val, p100}; MODEL in {gpd, gpd-0.15}; LOO in {0, 1}
Seed: SeedSequence([4242, stage id, model id, loo]) printed in the log.
"""
import sys
import time
from pathlib import Path

import numpy as np
from scipy.optimize import minimize_scalar

sys.path.insert(0, str(Path(__file__).resolve().parent))
import v_common as V  # noqa: E402

XI_GRID = np.round(np.arange(-0.40, 0.2001, 0.01), 2)


def gpd_ll(y, xi, sigma):
    if sigma <= 0:
        return -np.inf
    if abs(xi) < 1e-12:
        return -y.size * np.log(sigma) - y.sum() / sigma
    z = 1 + xi * y / sigma
    if np.any(z <= 0):
        return -np.inf
    return -y.size * np.log(sigma) - (1 + 1 / xi) * np.log(z).sum()


def fit_sigma(y, xi):
    lo = np.log(max(-xi * y.max() * (1 + 1e-7), y.mean() * 1e-3)) if xi < 0 else np.log(y.mean() * 1e-3)
    hi = np.log(y.mean() * 50)
    res = minimize_scalar(lambda s: -gpd_ll(y, xi, np.exp(s)), bounds=(lo, hi), method="bounded",
                          options={"xatol": 1e-10, "maxiter": 500})
    return float(np.exp(res.x)), float(-res.fun)


def tails(d, top, items, ia, exclude=None):
    """Per question: cutoff, exceedances, K, n (optionally excluding one I-a row per question)."""
    out = []
    for q in range(d["nq"]):
        rows = ia[d["q"][ia] == q]
        c = top[rows, 20].max()
        use = rows if exclude is None else rows[rows != exclude.get(q, -1)]
        block = top[use]
        y = block[block > c] - c
        out.append((c, np.sort(y)[::-1], y.size, int(items[use].sum())))
    return out


def pooled_xi(tl):
    tot = np.zeros(XI_GRID.size)
    for _c, y, _k, _n in tl:
        tot += np.array([fit_sigma(y, xi)[1] for xi in XI_GRID])
    return float(XI_GRID[int(np.argmax(tot))]), tot


def draw_added(rng, n_added, rate, cut, sigma, xi):
    n = n_added.size
    cnt = rng.binomial(n_added, rate)
    row = np.repeat(np.arange(n), cnt)
    u = rng.random(row.size)
    y = sigma[row] / xi * np.expm1(-xi * np.log(u)) if xi != 0 else -sigma[row] * np.log(u)
    val = cut[row] + y
    order = np.lexsort((-val, row))
    row, val = row[order], val[order]
    start = np.concatenate([[0], np.cumsum(cnt)[:-1]])
    rank = np.arange(row.size) - start[row]
    keep = rank < V.TOP
    added = np.full((n, V.TOP), -np.inf)
    added[row[keep], rank[keep]] = val[keep]
    return added, cnt


def main(stage, model, loo, draws):
    t0 = time.time()
    seed = [4242, {"val": 1, "p100": 2}[stage], {"gpd": 1, "gpd-0.15": 4}[model], loo]
    rng = np.random.default_rng(np.random.SeedSequence(seed))
    d = V.load()
    ia, iii = np.flatnonzero(d["is_ia"]), np.flatnonzero(~d["is_ia"])
    rows = np.concatenate([ia, iii])
    if stage == "val":
        src_top, src_ev, src_items = d["top_n0"], d["ev_n0"], d["items_n0"]
        n_added = (d["items_10x"] - d["items_n0"])[rows]
    else:
        src_top, src_ev, src_items = d["top_10x"], d["ev_10x"], d["items_10x"]
        over = np.median(d["items_10x"] - 10 * d["items_n0"])
        n_added = np.rint(100 * d["items_n0"] + over - d["items_10x"]).astype(np.int64)[rows]
    full = tails(d, src_top, src_items, ia)
    xi_fit, prof = pooled_xi(full)
    xi = -0.15 if model == "gpd-0.15" else xi_fit
    print(f"stage {stage} model {model} loo {loo} draws {draws} seed {seed}")
    print(f"pooled profile-likelihood shape on the {stage} source rows: {xi_fit:+.2f} "
          f"(2*dLL vs xi=0: {2*(prof.max()-prof[np.argmin(np.abs(XI_GRID))]):.1f}; vs -0.15: {2*(prof.max()-prof[np.argmin(np.abs(XI_GRID+0.15))]):.1f}); using {xi:+.2f}")
    cut_q = np.array([t[0] for t in full])
    sig_q = np.array([fit_sigma(t[1], xi)[0] for t in full])
    rate_q = np.array([t[2] / t[3] for t in full])
    qr = d["q"][rows]
    cut, sig, rate = cut_q[qr], sig_q[qr], rate_q[qr]
    if loo:
        for pos, r in enumerate(rows[: ia.size]):
            q = d["q"][r]
            tl = tails(d, src_top, src_items, ia, exclude={q: r})[q]
            sig[pos] = fit_sigma(tl[1], xi)[0]
            rate[pos] = tl[2] / tl[3]
    dm_tau, u_tau, d9_tau = V.n0_fixed(d["top_n0"][ia])
    own, ev = src_top[rows], src_ev[rows]
    n_ia = ia.size
    acc, above_med, incomplete = [], [], 0.0
    for _ in range(draws):
        added, cnt = draw_added(rng, n_added, rate, cut, sig, xi)
        merged = -np.sort(-np.concatenate([own, added], axis=1), axis=1)[:, :V.TOP]
        evg = ev & (own[:, 0] > added[:, 0])
        incomplete += float(((own > cut[:, None]).sum(1) + np.minimum(cnt, V.TOP) < V.TOP).mean())
        above_med.append(np.median(cnt))
        acc.append(V.readings(merged[:n_ia], merged[n_ia:], evg[n_ia:], dm_tau, u_tau, d9_tau, 49))
    keys = acc[0].keys()
    mean = {k: float(np.mean([a[k] for a in acc])) for k in keys}
    se = {k: float(np.std([a[k] for a in acc]) / np.sqrt(draws)) for k in keys}
    print(f"median added items above c_q {np.median(above_med):.0f}; incomplete-row fraction {incomplete/draws:.2e}")
    for k in keys:
        print(f"  {k:16s} {mean[k]:9.4f}  (mc se {se[k]:.4f})")
    print(f"runtime {time.time()-t0:.1f} s")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4]))
