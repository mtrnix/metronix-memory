"""V3: does plug-in noise in the per-question GPD scale explain the gpd validation failure?

Same independent sampler as v2_growth.py (gpd, pooled shape from the profile likelihood),
but log sigma_q is shrunk toward its across-question mean by empirical Bayes:
  sampling variance of log sigma_hat_q at known shape ~ (1 + 2 xi) / K_q (GPD Fisher information);
  between variance = max(0, var(log sigma_hat) - mean sampling variance);
  log sigma*_q = mu + B_q (log sigma_hat_q - mu), B_q = between / (between + sampling_q).
Also LAMBDA=0 (one common scale per source size) as an extreme bracket.
Exploratory, chosen after seeing ../validate_10x_gpd.log: a diagnostic, not a model choice.

Usage (repository root): .venv/bin/python -I .../verify/v3_shrink.py STAGE MODE DRAWS
  STAGE in {val, p100}; MODE in {eb, common}
Seed: SeedSequence([4243, stage id, mode id]).
"""
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import v_common as V  # noqa: E402
import v2_growth as G  # noqa: E402


def main(stage, mode, draws):
    t0 = time.time()
    seed = [4243, {"val": 1, "p100": 2}[stage], {"eb": 1, "common": 2}[mode]]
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
    full = G.tails(d, src_top, src_items, ia)
    xi, _ = G.pooled_xi(full)
    K = np.array([t[2] for t in full], dtype=float)
    ls = np.log([G.fit_sigma(t[1], xi)[0] for t in full])
    samp = (1 + 2 * xi) / K
    mu = ls.mean()
    between = max(0.0, ls.var() - samp.mean())
    B = between / (between + samp) if mode == "eb" else np.zeros_like(samp)
    ls_star = mu + B * (ls - mu)
    print(f"stage {stage} mode {mode} draws {draws} seed {seed}; xi {xi:+.2f}")
    print(f"log sigma_hat: SD across questions {ls.std():.4f}; mean sampling SD {np.sqrt(samp.mean()):.4f}; "
          f"between SD {np.sqrt(between):.4f}; median shrink factor {np.median(B):.3f}")
    cut_q = np.array([t[0] for t in full])
    rate_q = np.array([t[2] / t[3] for t in full])
    qr = d["q"][rows]
    cut, sig, rate = cut_q[qr], np.exp(ls_star)[qr], rate_q[qr]
    dm_tau, u_tau, d9_tau = V.n0_fixed(d["top_n0"][ia])
    own, ev = src_top[rows], src_ev[rows]
    n_ia = ia.size
    acc = []
    for _ in range(draws):
        added, _cnt = G.draw_added(rng, n_added, rate, cut, sig, xi)
        merged = -np.sort(-np.concatenate([own, added], axis=1), axis=1)[:, :V.TOP]
        evg = ev & (own[:, 0] > added[:, 0])
        acc.append(V.readings(merged[:n_ia], merged[n_ia:], evg[n_ia:], dm_tau, u_tau, d9_tau, 49))
    for k in acc[0]:
        v = np.array([a[k] for a in acc])
        print(f"  {k:16s} {v.mean():9.4f}  (mc se {v.std()/np.sqrt(draws):.4f})")
    print(f"runtime {time.time()-t0:.1f} s")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], int(sys.argv[3]))
