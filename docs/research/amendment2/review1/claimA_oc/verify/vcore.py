"""SIMULATED, independent core of the verification (review of claimA_oc). Written from PROPOSAL 8.2.3 / 8.2.6 / 8.2.10 text,
not from claimA_core.py. Synthetic data only; reads nothing from disk.

Different algorithms from claimA_core on purpose:
- tau_m: a descending sweep over every calibration score with incremental per-question state (not bisection),
  then an exact re-check of FRRhat at the returned score and at the next lower score;
- FRRhat at an array of thresholds: per-question histogram of score bins + reverse cumsum (not searchsorted);
- tau_1 in a resample: cumulative weight + searchsorted;
- data generators (gen_cal_brute, gen_heldout_brute): brute force, N0 normals per row and an explicit pool of
  P items per question with one uniform per (row, pool item) for nested inclusion (no geometric chain, no
  order-statistic approximation);
- population FRR (pop_frr): trapezoid grid in (mu, w), finite-pool Bernoulli form and the world.frr form.
"""
import numpy as np
from scipy import special

N0, NQ, R, NQH, RH = 490, 199, 194, 301, 5
ALPHA = 0.05
P_EVAL = 120_000
SIZES_U = (3, 10, 30, 100)
LO, HI = 0.025, 0.075
N_ITEMS_Q = R * N0
_BT = {}


def btab(m: int, kmax: int) -> np.ndarray:
    """bhat(K; m) for K = 0..kmax, the 8.2.3 product, by a plain loop."""
    key = (m, kmax)
    if key not in _BT:
        d = (m - 1) * N0
        out = [1.0]
        acc = 1.0
        for i in range(kmax):
            den = N_ITEMS_Q - N0 - i
            if d > 0:
                acc *= 0.0 if den <= d else 1.0 - d / den
            out.append(acc)
        _BT[key] = np.array(out)
    return _BT[key]


def frr_direct(top: np.ndarray, t: float, m: int) -> float:
    """FRRhat(t; m) of 8.2.3 at one threshold, full calibration set (rows grouped by question, R per question)."""
    L = top.shape[1]
    bt = btab(m, R * L)
    Kq = (top.reshape(NQ, R * L) > t).sum(axis=1)
    Aq = (top[:, 0].reshape(NQ, R) <= t).sum(axis=1)
    return float(1.0 - np.mean(Aq / R * bt[Kq]))


def tau_sweep(top: np.ndarray, m: int, alpha: float = ALPHA) -> float:
    """smallest calibration score t with FRRhat(t; m) <= alpha, by a descending sweep."""
    L = top.shape[1]
    bt = btab(m, R * L).tolist()
    z = top.ravel()
    floor = np.quantile(top[:, 0], 0.85)                           # tau_m >= tau_1 > 0.90-quantile of s1
    keep = np.flatnonzero(z > floor)
    order = keep[np.argsort(-z[keep], kind="stable")]
    zl = z[order].tolist()
    ql = ((order // L) // R).tolist()
    r1 = ((order % L) == 0).tolist()
    A = [R] * NQ
    Kc = [0] * NQ
    tot = float(NQ)
    best = None
    for k in range(len(zl)):
        if 1.0 - tot / NQ > alpha:
            break
        best = k
        q = ql[k]
        tot -= A[q] / R * bt[Kc[q]]
        Kc[q] += 1
        if r1[k]:
            A[q] -= 1
        tot += A[q] / R * bt[Kc[q]]
    t = zl[best]
    f_at, f_below = frr_direct(top, t, m), frr_direct(top, zl[best + 1], m)
    if not (f_at <= alpha < f_below):
        raise RuntimeError(f"sweep check failed m={m}: {f_at} {f_below}")
    return t


def frr_many(top: np.ndarray, ts: np.ndarray, m_list, w: np.ndarray | None = None) -> dict:
    """FRRhat(ts[k]; m) for many thresholds; w (len(ts), NQ) question multiplicities or None."""
    L = top.shape[1]
    T = ts.size
    order = np.argsort(ts)
    edges = ts[order]
    zf = top.ravel()
    keep = np.flatnonzero(zf > edges[0])                           # scores <= every threshold count in no K
    qz = keep // (R * L)
    iz = np.searchsorted(edges, zf[keep], side="left")             # #edges < z ; z > edges[k] iff k < iz
    H = np.bincount(qz * (T + 1) + iz, minlength=NQ * (T + 1)).reshape(NQ, T + 1)
    Ks = np.cumsum(H[:, ::-1], axis=1)[:, ::-1]                    # Ks[q, i] = #{iz >= i}
    Kq = Ks[:, 1:]                                                 # Kq[q, k] = #{iz > k} = #{z > edges[k]}
    q1 = np.repeat(np.arange(NQ), R)
    i1 = np.searchsorted(edges, top[:, 0], side="left")
    H1 = np.bincount(q1 * (T + 1) + i1, minlength=NQ * (T + 1)).reshape(NQ, T + 1)
    Aq = np.cumsum(H1, axis=1)[:, :T]                              # #{i1 <= k} = #{s1 <= edges[k]}
    out = {}
    for m in m_list:
        term = Aq / R * btab(m, R * L)[Kq]                          # (NQ, T) in sorted order
        if w is None:
            v = term.mean(axis=0)
        else:
            ws = w[order]                                          # (T, NQ)
            v = (ws * term.T).sum(axis=1) / ws.sum(axis=1)
        res = np.empty(T)
        res[order] = 1.0 - v
        out[m] = res
    return out


def boot_weights(rng: np.random.Generator, n_boot: int, n: int) -> np.ndarray:
    """multiplicities from rng.integers(0, n, (n_boot, n)) (same draw call as the reviewed code, own counting)."""
    idx = rng.integers(0, n, (n_boot, n))
    return np.stack([np.bincount(r, minlength=n) for r in idx])


def tau1_resample(top: np.ndarray, w: np.ndarray, alpha: float = ALPHA) -> np.ndarray:
    s1 = top[:, 0]
    order = np.argsort(-s1)
    s1d, qd = s1[order], order // R
    out = np.empty(w.shape[0])
    for b in range(w.shape[0]):
        cw = np.cumsum(w[b][qd])
        j = np.searchsorted(cw, alpha * R * w[b].sum(), side="right")
        out[b] = s1d[j]
    return out


def f5(top: np.ndarray, s: dict, wd: np.ndarray, wh: np.ndarray, alpha: float = ALPHA) -> dict:
    tstar = tau1_resample(top, wd, alpha)
    pred = frr_many(top, tstar, SIZES_U, wd)
    out = {}
    for m in SIZES_U:
        cnt = (s[m][:, :, None] > tstar[None, None, :]).sum(axis=1)  # (NQH, B)
        obs = (wh * cnt.T).sum(axis=1) / (wh.sum(axis=1) * RH)
        lo, hi = np.percentile(obs - pred[m], [2.5, 97.5])
        out[m] = (float(lo), float(hi), bool(lo > 0 or hi < 0))
    return out


def gen_cal_brute(rng: np.random.Generator, sb: float, sw: float, L: int = 21) -> np.ndarray:
    mu = sb * rng.standard_normal(NQ)
    w = sw * rng.standard_normal((NQ, R))
    loc = (mu[:, None] + w).ravel()
    out = np.empty((NQ * R, L))
    step = 4000
    for a in range(0, NQ * R, step):
        x = rng.standard_normal((min(step, NQ * R - a), N0))
        part = np.partition(x, N0 - L, axis=1)[:, N0 - L:]
        out[a:a + x.shape[0]] = -np.sort(-part, axis=1) + loc[a:a + x.shape[0], None]
    return out


def gen_heldout_brute(rng: np.random.Generator, sb: float, sw: float, P: int = P_EVAL, keep: int = 3000) -> tuple:
    """nested held-out I-a s(1): base N0 items + each pool item in at size m iff its uniform (per row) < f_m."""
    mu = sb * rng.standard_normal(NQH)
    w = sw * rng.standard_normal((NQH, RH))
    base = mu[:, None] + w + rng.standard_normal((NQH, RH, N0)).max(axis=2)
    sp = np.sqrt(1 + sw ** 2)
    pool = np.empty((NQH, keep))
    for a in range(0, NQH, 25):
        x = rng.standard_normal((min(25, NQH - a), P))
        part = np.partition(x, P - keep, axis=1)[:, P - keep:]
        pool[a:a + x.shape[0]] = mu[a:a + x.shape[0], None] + sp * -np.sort(-part, axis=1)
    u = rng.random((NQH, RH, keep))
    s = {1: base}
    past = 0
    for m in SIZES_U:
        f = (m - 1) * N0 / P
        inc = u < f
        has = inc.any(axis=2)
        past += int((~has).sum())
        first = np.argmax(inc, axis=2)
        val = np.take_along_axis(pool[:, None, :].repeat(RH, axis=1), first[..., None], axis=2)[..., 0]
        s[m] = np.maximum(base, np.where(has, val, -np.inf))
    return s, past


_g = np.linspace(-8.5, 8.5, 1201)
_gw = np.exp(-0.5 * _g ** 2)
_gw /= _gw.sum()


def pop_frr(t: float, m: int, sb: float, sw: float, P: int = P_EVAL, finite_pool: bool = False) -> float:
    mu = sb * _g[:, None]
    w = sw * _g[None, :]
    sp = np.sqrt(1 + sw ** 2)
    la = N0 * special.log_ndtr(t - mu - w)
    pt = special.log_ndtr(-(t - mu) / sp)                         # log P(pool item > t)
    if finite_pool:
        lg = P * np.log1p(-((m - 1) * N0 / P) * np.exp(pt))
    else:
        lg = (m - 1) * N0 * special.log_ndtr((t - mu) / sp)
    W2 = _gw[:, None] * _gw[None, :]
    return float(1.0 - (W2 * np.exp(la + lg)).sum())
