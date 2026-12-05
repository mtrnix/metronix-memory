"""SIMULATED pilot-shaped table: 199 queries (188 answerable), 5 I-a rows each, N0 and 10x.
III rows: one planted related item with hardness lambda = (N-1) x, x = survival of its score."""
from __future__ import annotations
import sys, json, time
import numpy as np
from scipy import stats
sys.path.insert(0, ".")
from sim_common import top_tail_probs, isf_for, FAMILIES
import variant_rho as vr

K = 20


def planted(family, shapes, n_items, lam, rng):
    """Top 21 of (n-1) nulls plus one item whose survival probability is lam / (n - 1)."""
    fam = FAMILIES[family][0]
    isf = isf_for(fam, shapes)
    p_null = top_tail_probs(n_items - 1, rng)
    p_rel = np.minimum(lam / (n_items - 1), 0.999)[:, None]
    p = np.sort(np.concatenate([p_null, p_rel], axis=1), axis=1)[:, : K + 1]
    is_rel_top = p[:, 0] == p_rel[:, 0]
    return isf(p), is_rel_top


def build(family: str, seed: int):
    rng = np.random.default_rng(seed)
    nq, na = 199, 188
    qids = np.array([f"q{i:03d}" for i in range(nq)])
    sampler = FAMILIES[family][1]
    qshape = None if sampler is None else sampler(rng, nq)
    n0 = rng.integers(418, 602, nq)
    cat, size, qid, tops, ev = [], [], [], [], []
    for scale, label in ((1, "N0"), (10, "10x")):
        rows_q = np.repeat(np.arange(nq), 5)
        n_items = rng.integers(418, 602, rows_q.size) * scale
        sh = None if qshape is None else qshape[rows_q]
        tops.append(FAMILIES and __import__("sim_common").null_rows(family, sh, n_items, rng))
        cat += ["I-a"] * rows_q.size; size += [label] * rows_q.size; qid += list(qids[rows_q]); ev += [False] * rows_q.size
    lam = np.exp(rng.uniform(np.log(1e-3), np.log(30.0), na))   # per answerable query, fixed hardness x
    for scale, label in ((1, "N0"), (10, "10x")):
        n_items = n0[:na] * scale
        sh = None if qshape is None else qshape[:na]
        top, rel_top = planted(family, sh, n_items, lam * (n_items - 1) / (n0[:na] - 1), rng)
        tops.append(top)
        cat += ["III"] * na; size += [label] * na; qid += list(qids[:na]); ev += list(rel_top)
    return (np.array(cat), np.array(size), np.array(qid), np.concatenate(tops), np.array(ev))


if __name__ == "__main__":
    family = sys.argv[1] if len(sys.argv) > 1 else "gaussian"
    resamples = int(sys.argv[2]) if len(sys.argv) > 2 else 200
    cat, size, qid, top, ev = build(family, 11)
    draws = np.random.default_rng(5).integers(0, 199, size=(resamples, 199))
    t0 = time.time()
    out = vr.analyse(cat, size, qid, top, ev, draws)
    out["seconds"] = round(time.time() - t0, 1)
    print(family, json.dumps(out, indent=1, default=float))
