"""SIMULATED self-test of claimA_core.py against slow, literal implementations. Synthetic data only.

Checks:
 1. tau_exact(m) equals a brute-force scan for the smallest calibration score with FRRhat <= alpha (FRRhat by
    est_oc's per-question np.prod formula), and agrees with est_oc's solve() bisection to 1e-9.
 2. tau1_weighted(ones) equals tau_exact(1) and the descending order statistic floor(alpha n).
 3. For 6 resamples: the vectorised tauhat_1*, FRRhat*(tauhat_1*; m) and observed FRR* equal a literal
    rebuild of the resampled calibration set (each drawn copy a separate question) and held-out rows.
 4. Held-out sampler: sizes are nested; at fixed thresholds the mean fire rate over many splits matches
    world.frr within Monte Carlo error; its 10x/100x margins match world.sample_split.
Usage (repo root): .venv/bin/python -I docs/research/amendment2/review1/claimA_oc/selftest_claimA.py SEED
"""
import os
import sys
import time

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import claimA_core as K  # noqa: E402
from claimA_core import W  # noqa: E402
from methods2 import solve  # noqa: E402  (est_oc's bisection)

SEED = int(sys.argv[1])
t0 = time.time()
rng = np.random.default_rng(SEED)
print(f"selftest seed {SEED}; numpy {np.__version__}")


def frr_literal(top, qid, t, m):
    """8.2.3 written out: per question K_q, n_q; mean over questions of the per-question row mean."""
    d = (m - 1) * K.N0
    tot = 0.0
    uq = np.unique(qid)
    for u in uq:
        rows = top[qid == u]
        kq = int((rows > t).sum())
        n_q = rows.shape[0] * K.N0
        b = np.prod(np.maximum(0.0, 1 - d / (n_q - K.N0 - np.arange(kq)))) if kq else 1.0
        tot += np.mean((rows[:, 0] <= t) * b)
    return 1 - tot / uq.size


sb, sw = W.fit("S")
top, q = K.cal_rows(rng, sb, sw)
cal = K.Calib(top, q)

# 1. exact rule vs brute force and vs est_oc solve()
for m in (10, 100):
    te = cal.tau_exact(m)
    # brute force: scan sorted scores downward from te: te must satisfy, the next lower score must not
    i = np.searchsorted(cal.allz, te)
    f_at = frr_literal(top, q, cal.allz[i], m); f_below = frr_literal(top, q, cal.allz[i - 1], m)
    n_q = K.R_DEV * K.N0; d = (m - 1) * K.N0; s1 = top[:, 0]

    def frr_est_oc(t):
        Kq = np.bincount(q, (top > t).sum(1), minlength=K.NQ_DEV)
        b = np.array([np.prod(1 - d / (n_q - K.N0 - np.arange(k))) if k else 1.0 for k in Kq])
        return 1 - np.mean((s1 <= t) * b[q])
    ts = solve(frr_est_oc, K.ALPHA, s1.min() - 1, s1.max() + 5)
    vec = cal.frr_hat(np.array([te]), (m,))[m][0]
    print(f"m={m}: tau_exact {te:.12f} est_oc-solve {ts:.12f} |diff| {abs(te - ts):.2e}; "
          f"FRRhat(tau) literal {f_at:.6f} vectorised {vec:.6f}; FRRhat(next lower score) {f_below:.6f}")
    assert f_at <= K.ALPHA < f_below and abs(vec - f_at) < 1e-12 and abs(te - ts) < 1e-9

# 2. tau1
ones = np.ones((1, K.NQ_DEV), np.int64)
t1w = cal.tau1_weighted(ones)[0]; t1e = cal.tau_exact(1)
n = top.shape[0]; t1o = np.sort(top[:, 0])[::-1][int(np.floor(K.ALPHA * n))]
print(f"tau1: weighted {t1w:.12f} exact-rule {t1e:.12f} order-stat {t1o:.12f}")
assert t1w == t1e == t1o

# 3. bootstrap vectorisation vs literal rebuild
s_ho, trunc = K.sample_heldout(rng, sb, sw)
rb = np.random.default_rng(SEED + 1)
wd = K.multinomial_weights(rb, 6, K.NQ_DEV); wh = K.multinomial_weights(rb, 6, K.NQ_HO)
assert (wd.sum(1) == K.NQ_DEV).all() and (wh.sum(1) == K.NQ_HO).all()
tstar = cal.tau1_weighted(wd)
pred = cal.frr_hat(tstar, K.SIZES_U, wd)
for b in range(6):
    ids = np.repeat(np.arange(K.NQ_DEV), wd[b])
    rows = np.concatenate([top[q == u] for u in ids]); qid = np.repeat(np.arange(ids.size), K.R_DEV)
    s1 = rows[:, 0]; cand = np.sort(np.unique(s1))
    # smallest s1 value with share strictly above <= alpha (FRRhat(t;1) only moves at s1 values)
    share = np.array([(s1 > c).mean() for c in cand[-4000:]])
    assert share[0] > K.ALPHA
    t_lit = cand[-4000:][np.argmax(share <= K.ALPHA)]
    hid = np.repeat(np.arange(K.NQ_HO), wh[b])
    msg = [f"resample {b}: tau1* vec {tstar[b]:.10f} lit {t_lit:.10f}"]
    assert tstar[b] == t_lit
    for m in K.SIZES_U:
        p_lit = frr_literal(rows, qid, t_lit, m)
        o_lit = (s_ho[m][hid] > t_lit).mean()
        o_vec = np.einsum("q,q->", wh[b], (s_ho[m] > tstar[b]).sum(1)) / (K.NQ_HO * K.ROWS_HO)
        assert abs(p_lit - pred[m][b]) < 1e-12 and abs(o_lit - o_vec) < 1e-12
        msg.append(f"m{m} pred {pred[m][b]:.5f}/{p_lit:.5f} obs {o_vec:.4f}/{o_lit:.4f}")
    print("; ".join(msg))

# 4. held-out sampler
for kind in ("A", "S"):
    sb_, sw_ = W.fit(kind)
    ts = {1: 3.6, 3: 3.9, 10: 4.3, 30: 4.6, 100: 5.0}
    acc = {m: [] for m in ts}; acc_old = {10: [], 100: []}; nest_ok = True; tr = 0
    for _ in range(60):
        s, t_ = K.sample_heldout(rng, sb_, sw_); tr += t_
        nest_ok &= bool((s[1] <= s[3]).all() and (s[3] <= s[10]).all() and (s[10] <= s[30]).all()
                        and (s[30] <= s[100]).all())
        for m in ts:
            acc[m].append((s[m] > ts[m]).mean())
        _, o10, o100 = W.sample_split(rng, K.NQ_HO, K.ROWS_HO, K.P_EVAL, sb_, sw_)
        acc_old[10].append((o10 > ts[10]).mean()); acc_old[100].append((o100 > ts[100]).mean())
    print(f"world {kind}: nested {nest_ok}, memories past L {tr}")
    assert nest_ok
    for m in ts:
        a = np.array(acc[m]); se = a.std(ddof=1) / np.sqrt(a.size); pop = W.frr(ts[m], m, sb_, sw_)
        extra = ""
        if m in acc_old:
            ao = np.array(acc_old[m]); extra = f"; world.sample_split {ao.mean():.4f}"
        print(f"   m={m:3d} t={ts[m]}: sampler mean {a.mean():.4f} (MC SE {se:.4f}) world.frr {pop:.4f}{extra}")
        assert abs(a.mean() - pop) < 4 * se + 0.002
print(f"ALL CHECKS PASSED in {time.time() - t0:.1f} s")
