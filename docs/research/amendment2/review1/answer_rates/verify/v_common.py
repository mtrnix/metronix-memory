"""Independent re-implementation for the adversarial check of ../ (answer-rate predictions).

Imports nothing from ar_common, step2_* or research.abstention.stats: the rows are read with
gzip + csv, and the matched rule, R_k and p_k are re-implemented from PROPOSAL.md 8.1/8.2.4
and the definitions in research/abstention/stats.py docstring (D_i = i (s_i - s_{i+1}),
R_k = D_1 / mean(D_2..D_k), p = (1 + R/(k-1))^-(k-1) for j = 1).

Development rows only (research/abstention/results/step2/rows.csv.gz). No encoder, no corpus.
"""
from __future__ import annotations

import csv
import gzip
import math
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[6]
ROWS = REPO / "research" / "abstention" / "results" / "step2" / "rows.csv.gz"
K = 20
TOP = 21
ALPHA = 0.05


def load():
    with gzip.open(ROWS, "rt") as fh:
        rows = list(csv.DictReader(fh))
    cols = [f"s{i:02d}" for i in range(1, 22)]
    rec = {}
    for r in rows:
        if r["category"] not in ("I-a", "III"):
            continue
        key = (r["category"], r["query_id"], r["haystack_id"])
        rec.setdefault(key, {})[r["size"]] = (
            np.array([float(r[c]) for c in cols]), r["top_is_evidence"] == "True", int(r["items"]))
    keys = sorted(rec, key=lambda k: (k[0] != "I-a", k[1], k[2]))
    qs = sorted({k[1] for k in keys})
    qpos = {q: i for i, q in enumerate(qs)}
    out = {
        "keys": keys,
        "is_ia": np.array([k[0] == "I-a" for k in keys]),
        "q": np.array([qpos[k[1]] for k in keys]),
        "nq": len(qs),
    }
    for size, tag in (("N0", "n0"), ("10x", "10x")):
        out[f"top_{tag}"] = np.array([rec[k][size][0] for k in keys])
        out[f"ev_{tag}"] = np.array([rec[k][size][1] for k in keys])
        out[f"items_{tag}"] = np.array([rec[k][size][2] for k in keys], dtype=np.int64)
    return out


def matched(null, allowed):
    """Smallest observed null value with at most `allowed` values strictly above (rule of 8.1)."""
    v = np.sort(np.asarray(null, dtype=float))
    v = v[np.isfinite(v)] if np.isneginf(v).any() else v
    n_all = np.asarray(null).size
    for t in np.unique(v):
        if n_all - np.searchsorted(np.sort(np.asarray(null, dtype=float)), t, side="right") <= allowed:
            return float(t)
    raise RuntimeError("no threshold")


def matched_fast(null, allowed):
    o = np.sort(np.asarray(null, dtype=float))
    cand = np.unique(o)
    above = o.size - np.searchsorted(o, cand, side="right")
    return float(cand[np.argmax(above <= allowed)])


def rk(top):
    d = np.arange(1, K + 1) * (top[:, :K] - top[:, 1:K + 1])
    den = d[:, 1:K].mean(axis=1)
    with np.errstate(divide="ignore", invalid="ignore"):
        r = np.where(den > 0, d[:, 0] / den, np.nan)
    return r


def pk(r):
    with np.errstate(invalid="ignore"):
        return (1.0 + r / (K - 1)) ** (-(K - 1))


def rates(fire_ia, fire_iii, ev):
    return float(fire_ia.mean()), float((fire_iii & ev).mean()), float(fire_iii.mean())


def readings(ia_top, iii_top, ev, dm_tau, u_tau, d9_tau, allowance=49, c_tau=None):
    s1, s1i = ia_top[:, 0], iii_top[:, 0]
    mg, mgi = ia_top[:, 0] - ia_top[:, 1], iii_top[:, 0] - iii_top[:, 1]
    r, ri = rk(ia_top), rk(iii_top)
    g = np.where(np.isnan(r), -np.inf, r)
    gi = np.where(np.isnan(ri), -np.inf, ri)
    out = {}
    tc = matched_fast(s1, allowance) if c_tau is None else c_tau
    fires = int((s1 > tc).sum())
    out["C_tau"], out["C_fires"] = tc, fires
    out["C_frr"], out["C_strict"], out["C_plain"] = rates(s1 > tc, s1i > tc, ev)
    tm = matched_fast(mg, fires)
    out["mm_tau"] = tm
    out["mm_frr"], out["mm_strict"], out["mm_plain"] = rates(mg > tm, mgi > tm, ev)
    tg = matched_fast(g, fires)
    out["mg_r"] = tg
    out["mg_frr"], out["mg_strict"], out["mg_plain"] = rates(g > tg, gi > tg, ev)
    out["dm_frr"], out["dm_strict"], out["dm_plain"] = rates(mg > dm_tau, mgi > dm_tau, ev)
    p, pi = pk(r), pk(ri)
    out["dg_frr"], out["dg_strict"], out["dg_plain"] = rates(p <= ALPHA, pi <= ALPHA, ev)
    out["U_frr"] = float((s1 > u_tau).mean())
    out["drift9_frr"] = float((s1 > d9_tau).mean())
    out["iii_ev"] = float(ev.mean())
    out["ia_s1_median"] = float(np.median(s1))
    for k in ("strict", "plain"):
        out[f"dC-mm_{k}"] = out[f"C_{k}"] - out[f"mm_{k}"]
        out[f"dC-mg_{k}"] = out[f"C_{k}"] - out[f"mg_{k}"]
        out[f"dm-C_{k}"] = out[f"dm_{k}"] - out[f"C_{k}"]
    return out


def n0_fixed(top_n0_ia):
    s1 = top_n0_ia[:, 0]
    mg = top_n0_ia[:, 0] - top_n0_ia[:, 1]
    return matched_fast(mg, 49), matched_fast(s1, 49), matched_fast(s1, 9)
