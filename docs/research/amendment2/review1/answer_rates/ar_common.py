"""Shared code: answer-rate predictions for the review of Section 8.2.14 (review 1).

Development rows only: research/abstention/results/step2/rows.csv.gz (bge-small, the 995
I-a and 188 Category III memories at N0 and 10x). No embedding, no encoder, no corpus
text, no held-out question, no LoCoMo. Every random draw comes from a seed the caller
logs.

Definitions (PROPOSAL.md 8.2.4 and 8.2.6):
- strict = fraction of Category III memories on which the rule fires and the top item is
  evidence; plain = fraction on which it fires.
- C stand-in at a size: the top-score threshold with at most `allowance` of the 995 I-a
  rows at that size strictly above it (matched rule of 8.1, in-sample). Main allowance
  floor(0.05 * 995) = 49.
- matched margin / matched gap: fitted on the same I-a rows, at most as many fires as C
  (matched rule of 8.1); the gap uses R_k (k=20, j=1), an undefined R_k never fires.
- deployed margin: matched at N0 on the 995 I-a N0 rows at 49 (FRR 0.05), carried.
- deployed gap: p_k <= 0.05 (k=20, j=1), label-free.

Growth model (independent-growth form of 8.2.2): added items are null items of the
question's growth pool. Per question q, the cutoff c_q is the largest s21 of the
question's five I-a rows at the source size, so the count K_q of items above it is
exact; the number of added items above c_q is Binomial(n_added, K_q / n_q), n_q being
the items in those five rows; their values come from a tail model fitted to the
exceedances (GPD with a shape pooled over questions and a per-question scale;
exponential with a per-question scale; or the empirical exceedances). The top-21 at the
target size is the top 21 of the row's own top-21 and the added items above c_q.
"""

from __future__ import annotations

import math
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from numpy.typing import NDArray

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[4]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from research.abstention.experiments.common import read_csv_gz  # noqa: E402
from research.abstention.experiments.step2_analysis import J, K, matched_threshold  # noqa: E402
from research.abstention.experiments.step2_pilot import table_from_rows  # noqa: E402
from research.abstention.stats import block_pvalue, block_statistic  # noqa: E402

FloatArray = NDArray[np.float64]
IntArray = NDArray[np.int64]
BoolArray = NDArray[np.bool_]

ROWS_PATH = REPO_ROOT / "research" / "abstention" / "results" / "step2" / "rows.csv.gz"
TOP = K + 1
ALPHA = 0.05
N_IA = 995
ALLOW_MAIN = math.floor(ALPHA * N_IA)  # 49
ALLOW_SENS_10X = round(0.057 * N_IA)  # 57 fires = FRR 0.0573, nearest to 0.057
ALLOW_SENS_100X = round(0.062 * N_IA)  # 62 fires = FRR 0.0623, nearest to 0.062
ALLOWANCES = (ALLOW_MAIN, ALLOW_SENS_10X, ALLOW_SENS_100X)
DRIFT_ALLOW = 9  # the pilot's 9-of-995 top-score threshold (8.2.13)
CLUSTER_SEED = 20261206
RESAMPLES = 2000
HELDOUT_SCALE = math.sqrt(199 / 301)
XI_GRID = np.round(np.arange(-0.60, 0.60001, 0.01), 2)
SIGMA_GRID_POINTS = 160
GOLDEN_STEPS = 60
MODELS = ("gpd", "exp", "emp")


# ----------------------------------------------------------------------------- data


@dataclass(frozen=True)
class Memories:
    """The 1,183 development memories (995 I-a then 188 III) at N0 and 10x."""

    questions: tuple[str, ...]
    is_ia: BoolArray
    question: IntArray
    top_n0: FloatArray
    top_10x: FloatArray
    ev_n0: BoolArray
    ev_10x: BoolArray
    items_n0: IntArray
    items_10x: IntArray

    @property
    def ia(self) -> IntArray:
        return np.flatnonzero(self.is_ia)

    @property
    def iii(self) -> IntArray:
        return np.flatnonzero(~self.is_ia)

    def groups(self, ia: bool) -> list[IntArray]:
        mask = self.is_ia if ia else ~self.is_ia
        return [np.flatnonzero(mask & (self.question == q)) for q in range(len(self.questions))]


def load_memories(path: Path = ROWS_PATH) -> Memories:
    rows = read_csv_gz(path)
    table = table_from_rows(rows)
    haystack = np.array([r["haystack_id"] for r in rows])
    items = np.array([int(r["items"]) for r in rows], dtype=np.int64)
    index = {
        (str(table.category[i]), str(table.query_id[i]), str(haystack[i]), str(table.size[i])): i
        for i in range(len(rows))
    }
    keys = sorted({(c, q, h) for (c, q, h, _s) in index if c in ("I-a", "III")},
                  key=lambda k: (k[0] != "I-a", k[1], k[2]))
    n0 = np.array([index[(c, q, h, "N0")] for c, q, h in keys])
    tx = np.array([index[(c, q, h, "10x")] for c, q, h in keys])
    questions = tuple(sorted({q for _c, q, _h in keys}))
    position = {q: i for i, q in enumerate(questions)}
    memories = Memories(
        questions=questions,
        is_ia=np.array([c == "I-a" for c, _q, _h in keys]),
        question=np.array([position[q] for _c, q, _h in keys], dtype=np.int64),
        top_n0=table.top[n0],
        top_10x=table.top[tx],
        ev_n0=table.top_is_evidence[n0],
        ev_10x=table.top_is_evidence[tx],
        items_n0=items[n0],
        items_10x=items[tx],
    )
    assert memories.ia.size == N_IA and memories.iii.size == 188 and len(questions) == 199
    assert all(g.size == 5 for g in memories.groups(ia=True))
    return memories


# ----------------------------------------------------------------------------- readings


@dataclass(frozen=True)
class Fixed:
    """Thresholds carried from N0 (refitted per resample unless frozen), and frozen C."""

    deployed_margin: float
    u_tau: float
    drift_tau: float
    c_tau: Mapping[int, float] | None = None


def fixed_from_n0(top_n0_ia: FloatArray) -> Fixed:
    s1 = top_n0_ia[:, 0]
    margin = top_n0_ia[:, 0] - top_n0_ia[:, 1]
    return Fixed(
        deployed_margin=matched_threshold(margin, ALLOW_MAIN),
        u_tau=matched_threshold(s1, ALLOW_MAIN),
        drift_tau=matched_threshold(s1, DRIFT_ALLOW),
    )


@dataclass(frozen=True)
class Stats:
    s1: FloatArray
    margin: FloatArray
    gap_stat: FloatArray  # R_k with undefined values as -inf (never fires)
    p_value: FloatArray   # NaN where undefined (never <= alpha)


def stats_of(top: FloatArray) -> Stats:
    statistic = block_statistic(top, k=K, j=J)
    return Stats(
        s1=top[:, 0],
        margin=top[:, 0] - top[:, 1],
        gap_stat=np.where(np.isnan(statistic), -np.inf, statistic),
        p_value=block_pvalue(statistic, k=K, j=J),
    )


def _rates(prefix: str, ia_fire: BoolArray, iii_fire: BoolArray, ev: BoolArray) -> dict[str, float]:
    return {
        f"{prefix}_frr": float(ia_fire.mean()),
        f"{prefix}_strict": float((iii_fire & ev).mean()),
        f"{prefix}_plain": float(iii_fire.mean()),
    }


def readings(ia_top: FloatArray, iii_top: FloatArray, iii_ev: BoolArray, fixed: Fixed,
             allowances: Sequence[int] = ALLOWANCES) -> dict[str, float]:
    """Every reading at one size, from the I-a and III top-21 at that size."""
    ia, iii = stats_of(ia_top), stats_of(iii_top)
    out: dict[str, float] = {}
    for a in allowances:
        tau_c = (fixed.c_tau or {}).get(a, matched_threshold(ia.s1, a))
        c_ia = ia.s1 > tau_c
        fires = int(c_ia.sum())
        out[f"C@{a}_tau"] = tau_c
        out.update(_rates(f"C@{a}", c_ia, iii.s1 > tau_c, iii_ev))
        tau_m = matched_threshold(ia.margin, fires)
        out[f"mm@{a}_tau"] = tau_m
        out.update(_rates(f"mm@{a}", ia.margin > tau_m, iii.margin > tau_m, iii_ev))
        r = matched_threshold(ia.gap_stat, fires)
        out[f"mg@{a}_r"] = r
        out.update(_rates(f"mg@{a}", ia.gap_stat > r, iii.gap_stat > r, iii_ev))
        for kind in ("strict", "plain"):
            out[f"dC-mm@{a}_{kind}"] = out[f"C@{a}_{kind}"] - out[f"mm@{a}_{kind}"]
            out[f"dC-mg@{a}_{kind}"] = out[f"C@{a}_{kind}"] - out[f"mg@{a}_{kind}"]
    out.update(_rates("dm", ia.margin > fixed.deployed_margin, iii.margin > fixed.deployed_margin,
                      iii_ev))
    out.update(_rates("dg", ia.p_value <= ALPHA, iii.p_value <= ALPHA, iii_ev))
    out.update(_rates("U", ia.s1 > fixed.u_tau, iii.s1 > fixed.u_tau, iii_ev))
    out["drift9_frr"] = float((ia.s1 > fixed.drift_tau).mean())
    out["iii_top_is_evidence"] = float(iii_ev.mean())
    out["ia_s1_median"] = float(np.median(ia.s1))
    out["ia_margin_median"] = float(np.median(ia.margin))
    out["dm-C@49_strict"] = out["dm_strict"] - out[f"C@{ALLOW_MAIN}_strict"]
    out["dm-C@49_plain"] = out["dm_plain"] - out[f"C@{ALLOW_MAIN}_plain"]
    return out


# ----------------------------------------------------------------------------- tails


@dataclass(frozen=True)
class TailData:
    """Per question: cutoff c_q, exact count K_q above it, items n_q, exceedances."""

    cutoff: FloatArray
    count: IntArray
    items: IntArray
    exceed: FloatArray  # (Q, W) exceedances above c_q, descending, NaN padded


def tail_data(memories: Memories, top: FloatArray, items: IntArray) -> TailData:
    groups = memories.groups(ia=True)
    cutoffs, counts, totals, values = [], [], [], []
    for rows in groups:
        block = top[rows]
        cutoff = float(block[:, TOP - 1].max())
        above = block[block > cutoff]
        cutoffs.append(cutoff)
        counts.append(above.size)
        totals.append(int(items[rows].sum()))
        values.append(np.sort(above - cutoff)[::-1])
    width = max(v.size for v in values)
    exceed = np.full((len(groups), width), np.nan)
    for q, v in enumerate(values):
        exceed[q, : v.size] = v
    return TailData(np.array(cutoffs), np.array(counts, dtype=np.int64),
                    np.array(totals, dtype=np.int64), exceed)


@dataclass(frozen=True)
class GpdProfile:
    """Per-question profile log-likelihood and scale MLE at every shape on XI_GRID."""

    xi: FloatArray
    loglik: FloatArray  # (Q, G)
    sigma: FloatArray   # (Q, G)


def _gpd_loglik(y: FloatArray, mask: BoolArray, count: IntArray, xi: float,
                sigma: FloatArray) -> FloatArray:
    """GPD log-likelihood of each question's exceedances at scales sigma (Q, S)."""
    s = sigma[:, :, None]
    yy = np.where(mask, y, 0.0)[:, None, :]
    with np.errstate(divide="ignore", invalid="ignore"):
        if xi == 0.0:
            terms = -yy / s
            valid = np.ones(sigma.shape, dtype=bool)
        else:
            z = 1.0 + xi * yy / s
            ok = (z > 0) | ~mask[:, None, :]
            terms = -(1.0 + 1.0 / xi) * np.log(np.where(ok, np.where(mask[:, None, :], z, 1.0), 1.0))
            valid = ok.all(axis=2)
    total = -count[:, None] * np.log(sigma) + np.where(mask[:, None, :], terms, 0.0).sum(axis=2)
    return np.where(valid, total, -np.inf)


def _profile_one(tail: TailData, xi: float) -> tuple[FloatArray, FloatArray]:
    mask = ~np.isnan(tail.exceed)
    y = np.where(mask, tail.exceed, 0.0)
    ymax = np.nanmax(tail.exceed, axis=1)
    ymean = np.nanmean(tail.exceed, axis=1)
    if xi == 0.0:
        sigma = ymean
        return _gpd_loglik(y, mask, tail.count, xi, sigma[:, None])[:, 0], sigma
    low = np.log(-xi * ymax * (1 + 1e-9)) if xi < 0 else np.log(ymean * 1e-3)
    high = np.log(ymean * 50.0)
    grid = low[:, None] + (high - low)[:, None] * np.linspace(0, 1, SIGMA_GRID_POINTS)[None, :]
    ll = _gpd_loglik(y, mask, tail.count, xi, np.exp(grid))
    best = np.argmax(ll, axis=1)
    rows = np.arange(grid.shape[0])
    a = grid[rows, np.maximum(best - 1, 0)]
    b = grid[rows, np.minimum(best + 1, SIGMA_GRID_POINTS - 1)]
    ratio = (math.sqrt(5) - 1) / 2
    for _ in range(GOLDEN_STEPS):
        c = b - ratio * (b - a)
        d = a + ratio * (b - a)
        fc = _gpd_loglik(y, mask, tail.count, xi, np.exp(c)[:, None])[:, 0]
        fd = _gpd_loglik(y, mask, tail.count, xi, np.exp(d)[:, None])[:, 0]
        left = fc >= fd
        b = np.where(left, d, b)
        a = np.where(left, a, c)
    u = (a + b) / 2
    final = _gpd_loglik(y, mask, tail.count, xi, np.exp(u)[:, None])[:, 0]
    grid_best = ll[rows, best]
    use_grid = grid_best > final
    return np.where(use_grid, grid_best, final), np.exp(np.where(use_grid, grid[rows, best], u))


def gpd_profile(tail: TailData) -> GpdProfile:
    pairs = [_profile_one(tail, float(xi)) for xi in XI_GRID]
    return GpdProfile(XI_GRID.astype(float), np.stack([p[0] for p in pairs], axis=1),
                      np.stack([p[1] for p in pairs], axis=1))


@dataclass(frozen=True)
class TailModel:
    kind: str
    xi: float
    sigma: FloatArray
    cutoff: FloatArray
    rate: FloatArray
    exceed: FloatArray
    count: IntArray


def fit_model(kind: str, tail: TailData, profile: GpdProfile | None,
              weights: FloatArray | None = None) -> TailModel:
    """Fit on the questions with positive weight (bootstrap multiplicities)."""
    w = np.ones(tail.count.size) if weights is None else weights
    rate = tail.count / tail.items
    if kind == "gpd":
        assert profile is not None
        idx = int(np.argmax(w @ np.where(w[:, None] > 0, profile.loglik, 0.0)))
        xi, sigma = float(profile.xi[idx]), profile.sigma[:, idx]
    elif kind == "exp":
        xi, sigma = 0.0, np.nanmean(tail.exceed, axis=1)
    elif kind == "emp":
        xi, sigma = math.nan, np.full(tail.count.size, math.nan)
    else:
        raise ValueError(kind)
    return TailModel(kind, xi, sigma, tail.cutoff, rate, tail.exceed, tail.count)


def exceedance_values(model: TailModel, q: IntArray, v: FloatArray) -> FloatArray:
    """Values above c_q at upper-tail probabilities v (rows of v belong to questions q)."""
    if model.kind == "emp":
        count = model.count[q][:, None]
        idx = np.minimum((v * count).astype(np.int64), count - 1)
        y = model.exceed[q[:, None], idx]
    elif model.kind == "exp" or model.xi == 0.0:
        y = -model.sigma[q][:, None] * np.log(v)
    else:
        y = model.sigma[q][:, None] / model.xi * np.expm1(-model.xi * np.log(v))
    return model.cutoff[q][:, None] + y


@dataclass(frozen=True)
class Grown:
    top: FloatArray
    evidence: BoolArray
    incomplete: BoolArray
    added_above: IntArray


def grow(top: FloatArray, evidence: BoolArray, q: IntArray, n_added: IntArray,
         model: TailModel, rng: np.random.Generator) -> Grown:
    """One growth draw: top-21 after adding n_added null items from question q's pool."""
    n = top.shape[0]
    above = rng.binomial(n_added, model.rate[q])
    m = np.minimum(above, TOP)
    spacing = rng.standard_exponential((n, TOP))
    partial = np.cumsum(spacing, axis=1)
    rest = rng.gamma(above + 1 - m)
    last = np.where(m > 0, partial[np.arange(n), np.maximum(m - 1, 0)], 0.0)
    v = partial / (last + rest)[:, None]
    values = exceedance_values(model, q, np.clip(v, 1e-300, 1.0))
    values = np.where(np.arange(TOP)[None, :] < m[:, None], values, -np.inf)
    merged = -np.sort(-np.concatenate([top, values], axis=1), axis=1)[:, :TOP]
    stays = top[:, 0] > values[:, 0]
    own_above = (top > model.cutoff[q][:, None]).sum(axis=1)
    return Grown(merged, evidence & stays, own_above + m < TOP, above)


# ----------------------------------------------------------------------------- bootstrap


def cluster_draws(n_clusters: int, resamples: int, seed: int) -> IntArray:
    rng = np.random.default_rng(seed)
    return rng.integers(0, n_clusters, size=(resamples, n_clusters)).astype(np.int64)


def expand(draw: IntArray, groups: Sequence[IntArray]) -> IntArray:
    return np.concatenate([groups[int(c)] for c in draw]).astype(np.int64)


def mean_of(samples: Sequence[Mapping[str, float]]) -> dict[str, float]:
    keys = samples[0].keys()
    return {k: float(np.mean([s[k] for s in samples])) for k in keys}


def column(samples: Sequence[Mapping[str, float]], key: str) -> FloatArray:
    return np.array([s[key] for s in samples], dtype=np.float64)


def interval(values: FloatArray) -> tuple[float, float]:
    low, high = np.nanpercentile(values, [2.5, 97.5])
    return float(low), float(high)


MAIN_KEYS = (
    "C@49_tau", "C@49_frr", "C@49_strict", "C@49_plain",
    "mm@49_tau", "mm@49_frr", "mm@49_strict", "mm@49_plain",
    "mg@49_r", "mg@49_frr", "mg@49_strict", "mg@49_plain",
    "dC-mm@49_strict", "dC-mg@49_strict", "dC-mm@49_plain", "dC-mg@49_plain",
    "dm_frr", "dm_strict", "dm_plain", "dg_frr", "dg_strict", "dg_plain",
    "dm-C@49_strict", "dm-C@49_plain",
    "U_frr", "drift9_frr", "iii_top_is_evidence", "ia_s1_median", "ia_margin_median",
)


def sens_keys(a: int) -> tuple[str, ...]:
    return tuple(f"{p}@{a}_{s}" for p in ("C", "mm", "mg") for s in ("frr", "strict", "plain")) + (
        f"dC-mm@{a}_strict", f"dC-mg@{a}_strict", f"dC-mm@{a}_plain", f"dC-mg@{a}_plain")
