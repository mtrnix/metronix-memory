"""Pre-registered readings of the Step 2 pilot (``docs/research/PROPOSAL.md``, Section 8.1).

Input: one row per scored memory, with the top ``K + 1`` scores. Output: FRR and answer
rates with cluster-bootstrap intervals, the matched-FRR comparison against the top-1
margin (F3) and the top score, I-a against I-b, and the F1-F3 decisions. Nothing here is
tuned: every constant below is the committed value.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from fractions import Fraction
from typing import Any

import numpy as np
from numpy.typing import NDArray
from scipy import stats as scipy_stats

from research.abstention.experiments.common import cell_rng
from research.abstention.stats import block_pvalue, block_statistic

K = 20
J = 1
ALPHAS = (0.01, 0.05, 0.10, 0.20)
PRIMARY_ALPHA = 0.05
DECISION_ALPHAS = (0.05, 0.10)
F1_FACTOR = 1.5
F2_FACTOR = 0.6
RHO_LIMIT = 0.80
RHO_LIMIT_EXACT = Fraction(4, 5)
RESAMPLES = 2_000
IB_FRR_LIMIT = 0.02
IB_KS_LEVEL = 0.01
SIZES = ("N0", "10x")
RATE_CELLS = (("I-a", "N0"), ("I-a", "10x"), ("I-b", "N0"), ("III", "N0"), ("III", "10x"))

FloatArray = NDArray[np.float64]
BoolArray = NDArray[np.bool_]
IndexArray = NDArray[np.intp]
Reading = dict[str, Any]


def matched_threshold(null: FloatArray, allowed: int) -> float:
    """Smallest observed null value with at most ``allowed`` null values strictly above it."""
    if allowed < 0:
        raise ValueError("allowed must be non-negative")
    ordered = np.sort(null)
    candidates = np.unique(ordered)
    above = ordered.size - np.searchsorted(ordered, candidates, side="right")
    return float(candidates[np.argmax(above <= allowed)])


def ratio(ar_gap: float, ar_baseline: float) -> float | None:
    return None if ar_baseline == 0 else ar_gap / ar_baseline


def compare_matched(
    null_fired: BoolArray,
    null_stat: FloatArray,
    answer_fired: BoolArray,
    answer_stat: FloatArray,
    answer_evidence: BoolArray,
    allowed: int | None = None,
) -> Reading:
    """Gap test against a baseline thresholded to fire on at most as many nulls."""
    allowance = int(null_fired.sum()) if allowed is None else allowed
    tau = matched_threshold(null_stat, allowance)
    baseline_fired = answer_stat > tau
    fires_gap, fires_baseline = int(answer_fired.sum()), int(baseline_fired.sum())
    ar_gap, ar_baseline = float(answer_fired.mean()), float(baseline_fired.mean())
    return {
        "gap_frr": float(null_fired.mean()),
        "tau": tau,
        "baseline_frr": float((null_stat > tau).mean()),
        "answer_fires_gap": fires_gap,
        "answer_fires_baseline": fires_baseline,
        "ar_gap": ar_gap,
        "ar_baseline": ar_baseline,
        "rho": ratio(fires_gap, fires_baseline),
        "difference": ar_gap - ar_baseline,
        "strict_gap": float((answer_fired & answer_evidence).mean()),
        "strict_baseline": float((baseline_fired & answer_evidence).mean()),
    }


def f1_holds(frr: Mapping[tuple[str, float], float]) -> bool:
    """FRR above ``1.5 alpha`` at alpha 0.05 or 0.10, at N0 or 10x."""
    return any(frr[(s, a)] > F1_FACTOR * a for s in SIZES for a in DECISION_ALPHAS)


def f2_holds(frr: Mapping[tuple[str, float], float]) -> bool:
    """FRR below ``0.6 alpha`` at both alpha 0.05 and 0.10, at N0."""
    return all(frr[("N0", a)] < F2_FACTOR * a for a in DECISION_ALPHAS)


def f3_holds(comparison: Mapping[str, Any]) -> bool:
    """``rho < 0.80``, decided exactly from the answer counts; undefined rho does not hold."""
    gap, baseline = comparison["answer_fires_gap"], comparison["answer_fires_baseline"]
    return bool(baseline > 0 and Fraction(gap, baseline) < RHO_LIMIT_EXACT)


def bootstrap_draws(n_clusters: int, resamples: int, rng: np.random.Generator) -> IndexArray:
    """Cluster indices drawn with replacement, one row per resample."""
    return rng.integers(0, n_clusters, size=(resamples, n_clusters)).astype(np.intp)


def rows_of(draw: IndexArray, groups: Sequence[IndexArray]) -> IndexArray:
    """The row indices of the drawn clusters, repeated as drawn."""
    return np.concatenate([groups[int(c)] for c in draw]).astype(np.intp)


def percentile_interval(values: FloatArray, level: float = 0.95) -> tuple[float, float]:
    """Percentile interval over the defined (non-NaN) resamples."""
    tail = 100 * (1 - level) / 2
    low, high = np.nanpercentile(values, [tail, 100 - tail])
    return float(low), float(high)


@dataclass(frozen=True)
class PilotTable:
    """Scored memories: labels per row and the top ``K + 1`` scores, decreasing."""

    category: NDArray[np.str_]
    size: NDArray[np.str_]
    query_id: NDArray[np.str_]
    top: FloatArray
    top_is_evidence: BoolArray

    @property
    def p_value(self) -> FloatArray:
        return block_pvalue(block_statistic(self.top[:, : K + 1], k=K, j=J), k=K, j=J)

    @property
    def margin(self) -> FloatArray:
        return np.asarray(self.top[:, 0] - self.top[:, 1], dtype=np.float64)

    @property
    def top_score(self) -> FloatArray:
        return np.asarray(self.top[:, 0], dtype=np.float64)

    def cell(self, category: str, size: str) -> IndexArray:
        return np.flatnonzero((self.category == category) & (self.size == size))


def _groups(table: PilotTable, rows: IndexArray, clusters: Sequence[str]) -> list[IndexArray]:
    position = {qid: i for i, qid in enumerate(clusters)}
    members: list[list[int]] = [[] for _ in clusters]
    for row in rows:
        members[position[str(table.query_id[row])]].append(int(row))
    return [np.asarray(m, dtype=np.intp) for m in members]


def _rate_reading(fired: BoolArray, groups: Sequence[IndexArray], draws: IndexArray) -> Reading:
    fires = np.array([fired[g].sum() for g in groups], dtype=np.float64)
    counts = np.array([g.size for g in groups], dtype=np.float64)
    with np.errstate(invalid="ignore", divide="ignore"):
        resampled = fires[draws].sum(axis=1) / counts[draws].sum(axis=1)
    low, high = percentile_interval(resampled)
    trials = int(counts.sum())
    return {
        "trials": trials,
        "fires": int(fires.sum()),
        "rate": fires.sum() / trials,
        "ci_low": low,
        "ci_high": high,
    }


@dataclass(frozen=True)
class Context:
    """Everything the readings share: the table, its derived columns and the resamples."""

    table: PilotTable
    p_value: FloatArray
    clusters: tuple[str, ...]
    draws: IndexArray

    @classmethod
    def build(cls, table: PilotTable, resamples: int = RESAMPLES) -> Context:
        clusters = tuple(sorted(set(table.query_id.tolist())))
        draws = bootstrap_draws(len(clusters), resamples, cell_rng("step2-bootstrap"))
        return cls(table, table.p_value, clusters, draws)

    def groups(self, category: str, size: str) -> list[IndexArray]:
        return _groups(self.table, self.table.cell(category, size), self.clusters)

    def fired(self, alpha: float) -> BoolArray:
        return np.asarray(self.p_value <= alpha, dtype=np.bool_)


def rate_table(context: Context) -> list[Reading]:
    """FRR (Categories I-a, I-b) and answer rate (III) at every level, with intervals."""
    readings: list[Reading] = []
    for category, size in RATE_CELLS:
        groups = context.groups(category, size)
        for alpha in ALPHAS:
            reading = _rate_reading(context.fired(alpha), groups, context.draws)
            readings.append({"category": category, "size": size, "alpha": alpha, **reading})
    return readings


def _matched(context: Context, stat: FloatArray, allowed: int | None = None) -> Reading:
    table, fired = context.table, context.fired(PRIMARY_ALPHA)
    null, answer = table.cell("I-a", "N0"), table.cell("III", "N0")
    return compare_matched(
        fired[null],
        stat[null],
        fired[answer],
        stat[answer],
        table.top_is_evidence[answer],
        allowed,
    )


def _matched_interval(context: Context, stat: FloatArray) -> Reading:
    """Cluster-bootstrap intervals of rho and of the answer-rate difference, re-matched."""
    table, fired = context.table, context.fired(PRIMARY_ALPHA)
    null_groups, answer_groups = context.groups("I-a", "N0"), context.groups("III", "N0")
    rhos, differences = [], []
    for draw in context.draws:
        null, answer = rows_of(draw, null_groups), rows_of(draw, answer_groups)
        reading = compare_matched(
            fired[null], stat[null], fired[answer], stat[answer], table.top_is_evidence[answer]
        )
        rhos.append(math.nan if reading["rho"] is None else reading["rho"])
        differences.append(reading["difference"])
    rho_values = np.asarray(rhos)
    return {
        "rho_ci": percentile_interval(rho_values),
        "rho_undefined_resamples": int(np.isnan(rho_values).sum()),
        "difference_ci": percentile_interval(np.asarray(differences)),
    }


def _carried(context: Context, stat: FloatArray, tau: float) -> Reading:
    """FRR and answer rate at 10x of a threshold fixed at N0."""
    table = context.table
    null, answer = table.cell("I-a", "10x"), table.cell("III", "10x")
    return {
        "frr_10x": float((stat[null] > tau).mean()),
        "ar_10x": float((stat[answer] > tau).mean()),
    }


def comparisons(context: Context) -> Reading:
    """F3 (margin, matched FRR) and the secondary comparisons fixed beside it."""
    table = context.table
    margin, top = table.margin, table.top_score
    primary = _matched(context, margin)
    top_matched = _matched(context, top)
    allowance = math.floor(PRIMARY_ALPHA * table.cell("I-a", "N0").size)
    return {
        "margin": {
            **primary,
            **_matched_interval(context, margin),
            **_carried(context, margin, primary["tau"]),
        },
        "top_score": {**top_matched, **_carried(context, top, top_matched["tau"])},
        "margin_at_frr_005": _matched(context, margin, allowance),
    }


def ia_against_ib(context: Context) -> Reading:
    table, p = context.table, context.p_value
    ia, ib = p[table.cell("I-a", "N0")], p[table.cell("I-b", "N0")]
    delta = float((ib <= PRIMARY_ALPHA).mean() - (ia <= PRIMARY_ALPHA).mean())
    ks_p = float(scipy_stats.ks_2samp(ia[~np.isnan(ia)], ib[~np.isnan(ib)]).pvalue)
    different = abs(delta) > IB_FRR_LIMIT or ks_p < IB_KS_LEVEL
    return {"frr_difference_005": delta, "ks_pvalue": ks_p, "materially_different": different}


def uniformity(context: Context) -> Reading:
    """One-sample KS of the I-a p-values against uniform (descriptive: rows are clustered)."""
    table, p = context.table, context.p_value
    out: Reading = {}
    for size in SIZES:
        values = p[table.cell("I-a", size)]
        result = scipy_stats.kstest(values[~np.isnan(values)], "uniform")
        out[size] = {
            "ks_distance": float(result.statistic),
            "ks_pvalue": float(result.pvalue),
            "undefined": int(np.isnan(values).sum()),
        }
    return out


def decisions(rates: Sequence[Reading], compared: Reading) -> Reading:
    frr = {(r["size"], r["alpha"]): r["rate"] for r in rates if r["category"] == "I-a"}
    return {
        "F1": f1_holds(frr),
        "F2": f2_holds(frr),
        "F3": f3_holds(compared["margin"]),
        "F3_clear": not (
            compared["margin"]["rho_ci"][0] <= RHO_LIMIT <= compared["margin"]["rho_ci"][1]
        ),
    }


def analyse(table: PilotTable, resamples: int = RESAMPLES) -> Reading:
    context = Context.build(table, resamples)
    rates = rate_table(context)
    compared = comparisons(context)
    return {
        "rates": rates,
        "comparisons": compared,
        "ia_against_ib": ia_against_ib(context),
        "uniformity": uniformity(context),
        "decisions": decisions(rates, compared),
        "clusters": len(context.clusters),
        "undefined_p_values": int(np.isnan(context.p_value).sum()),
    }
