"""V1: independent 10x readings from rows.csv.gz, data-structure checks, own cluster bootstrap.

Run from the repository root:
  .venv/bin/python -I docs/research/amendment2/review1/answer_rates/verify/v1_read10x.py
Seed of the own bootstrap: 777 (deliberately different from the reviewed 20261206).
"""
import json
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import v_common as V  # noqa: E402

SEED = 777
B = 2000


def main():
    t0 = time.time()
    d = V.load()
    ia, iii = np.flatnonzero(d["is_ia"]), np.flatnonzero(~d["is_ia"])
    print(f"rows: I-a {ia.size}, III {iii.size}, questions {d['nq']}")
    per_q = np.bincount(d["q"][ia], minlength=d["nq"])
    print(f"I-a rows per question: min {per_q.min()} max {per_q.max()}; III per question max {np.bincount(d['q'][iii]).max()}")

    # matched rule: slow and fast implementations agree
    s1_10 = d["top_10x"][ia, 0]
    assert V.matched(s1_10, 49) == V.matched_fast(s1_10, 49)

    dm_tau, u_tau, d9_tau = V.n0_fixed(d["top_n0"][ia])
    print(f"N0-fitted: deployed margin tau {dm_tau:.5f}; U tau {u_tau:.4f}; drift9 tau {d9_tau:.4f}")
    print(f"N0 check: dm fires {(d['top_n0'][ia,0]-d['top_n0'][ia,1] > dm_tau).sum()}, U fires {(d['top_n0'][ia,0] > u_tau).sum()}")
    r = V.readings(d["top_10x"][ia], d["top_10x"][iii], d["ev_10x"][iii], dm_tau, u_tau, d9_tau, 49)
    print("10x readings at allowance 49:")
    for k, v in r.items():
        print(f"  {k:16s} {v:.4f}" if isinstance(v, float) else f"  {k:16s} {v}")
    print("8.2.11 committed: oracle strict 0.138 plain 0.282; dm strict 0.138 plain 0.207; dg strict 0.032 plain 0.059 (FRR 0.012)")
    print(f"   mine:          oracle strict {r['C_strict']:.3f} plain {r['C_plain']:.3f}; dm strict {r['dm_strict']:.3f} plain {r['dm_plain']:.3f}; "
          f"dg strict {r['dg_strict']:.3f} plain {r['dg_plain']:.3f} (FRR {r['dg_frr']:.3f})")
    print(f"   counts (of 188): C strict {round(r['C_strict']*188)} plain {round(r['C_plain']*188)}; mm strict {round(r['mm_strict']*188)} plain {round(r['mm_plain']*188)}; "
          f"mg strict {round(r['mg_strict']*188)} plain {round(r['mg_plain']*188)}")

    # same fire sets? matched margin at 49 vs deployed margin
    mg10 = d["top_10x"][:, 0] - d["top_10x"][:, 1]
    same = np.array_equal(mg10[iii] > r["mm_tau"], mg10[iii] > dm_tau)
    print(f"matched-margin (tau {r['mm_tau']:.5f}) and deployed-margin (tau {dm_tau:.5f}) fire on identical III sets: {same}; "
          f"I-a fires {int((mg10[ia] > r['mm_tau']).sum())} vs {int((mg10[ia] > dm_tau).sum())}")

    # matched gap on R_k vs on p_k (dev_informal used -p)
    rr = V.rk(d["top_10x"])
    p = V.pk(rr)
    negp = -np.nan_to_num(p, nan=1.0)
    t = V.matched_fast(negp[ia], r["C_fires"])
    f_iii = negp[iii] > t
    print(f"matched gap on -p instead of R_k: FRR {(negp[ia] > t).mean():.4f} strict {(f_iii & d['ev_10x'][iii]).mean():.4f} plain {f_iii.mean():.4f}")

    # 8.2.11 bound-inversion line: tau10 = 0.7770, 35 fires
    bi = V.matched_fast(d["top_n0"][ia, 0], 5)
    rb = V.readings(d["top_10x"][ia], d["top_10x"][iii], d["ev_10x"][iii], dm_tau, u_tau, d9_tau, c_tau=bi)
    print(f"bound inversion (<=5 of 995 at N0): tau {bi:.4f}; 10x FRR {rb['C_frr']:.3f} ({rb['C_fires']} fires); strict {rb['C_strict']:.3f} vs mm {rb['mm_strict']:.3f} mg {rb['mg_strict']:.3f}; "
          f"plain {rb['C_plain']:.3f} vs {rb['mm_plain']:.3f} {rb['mg_plain']:.3f}  [8.2.11: 0.035; 0.117/0.106/0.074; 0.255/0.165/0.117]")

    for a in (57, 62):
        ra = V.readings(d["top_10x"][ia], d["top_10x"][iii], d["ev_10x"][iii], dm_tau, u_tau, d9_tau, a)
        print(f"allowance {a}: C fires {ra['C_fires']} FRR {ra['C_frr']:.4f}; C strict/plain {ra['C_strict']:.3f}/{ra['C_plain']:.3f}; "
              f"mm {ra['mm_strict']:.3f}/{ra['mm_plain']:.3f}; mg {ra['mg_strict']:.3f}/{ra['mg_plain']:.3f}; dC-mm strict {ra['dC-mm_strict']:+.3f}, dC-mg strict {ra['dC-mg_strict']:+.3f}")

    # structure checks on the real rows
    n0, t10 = d["top_n0"], d["top_10x"]
    ok_nested = 0
    for i in range(n0.shape[0]):
        keep = n0[i][n0[i] > t10[i, 20]]
        ok_nested += all(np.any(np.isclose(t10[i], x, rtol=0, atol=1e-15)) for x in keep)
    print(f"nesting: rows whose N0 scores above the 10x s21 all reappear in the 10x top-21: {ok_nested} of {n0.shape[0]}")
    ev0, ev10 = d["ev_n0"], d["ev_10x"]
    print(f"III evidence: N0 {ev0[iii].mean():.4f}, 10x {ev10[iii].mean():.4f}; 10x evidence without N0 evidence: {int((ev10 & ~ev0)[iii].sum())}; "
          f"10x evidence with s1 changed: {int((ev10 & (np.abs(t10[:,0]-n0[:,0])>1e-15))[iii].sum())}; "
          f"N0 evidence top kept as top at 10x but flag lost: {int((ev0 & ~ev10 & (np.abs(t10[:,0]-n0[:,0])<=1e-15))[iii].sum())}")
    over = d["items_10x"] - 10 * d["items_n0"]
    add = d["items_10x"] - d["items_n0"]
    print(f"items N0 q0/50/100: {np.percentile(d['items_n0'], [0,50,100])}; 10x: {np.percentile(d['items_10x'], [0,50,100])}; "
          f"overshoot 10x-10*N0: {np.percentile(over,[0,25,50,75,100])}; added N0->10x median {np.median(add)}")
    n100 = 100 * d["items_n0"] + np.median(over)
    print(f"assumed 100x items (100*N0+median overshoot): min/med/max {n100.min():.0f}/{np.median(n100):.0f}/{n100.max():.0f} "
          f"[committed feasibility_dev.json n100 41802/48906/60113]; added 10x->100x median {np.median(n100 - d['items_10x']):.0f}")

    # cutoffs and K_q at both sizes
    for tag in ("n0", "10x"):
        top, items = d[f"top_{tag}"], d[f"items_{tag}"]
        Kq, rate = [], []
        for q in range(d["nq"]):
            rows = ia[d["q"][ia] == q]
            c = top[rows, 20].max()
            Kq.append(int((top[rows] > c).sum()))
            rate.append(Kq[-1] / items[rows].sum())
        print(f"{tag}: K_q quartiles {np.percentile(Kq,[0,25,50,75,100])}; rate median {np.median(rate):.6f}")

    # C strict at 10x as a function of threshold, for the 100x C thresholds of each tail model
    s1i, evi = t10[iii, 0], ev10[iii]
    for name, tau in (("gpd", 0.8296), ("gpd-0.15", 0.8157), ("emp", 0.7968), ("exp", 0.8715)):
        print(f"upper bound on C strict at 100x from the 10x III rows at tau {tau} ({name}): {((s1i > tau) & evi).mean():.4f}")

    # own cluster bootstrap with refits, different seed
    rng = np.random.default_rng(SEED)
    gia = [ia[d["q"][ia] == q] for q in range(d["nq"])]
    giii = [iii[d["q"][iii] == q] for q in range(d["nq"])]
    keys = ("C_strict", "C_plain", "mm_strict", "mg_strict", "dC-mm_strict", "dC-mg_strict", "dm_frr", "dm-C_plain")
    vals = {k: [] for k in keys}
    for _ in range(B):
        dr = rng.integers(0, d["nq"], d["nq"])
        bi_, bj = np.concatenate([gia[c] for c in dr]), np.concatenate([giii[c] for c in dr])
        fx = V.n0_fixed(n0[bi_])
        rb_ = V.readings(t10[bi_], t10[bj], ev10[bj], *fx, 49)
        for k in keys:
            vals[k].append(rb_[k])
    print(f"own cluster bootstrap, seed {SEED}, B {B}, all thresholds refitted:")
    for k in keys:
        v = np.array(vals[k])
        print(f"  {k:14s} 95% [{np.percentile(v,2.5):+.4f}, {np.percentile(v,97.5):+.4f}] sd {v.std():.4f}")
    json.dump({"point": r, "seed": SEED, "B": B}, open(Path(__file__).with_suffix(".json"), "w"), indent=1)
    print(f"runtime {time.time()-t0:.1f} s")


if __name__ == "__main__":
    main()
