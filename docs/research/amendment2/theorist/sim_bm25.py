"""SIMULATED BM25 on synthetic Zipf text (no real text). Checks whether Prop 3 (and the Sidak
correction) holds when corpus statistics are (i) frozen from a fixed reference corpus, or
(ii) recomputed from each memory at each size (IDF, N, avgdl move with N).
Null: query terms are drawn independently of the documents.
"""
import numpy as np
from scipy import sparse

import sys
rng = np.random.default_rng(int(sys.argv[1]))
N_EVAL_MEM = int(sys.argv[2])
V, ZIPF, MEANLEN, QLEN, QMINRANK = 30_000, 1.07, 24, 6, 50
N0, MS = 200, (10, 100)
ALPHA, K1, B = 0.05, 1.2, 0.75
pz = 1.0 / np.arange(1, V + 1) ** ZIPF
pz /= pz.sum()
cdf = np.cumsum(pz)
qp = pz.copy(); qp[:QMINRANK] = 0; qp /= qp.sum(); qcdf = np.cumsum(qp)

def docs(n):
    lens = 1 + rng.poisson(MEANLEN, n)
    toks = np.minimum(np.searchsorted(cdf, rng.random(lens.sum())), V - 1)
    rows = np.repeat(np.arange(n), lens)
    X = sparse.csr_matrix((np.ones_like(toks, dtype=np.float32), (rows, toks)), shape=(n, V))
    X.sum_duplicates()
    return X.tocsc(), lens

def queries(n):
    t = np.minimum(np.searchsorted(qcdf, rng.random((n, QLEN))), V - 1)
    return [np.unique(r) for r in t]

def idf(N, df):
    return np.log1p((N - df + 0.5) / (df + 0.5))

REF_N = 200_000
Xr, lr = docs(REF_N)
REF_DF = np.asarray((Xr > 0).sum(axis=0)).ravel()
REF_AVGDL = lr.mean()
del Xr

def top_scores(X, lens, qs, n, frozen):
    """Top BM25 score among the first n docs, for each query."""
    Xn = X[:n]
    L = lens[:n]
    if frozen:
        avgdl, idfs = REF_AVGDL, idf(REF_N, REF_DF)
    else:
        avgdl = L.mean()
        df = np.asarray((Xn > 0).sum(axis=0)).ravel()
        idfs = idf(n, df)
    norm = K1 * (1 - B + B * L / avgdl)
    out = np.empty(len(qs))
    for i, q in enumerate(qs):
        tf = Xn[:, q].toarray()
        s = (tf * (K1 + 1) / (tf + norm[:, None])) @ idfs[q]
        out[i] = s.max()
    return out

def run(frozen):
    # calibration at N0: 2,000 memories x 50 queries = 100,000 pairs
    cal = []
    for _ in range(2000):
        X, lens = docs(N0)
        cal.append(top_scores(X, lens, queries(50), N0, frozen))
    cal = np.concatenate(cal)
    n = cal.size
    def thr(level):
        j = int(np.floor((n + 1) * level))
        return np.partition(cal, n - j)[n - j]
    taus = {"tau_1": thr(ALPHA)}
    for m in MS:
        taus[f"tau_{m}(Sidak)"] = thr(1 - (1 - ALPHA) ** (1 / m))
    # evaluation: 150 nested memories of 100*N0 docs x 20 fresh queries = 3,000 pairs
    # precise N0 rate of each threshold on 200,000 fresh N0 pairs
    n0 = np.concatenate([top_scores(*docs(N0), queries(50), N0, frozen) for _ in range(4000)])
    ev = {1: [], 10: [], 100: []}
    for _ in range(N_EVAL_MEM):
        X, lens = docs(100 * N0)
        qs = queries(20)
        for m in (1, 10, 100):
            ev[m].append(top_scores(X, lens, qs, m * N0, frozen))
    ev = {m: np.concatenate(v) for m, v in ev.items()}
    label = "frozen statistics" if frozen else "per-memory statistics"
    print(f"\n[{label}] calibration pairs {n}, evaluation pairs {ev[1].size}")
    for name, t in taus.items():
        f0 = np.mean(n0 > t)
        line = f"  {name:16s} tau={t:7.3f}  N0 rate (200k fresh pairs) {f0:.5f}"
        for m in MS:
            fm = np.mean(ev[m] > t)
            se = np.sqrt(fm * (1 - fm) / ev[m].size)
            ceil = 1 - (1 - f0) ** m
            line += f" | {m}x FRR {fm:.4f} (se {se:.4f}) ceiling {ceil:.4f}"
        print(line)
    # mean shift of the max with N (location drift of the null)
    print("  mean top score: N0 %.3f, 10x %.3f, 100x %.3f" % (ev[1].mean(), ev[10].mean(), ev[100].mean()))

run(frozen=sys.argv[3] == 'frozen')
