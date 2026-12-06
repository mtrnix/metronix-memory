"""SIMULATED: shared core for the operating characteristics of Claim A (review 1 of Section 8.2.14).

Claim A on one scorer = (i) C's FRR component is met (held-out FRR of C in [0.025, 0.075] at both 10x and
100x, alpha = 0.05, Section 8.2.6) AND (ii) F5 does NOT hold for U (Section 8.2.10: the prediction for U at
size m is FRRhat(tauhat_1; m) of 8.2.3 with the exact hypergeometric bhat; the band is the 95% two-sample
bootstrap interval of observed minus predicted; the law fails at a size if that interval excludes 0; F5 holds
if the law fails at more than one of 3x, 10x, 30x, 100x).

World: docs/research/amendment2/statcritic/world.py (A, B, S), unchanged. Calibration rows exactly as
synth/est_oc.py (cal_rows). Held-out: world.sample_split generalised to nested sizes 3x, 10x, 30x, 100x.
Synthetic data only; nothing is read from disk.
"""
import os
import sys

import numpy as np
from numpy.typing import NDArray
from scipy import special

HERE = os.path.dirname(os.path.abspath(__file__))
AM2 = os.path.dirname(os.path.dirname(HERE))          # docs/research/amendment2
sys.path.insert(0, os.path.join(AM2, "statcritic"))
sys.path.insert(0, AM2)
import world as W  # noqa: E402

ALPHA = 0.05
ALPHA_SECONDARY = 0.10                                # only for the guard count of 8.2.3
N0 = W.N0                                             # 490
NQ_DEV, R_DEV, L_TOP = 199, 194, 21
NQ_HO, ROWS_HO = 301, 5
P_EVAL = 120_000                                      # held-out pool, as the 8.2.6 table
SIZES_C = (10, 100)
SIZES_U = (3, 10, 30, 100)
N_Q_ITEMS = R_DEV * N0                                # n_q of 8.2.3 (constant in the simulation)
BAND_LO, BAND_HI = 0.025, 0.075
L_POOL = 3000                                         # top pool items kept per question (700 in world.py)
TOP_ROWS_FOR_TAU1 = 8000                              # rows scanned for the bootstrap tauhat_1*
WORLD_CODE = {"A": 1, "B": 2, "S": 3}


def cal_rows(rng: np.random.Generator, sb: float, sw: float, L: int = L_TOP) -> tuple[NDArray, NDArray]:
    """Exactly synth/est_oc.py cal_rows: 199 dev questions x 194 foreign haystacks at N0, top-L per row
    (L = 21 as in est_oc; a larger L only for the truncation diagnostic)."""
    mu = sb * rng.standard_normal((NQ_DEV, 1)); w = sw * rng.standard_normal((NQ_DEV, R_DEV))
    E = rng.standard_exponential((NQ_DEV, R_DEV, L)); G = np.cumsum(E, axis=2)
    S = G[..., -1] + rng.gamma(N0 + 1 - L, size=(NQ_DEV, R_DEV))
    z = -special.ndtri(G / S[..., None])            # top-L of N0 iid N(0,1), descending
    top = (mu[..., None] + w[..., None] + z).reshape(-1, L)
    q = np.repeat(np.arange(NQ_DEV), R_DEV)
    return top, q


def bhat_table(m: int, kmax: int) -> NDArray:
    """bhat(K; m) of 8.2.3 for K = 0..kmax: prod_{i<K} max(0, 1 - d/(n_q - N0 - i)), d = (m-1) N0."""
    d = (m - 1) * N0
    f = np.maximum(1.0 - d / (N_Q_ITEMS - N0 - np.arange(kmax, dtype=float)), 0.0)
    with np.errstate(divide="ignore"):
        return np.concatenate([[1.0], np.exp(np.cumsum(np.log(f)))])


def multinomial_weights(rng: np.random.Generator, n_boot: int, n_ids: int) -> NDArray:
    """(n_boot, n_ids) multiplicities of n_ids ids drawn with replacement, one row per resample."""
    idx = rng.integers(0, n_ids, (n_boot, n_ids))
    flat = (idx + n_ids * np.arange(n_boot)[:, None]).ravel()
    return np.bincount(flat, minlength=n_boot * n_ids).reshape(n_boot, n_ids)


class Calib:
    """Calibration rows of one draw; question q owns rows q*R_DEV .. (q+1)*R_DEV-1; top holds the stored ranks
    (21 in the procedure; K_q counts only stored scores, as in 8.2.3)."""

    def __init__(self, top: NDArray, q: NDArray) -> None:
        self.top = top
        s1 = top[:, 0]
        self.zlast = top[:, -1]                                                # lowest stored rank
        self.s1q = np.sort(s1.reshape(NQ_DEV, R_DEV), axis=1)                  # ascending, per question
        self.zq = np.sort(top.reshape(NQ_DEV, R_DEV * top.shape[1]), axis=1)  # ascending, per question
        self.allz = np.sort(top.ravel())                                       # every calibration score
        order = np.argsort(-s1, kind="stable")
        self.s1_desc, self.q_desc = s1[order], q[order]
        self.b = {m: bhat_table(m, R_DEV * top.shape[1]) for m in (1,) + SIZES_U}

    def counts(self, t: NDArray | float) -> tuple[NDArray, NDArray]:
        """A[q, j] = rows of q with s1 <= t_j; K[q, j] = top-21 scores of q above t_j (8.2.3 K_q)."""
        t = np.atleast_1d(np.asarray(t, dtype=float))
        A = np.empty((NQ_DEV, t.size), np.int64); K = np.empty((NQ_DEV, t.size), np.int64)
        nz = self.zq.shape[1]
        for j in range(NQ_DEV):
            A[j] = np.searchsorted(self.s1q[j], t, side="right")
            K[j] = nz - np.searchsorted(self.zq[j], t, side="right")
        return A, K

    def frr_hat(self, t: NDArray | float, ms: tuple[int, ...], w: NDArray | None = None) -> dict[int, NDArray]:
        """FRRhat(t; m) of 8.2.3 for each m in ms, at thresholds t (T,); w (T, NQ) question multiplicities
        of a resample (per-question weighting: mean over the multiset of questions of the per-question
        row mean), or None for the full set."""
        A, K = self.counts(t)
        out = {}
        for m in ms:
            term = (A / R_DEV) * self.b[m][K]                                  # (NQ, T)
            if w is None:
                out[m] = 1.0 - term.mean(axis=0)
            else:
                out[m] = 1.0 - np.einsum("tq,qt->t", w, term) / w.sum(axis=1)
        return out

    def tau_exact(self, m: int, alpha: float = ALPHA) -> float:
        """8.2.3 rule: the smallest calibration score z_{j,i} (i <= 21, any row) with FRRhat(t; m) <= alpha.
        FRRhat does not increase in t, so a bisection over the sorted scores finds it exactly."""
        z = self.allz
        f = lambda i: self.frr_hat(z[i], (m,))[m][0]
        lo, hi = 0, z.size - 1
        if f(hi) > alpha:
            raise RuntimeError("no calibration score meets the condition")
        if f(lo) <= alpha:
            return float(z[lo])
        while hi - lo > 1:                                                     # f(lo) > alpha >= f(hi)
            mid = (lo + hi) // 2
            if f(mid) <= alpha:
                hi = mid
            else:
                lo = mid
        return float(z[hi])

    def tau1_weighted(self, w: NDArray, alpha: float = ALPHA) -> NDArray:
        """tauhat_1 for each resample (rows of w, question multiplicities): the smallest s1 of a drawn row with
        weighted share of rows strictly above <= alpha (8.2.3 rule at m = 1, per-question weighting with
        R_q constant). w = ones((1, NQ)) gives the full-set tauhat_1."""
        M = TOP_ROWS_FOR_TAU1
        v = w[:, self.q_desc[:M]]                                              # (T, M) row weights
        inc = np.cumsum(v, axis=1)
        above = inc - v                                                        # weight strictly above
        lim = alpha * R_DEV * w.sum(axis=1)[:, None]
        if np.any(inc[:, -1] <= lim[:, 0]):
            raise RuntimeError("TOP_ROWS_FOR_TAU1 too small")
        ok = (above <= lim) & (v > 0)
        k = M - 1 - np.argmax(ok[:, ::-1], axis=1)                             # last admissible row
        return self.s1_desc[k]


def sample_heldout(rng: np.random.Generator, sb: float, sw: float, nq: int = NQ_HO, rows: int = ROWS_HO,
                   P: int = P_EVAL, sizes: tuple[int, ...] = SIZES_U, L: int = L_POOL) -> tuple[dict[int, NDArray], int]:
    """world.sample_split generalised to nested sizes: each pool item is in the memory of size m with
    probability f_m = (m-1) N0 / P, nested through one uniform per pool item (item in at size m iff its
    uniform < f_m). Only the first included item among the question's top-L pool items matters, so the chain
    of first indices is drawn directly: at the next smaller size the same item stays with probability
    f_small / f_big, otherwise the next one is a fresh geometric(f_small) further on. Returns s(1) per size
    (1 = base haystack at N0) and the count of memories whose first index ran past L."""
    mu = sb * rng.standard_normal(nq)
    w = sw * rng.standard_normal((nq, rows))
    base = mu[:, None] + w + W.max_normal(rng, N0, (nq, rows))
    top = W.pool_top(rng, mu, np.sqrt(1 + sw**2), P, L)
    f = {m: (m - 1) * N0 / P for m in sizes}
    desc = sorted(sizes, reverse=True)
    cur = rng.geometric(f[desc[0]], (nq, rows)) - 1
    idx = {desc[0]: cur}
    for big, small in zip(desc[:-1], desc[1:]):
        same = rng.random((nq, rows)) < f[small] / f[big]
        cur = np.where(same, cur, cur + rng.geometric(f[small], (nq, rows)))
        idx[small] = cur
    qq = np.arange(nq)[:, None]
    s = {1: base}
    trunc = 0
    for m in sizes:
        s[m] = np.maximum(base, top[qq, np.minimum(idx[m], L - 1)])
        trunc += int((idx[m] >= L).sum())
    return s, trunc


def f5_bootstrap(cal: Calib, s_ho: dict[int, NDArray], rng: np.random.Generator, n_boot: int,
                 alpha: float = ALPHA) -> dict[int, tuple[float, float, bool]]:
    """Two-sample bootstrap of observed minus predicted for U (8.2.10). Returns per size the 2.5 and 97.5
    percentiles and whether the interval excludes 0."""
    wd = multinomial_weights(rng, n_boot, NQ_DEV)
    wh = multinomial_weights(rng, n_boot, NQ_HO)
    tstar = cal.tau1_weighted(wd, alpha)
    pred = cal.frr_hat(tstar, SIZES_U, wd)
    out = {}
    for m in SIZES_U:
        cnt = (s_ho[m][:, :, None] > tstar[None, None, :]).sum(axis=1)       # (NQ_HO, B)
        obs = np.einsum("bq,qb->b", wh, cnt) / (wh.sum(axis=1) * ROWS_HO)
        lo, hi = np.percentile(obs - pred[m], [2.5, 97.5])
        out[m] = (float(lo), float(hi), bool(lo > 0 or hi < 0))
    return out


def one_draw(sb: float, sw: float, rng_data: np.random.Generator, rng_boot: np.random.Generator,
             n_boot: int) -> dict[str, float | int | bool]:
    """One calibration draw + one held-out split + the F5 bootstrap. Returns a flat dict of numbers."""
    top, q = cal_rows(rng_data, sb, sw)
    cal = Calib(top, q)
    ones = np.ones((1, NQ_DEV), np.int64)
    tau = {m: cal.tau_exact(m) for m in SIZES_C}
    tau1 = float(cal.tau1_weighted(ones)[0])
    tau1_sec = float(cal.tau1_weighted(ones, ALPHA_SECONDARY)[0])
    pred = {m: float(v[0]) for m, v in cal.frr_hat(np.array([tau1]), SIZES_U).items()}
    s, trunc = sample_heldout(rng_data, sb, sw)
    r = {"tau1": tau1, "tau10": tau[10], "tau100": tau[100], "tau1_a10": tau1_sec, "trunc": trunc}
    for name, t in (("tau1", tau1), ("tau10", tau[10]), ("tau100", tau[100]), ("tau1_a10", tau1_sec)):
        r[f"guard_rows_{name}"] = int((cal.zlast > t).sum())                  # rows with z_{j,21} > t
    for m in SIZES_C:
        r[f"C_obs{m}"] = float((s[m] > tau[m]).mean())
        r[f"C_pop{m}"] = W.frr(tau[m], m, sb, sw)
    for m in (1,) + SIZES_U:
        r[f"U_obs{m}"] = float((s[m] > tau1).mean())
        r[f"U_pop{m}"] = W.frr(tau1, m, sb, sw)
    for m in SIZES_U:
        r[f"U_pred{m}"] = pred[m]
    for m, (lo, hi, fail) in f5_bootstrap(cal, s, rng_boot, n_boot).items():
        r[f"F5_lo{m}"], r[f"F5_hi{m}"], r[f"F5_fail{m}"] = lo, hi, fail
    return r
