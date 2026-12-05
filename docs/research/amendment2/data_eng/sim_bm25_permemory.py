"""SIMULATED: BM25 with per-memory corpus statistics against Proposition 3. No real text.

Synthetic corpus: Zipf(1.0) vocabulary of 50,000 terms, the 30 most frequent removed as
stopwords, document lengths a 50/50 mixture of lognormals (medians 20 and 150 tokens),
roughly the dev word-length profile (median 76, p90 402). Queries: 2 terms from ranks
30-300 and 3 log-uniform from ranks 300-30,000. BM25: Lucene IDF ln(1+(N-df+.5)/(df+.5)),
k1 = 1.2, b = 0.75, query terms as a set.

Two variants: 'memory' recomputes N, df and avgdl on every memory (the pinned rule);
'frozen' computes them once on the whole pool (statistics fixed in N).
For each: tau calibrated to pooled FRR 0.05 at N0; observed FRR at 10x and 100x; the
Proposition 3 prediction 1 - mean_q Fhat_q(tau)^N from N0 item scores; and the
homogeneous ceiling 1 - 0.95^m. Also tie and zero-score statistics of the top 21.
Output of the run: sim_bm25_permemory.json (same directory).
"""

from __future__ import annotations

import json
import sys

import numpy as np

RNG = np.random.default_rng(20261205)
V = 50_000
STOP = 30
P = 87_000
N0 = 489
K1, B = 1.2, 0.75
Q = 120
DRAWS = {1: 200, 10: 50, 100: 16}
ALPHA = 0.05


def build_pool():
    ranks = np.arange(1, V + 1)
    prob = 1.0 / ranks
    prob /= prob.sum()
    short = RNG.lognormal(np.log(20), 0.7, P // 2)
    long_ = RNG.lognormal(np.log(150), 0.7, P - P // 2)
    lengths = np.clip(np.concatenate([short, long_]), 1, 800).astype(int)
    RNG.shuffle(lengths)
    tokens = RNG.choice(V, size=int(lengths.sum()), p=prob)
    keep = tokens >= STOP
    doc = np.repeat(np.arange(P), lengths)
    dl = np.bincount(doc[keep], minlength=P)
    return tokens, doc, keep, dl


def queries():
    out = []
    for _ in range(Q):
        common = RNG.choice(np.arange(30, 300), 2, replace=False)
        rare = np.unique(np.exp(RNG.uniform(np.log(300), np.log(30_000), 3)).astype(int))
        out.append(np.unique(np.concatenate([common, rare])))
    return out


def tf_matrix(tokens, doc, keep, qs):
    terms = np.unique(np.concatenate(qs))
    col = np.full(V, -1)
    col[terms] = np.arange(terms.size)
    sel = keep & (col[tokens] >= 0)
    tf = np.zeros((P, terms.size), dtype=np.int32)
    np.add.at(tf, (doc[sel], col[tokens[sel]]), 1)
    return tf, col


def bm25(tf_q, dl, n_docs, df, avgdl):
    idf = np.log1p((n_docs - df + 0.5) / (df + 0.5))
    norm = K1 * (1 - B + B * dl / avgdl)
    return (idf * tf_q * (K1 + 1) / (tf_q + norm[:, None])).sum(axis=1)


def run():
    tokens, doc, keep, dl = build_pool()
    qs = queries()
    tf, col = tf_matrix(tokens, doc, keep, qs)
    pool_df = (tf > 0).sum(axis=0)
    pool_avgdl = dl.mean()
    res = {}
    for variant in ("memory", "frozen"):
        tops = {m: [] for m in DRAWS}
        n0_items = []
        for q in qs:
            c = col[q]
            tq = tf[:, c]
            per_m = {}
            items_q = []
            for m, draws in DRAWS.items():
                rows = []
                for _ in range(draws):
                    idx = RNG.choice(P, m * N0, replace=False)
                    t = tq[idx]
                    if variant == "memory":
                        s = bm25(t, dl[idx], idx.size, (t > 0).sum(axis=0), dl[idx].mean())
                    else:
                        s = bm25(t, dl[idx], P, pool_df[c], pool_avgdl)
                    if m == 1:
                        items_q.append(s)
                    rows.append(-np.sort(-s)[:21])
                per_m[m] = np.array(rows)
            for m in DRAWS:
                tops[m].append(per_m[m])
            n0_items.append(np.concatenate(items_q))
        s1_n0 = np.concatenate([t[:, 0] for t in tops[1]])
        ordered = np.sort(s1_n0)
        allowed = int(np.floor(ALPHA * s1_n0.size))
        cand = np.unique(ordered)
        above = ordered.size - np.searchsorted(ordered, cand, side="right")
        tau = float(cand[np.argmax(above <= allowed)])
        out = {"tau": tau}
        for m in DRAWS:
            s1 = np.concatenate([t[:, 0] for t in tops[m]])
            fhat = np.array([(x <= tau).mean() for x in n0_items])
            pred = 1.0 - np.mean(fhat ** (m * N0))
            all_top = np.concatenate(tops[m])
            out[f"{m}x"] = {
                "observed_frr": float((s1 > tau).mean()),
                "prop3_het_prediction": float(pred),
                "homogeneous_ceiling": float(1 - (1 - (s1_n0 > tau).mean()) ** m),
                "frac_rows_s21_zero": float((all_top[:, 20] == 0).mean()),
                "frac_rows_s1_tie_s2": float((all_top[:, 0] == all_top[:, 1]).mean()),
                "frac_rows_any_tie_top21": float(
                    (np.diff(all_top, axis=1) == 0).any(axis=1).mean()
                ),
                "median_s1": float(np.median(s1)),
            }
        res[variant] = out
    return res


if __name__ == "__main__":
    json.dump(run(), sys.stdout, indent=2)
