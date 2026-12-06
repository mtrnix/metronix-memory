"""Held-out statistics of Amendment 2 (``docs/research/PROPOSAL.md`` 8.2.6, 8.2.7, 8.2.10).

- ``memory_table``: the committed rows read back from CSV, with a strict boolean parser.
- The weighted engine: every reading is a function of question weights over the sorted
  held-out ids; unit weights give the point estimate and ``np.bincount`` of a draw gives a
  resample, through one code path. 8.2.7: "Each resample takes all rows of the drawn ids at
  every size" and "All methods use the same resamples."
- The bootstrap of 8.2.7: 10,000 resamples of the 301 held-out ids, seed
  ``cell_rng("amend2-bootstrap", <stream key>)``; C, U, O-dev, the side rules and the
  deployed margin and gap test keep their frozen rules, and O-ho and the matched thresholds
  are refitted in every resample.
- The procedure interval of 8.2.7 and F5's two-sample band of 8.2.10, on the 2,000
  procedure resamples: ``tau_hat`` refitted on the drawn development multiset, applied to
  the drawn held-out rows.

Nothing here reads a file or a text; every stream is ``cell_rng`` with a recorded key.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from fractions import Fraction
from types import MappingProxyType
from typing import Any, cast

import numpy as np
from numpy.typing import ArrayLike, NDArray

from research.abstention.amendment2.dev_analysis import (
    FACTORS,
    SIDE_RULES,
    SIZES,
    MemoryRows,
    _fires,
)
from research.abstention.amendment2.estimator import Calibration, frr_hat, guard_report, tau_hat
from research.abstention.amendment2.rows import SCORE_COLUMNS
from research.abstention.experiments.common import cell_rng
from research.abstention.experiments.step2_analysis import bootstrap_draws, percentile_interval

BOOTSTRAP_RESAMPLES = 10_000
BOOTSTRAP_STREAM = "amend2-bootstrap"
CATEGORIES = ("I-a", "I-b", "III", "II-a")
FLAGS: Mapping[str, bool] = MappingProxyType({"True": True, "False": False})
FROZEN_TOP_RULES = ("C", "U", "O-dev", *SIDE_RULES)
DEPLOYED_RULES = ("margin_deployed", "gap_deployed")
REFIT_RULES = ("O-ho", "margin_matched", "gap_matched")
CONDITIONAL = "conditional on the frozen threshold"
REFITTED = "threshold refitted in every resample"
REFIT_FACTORS = (1, 3, 10, 30, 100)  # tau_m refitted per procedure resample; m = 1 is U
PREDICTED_FACTORS = tuple(FACTORS.values())  # F5 predictions at 3x, 10x, 30x, 100x
SLOPE_FACTORS = (1, 3, 10, 30, 100)  # F4's slope: the nominal N/N0 of each size (U17)

FloatArray = NDArray[np.float64]
IntArray = NDArray[np.int64]
IndexArray = NDArray[np.intp]
BoolArray = NDArray[np.bool_]
StrArray = NDArray[np.str_]
Fired = tuple[BoolArray, BoolArray, BoolArray]  # null, answer, abstain
Reading = dict[str, Any]


class RunStopped(RuntimeError):  # noqa: N818 - the name fixed by the design (section 7)
    """A stop the PROPOSAL names (8.2.3, 8.2.10); the runner writes it to the manifest."""


def _flag(value: str) -> bool:
    if value not in FLAGS:
        raise ValueError(f"top_is_evidence must be 'True' or 'False', got {value!r}")
    return FLAGS[value]


def _checked_labels(rows: Sequence[Mapping[str, str]]) -> None:
    required = ("category", "size", "query_id", "top_is_evidence", *SCORE_COLUMNS)
    missing = [column for column in required if column not in rows[0]]
    if missing:
        raise ValueError(f"memory rows lack the column(s) {missing}")
    for row in rows:
        if row["category"] not in CATEGORIES:
            raise ValueError(f"unknown category {row['category']!r}")
        if row["size"] not in SIZES:
            raise ValueError(f"unknown size {row['size']!r}")


def memory_table(rows: Sequence[Mapping[str, str]]) -> MemoryRows:
    """Committed memory rows read back from CSV, as ``dev_analysis.MemoryRows``.

    Scores are parsed as floats and must be finite and decreasing; ``top_is_evidence`` must
    be ``"True"`` or ``"False"``. ``amend2_dev._memory_rows`` is not used on CSV rows: it
    reads ``bool("False")``, which is ``True``, and every strict rate would be the plain rate
    (8.2.6, "the top item is evidence (tie rule, 8.2.8)"; 8.2.13: Steps 3-7 "are computed
    from the committed rows").
    """
    if not rows:
        raise ValueError("no memory rows to read")
    _checked_labels(rows)
    top = np.array([[float(r[c]) for c in SCORE_COLUMNS] for r in rows], dtype=np.float64)
    if not np.all(np.isfinite(top)):
        raise ValueError("scores must be finite")
    if np.any(np.diff(top, axis=1) > 0):
        raise ValueError("each row's scores must be in decreasing order")
    evidence = np.array([_flag(r["top_is_evidence"]) for r in rows], dtype=np.bool_)

    def column(name: str) -> StrArray:
        return np.array([str(r[name]) for r in rows], dtype=np.str_)

    return MemoryRows(column("category"), column("size"), column("query_id"), top, evidence)


@dataclass(frozen=True, eq=False)
class Cell:
    """One category at one size: per row its question (an index into the sorted ids)."""

    question: IndexArray
    s1: FloatArray
    margin: FloatArray
    gap: FloatArray  # R_k (k = 20, j = 1); an undefined statistic is -inf
    p_value: FloatArray  # NaN where the statistic is undefined
    evidence: BoolArray
    top_sha: StrArray


@dataclass(frozen=True, eq=False)
class SizeCells:
    """The I-a (null), III (answer) and II-a (abstain) cells of one size and alpha.

    ``frozen_fired``: per frozen or deployed rule, whether it fires on each row of the three
    cells; these never depend on the weights. ``clusters``: the number of question ids.
    """

    size: str
    alpha: float
    clusters: int
    null: Cell
    answer: Cell
    abstain: Cell
    frozen_fired: Mapping[str, Fired]


def _cluster_index(query_id: StrArray, clusters: Sequence[str]) -> IndexArray:
    ids = np.asarray(clusters, dtype=np.str_)
    if ids.ndim != 1 or ids.size == 0 or np.any(ids[1:] <= ids[:-1]):
        raise ValueError("clusters must be a non-empty sequence of sorted, unique ids")
    position = np.searchsorted(ids, query_id)
    found = ids[np.minimum(position, ids.size - 1)] == query_id
    if not np.all(found):
        unknown = sorted(set(query_id[~found].tolist()))
        raise ValueError(f"query ids not among the clusters: {unknown[:5]}")
    return np.asarray(position, dtype=np.intp)


def _cell(
    table: MemoryRows, rows: IndexArray, question: IndexArray,
    statistics: tuple[FloatArray, FloatArray, StrArray],
) -> Cell:  # fmt: skip
    gap, p_value, top_sha = statistics
    return Cell(
        question=question[rows],
        s1=np.asarray(table.top[rows, 0], dtype=np.float64),
        margin=np.asarray(table.margin[rows], dtype=np.float64),
        gap=gap[rows],
        p_value=p_value[rows],
        evidence=np.asarray(table.top_is_evidence[rows], dtype=np.bool_),
        top_sha=np.asarray(top_sha[rows], dtype=np.str_),
    )


def _kept_rows(keep: ArrayLike | None, count: int) -> BoolArray:
    if keep is None:
        return np.ones(count, dtype=np.bool_)
    mask = np.asarray(keep)
    if mask.dtype != np.bool_ or mask.shape != (count,):
        raise ValueError("keep must be a boolean array with one entry per table row")
    return np.asarray(mask, dtype=np.bool_)


def cells(
    table: MemoryRows,
    top_sha: ArrayLike,
    clusters: Sequence[str],
    frozen: Mapping[str, Any],
    size: str,
    alpha: float,
    keep: ArrayLike | None = None,
) -> SizeCells:
    """The three cells of ``size`` with every frozen rule's firing (8.2.4, 8.2.7).

    Top-score rules fire when ``s1 > threshold_of(frozen, rule, size, alpha)`` (a side rule
    that was not computed is left out), the deployed margin when ``s1 - s2`` is above its
    frozen threshold, and the gap test when ``p <= alpha`` (an undefined ``p`` never fires):
    ``dev_analysis._fires``, unchanged. ``keep`` (one entry per table row) drops rows, for
    the hub variant. Spec, 8.2.7: "Frozen in every resample: C, U, the deployed margin and
    O-dev."
    """
    if size not in SIZES:
        raise ValueError(f"size must be one of {SIZES}, got {size!r}")
    count = int(table.query_id.size)
    shas = np.asarray(top_sha, dtype=np.str_)
    if shas.shape != (count,):
        raise ValueError("top_sha needs one entry per table row")
    question = _cluster_index(table.query_id, clusters)
    kept = _kept_rows(keep, count)
    statistic = table.gap_statistic
    gap = np.asarray(np.where(np.isnan(statistic), -math.inf, statistic), dtype=np.float64)
    statistics = (gap, table.p_value, shas)
    fired = _fires(table, frozen, size, float(alpha))
    picked = [
        np.flatnonzero((table.category == category) & (table.size == size) & kept)
        for category in ("I-a", "III", "II-a")
    ]
    null, answer, abstain = (_cell(table, rows, question, statistics) for rows in picked)
    masks = {
        rule: cast(Fired, tuple(mask[rows] for rows in picked)) for rule, mask in fired.items()
    }
    return SizeCells(
        size, float(alpha), len(clusters), null, answer, abstain, MappingProxyType(masks)
    )


def weighted_matched_threshold(values: ArrayLike, weights: ArrayLike, allowed: float) -> float:
    """The matched rule of 8.1 on a weighted multiset of rows (8.2.4; U5).

    The smallest value of a row with positive weight such that the weight of rows strictly
    above it is at most ``allowed``; equal to
    ``step2_analysis.matched_threshold(np.repeat(values, weights), allowed)``. Spec, 8.1:
    "the smallest observed I-a margin at :math:`N_0` such that the fraction of I-a rows with
    a margin strictly above it is at most :math:`f`".
    """
    if allowed < 0:
        raise ValueError("allowed must be non-negative")
    v = np.asarray(values, dtype=np.float64)
    w = np.asarray(weights, dtype=np.float64)
    if v.ndim != 1 or v.shape != w.shape or np.any(np.isnan(v)):
        raise ValueError("values and weights must be 1-D, of one length, and values not NaN")
    if not np.all(np.isfinite(w)) or np.any(w < 0):
        raise ValueError("weights must be finite and non-negative")
    drawn = w > 0
    if not drawn.any():
        raise ValueError("no row has a positive weight")
    order = np.argsort(v[drawn], kind="stable")
    ordered, ordered_weights = v[drawn][order], w[drawn][order]
    candidates, counts = np.unique(ordered, return_counts=True)
    cumulative = np.cumsum(ordered_weights)
    above = cumulative[-1] - cumulative[np.cumsum(counts) - 1]
    return float(candidates[np.argmax(above <= allowed)])


def _weight_vector(weights: ArrayLike, clusters: int) -> FloatArray:
    vector = np.asarray(weights, dtype=np.float64)
    if vector.shape != (clusters,) or not np.all(np.isfinite(vector)) or np.any(vector < 0):
        raise ValueError(f"weights must be {clusters} finite, non-negative numbers")
    return vector


def _ratio(numerator: float, denominator: float) -> float:
    """A rate; NaN when no row has weight (U4)."""
    return numerator / denominator if denominator > 0 else math.nan


def _fired_by(sized: SizeCells, values: Callable[[Cell], FloatArray], threshold: float) -> Fired:
    return (
        values(sized.null) > threshold,
        values(sized.answer) > threshold,
        values(sized.abstain) > threshold,
    )


def _refitted(sized: SizeCells, null_w: FloatArray) -> tuple[dict[str, Fired], dict[str, float]]:
    """O-ho and the matched margin and gap, refitted on the weighted null rows (8.2.4)."""
    c_fires = float(np.dot(null_w, sized.frozen_fired["C"][0]))
    thresholds = {
        "O-ho": weighted_matched_threshold(
            sized.null.s1, null_w, math.floor(sized.alpha * float(null_w.sum()))
        ),
        "margin_matched": weighted_matched_threshold(sized.null.margin, null_w, c_fires),
        "gap_matched": weighted_matched_threshold(sized.null.gap, null_w, c_fires),
    }
    masks = {
        "O-ho": _fired_by(sized, lambda cell: cell.s1, thresholds["O-ho"]),
        "margin_matched": _fired_by(sized, lambda cell: cell.margin, thresholds["margin_matched"]),
        "gap_matched": _fired_by(sized, lambda cell: cell.gap, thresholds["gap_matched"]),
    }
    return masks, thresholds


def _rule_reading(
    rule: str, fired: Fired, weights: tuple[FloatArray, ...], totals: tuple[float, ...],
    evidence: BoolArray,
) -> dict[str, float]:  # fmt: skip
    null, answer, abstain = fired
    null_w, answer_w, abstain_w = weights
    fires = float(np.dot(null_w, null))
    return {
        f"null_fires/{rule}": fires,
        f"frr/{rule}": _ratio(fires, totals[0]),
        f"plain/{rule}": _ratio(float(np.dot(answer_w, answer)), totals[1]),
        f"strict/{rule}": _ratio(float(np.dot(answer_w, answer & evidence)), totals[1]),
        f"abstention/{rule}": _ratio(float(np.dot(abstain_w, abstain)), totals[2]),
    }


def size_reading(sized: SizeCells, weights: ArrayLike) -> dict[str, float]:
    """Every rate of one size and alpha under question ``weights`` (8.2.4, 8.2.6, 8.2.7).

    A row's weight is its question's. ``frr``: weighted fires over weighted I-a rows;
    ``plain`` and ``strict`` on III (strict: fires and the top item is evidence, 8.2.6);
    ``abstention`` on II-a; ``top1``: the top-1 ceiling on III (8.2.6, gate review). O-ho
    leaves at most ``floor(alpha * weighted I-a rows)`` above it (8.2.4: "at most
    :math:`\\lfloor0.05\\times1505\\rfloor=75` rows above"); the matched margin and gap allow
    as many weighted fires as C in the same resample. A rate with no weighted row is NaN.
    """
    vector = _weight_vector(weights, sized.clusters)
    by_cell = tuple(vector[c.question] for c in (sized.null, sized.answer, sized.abstain))
    totals = tuple(float(w.sum()) for w in by_cell)
    masks, thresholds = _refitted(sized, by_cell[0])
    reading = {"null_rows": totals[0], "answer_rows": totals[1], "abstain_rows": totals[2]}
    for rule, fired in {**sized.frozen_fired, **masks}.items():
        reading |= _rule_reading(rule, fired, by_cell, totals, sized.answer.evidence)
    reading |= {f"threshold/{rule}": tau for rule, tau in thresholds.items()}
    reading["top1"] = _ratio(float(np.dot(by_cell[1], sized.answer.evidence)), totals[1])
    return reading


def _multiplicities(draws: IndexArray) -> IntArray:
    """Per draw row, how often each cluster was drawn (``np.bincount`` of each row)."""
    rows, width = draws.shape
    offsets = draws + width * np.arange(rows)[:, None]
    counts = np.bincount(offsets.ravel(), minlength=rows * width).reshape(rows, width)
    return np.asarray(counts, dtype=np.int64)


def bootstrap_weights(
    stream_key: str, clusters: int, resamples: int = BOOTSTRAP_RESAMPLES
) -> IntArray:
    """``(resamples, clusters)`` multiplicities of the bootstrap of 8.2.7.

    ``bootstrap_draws(clusters, resamples, cell_rng("amend2-bootstrap", stream_key))``;
    ``stream_key`` is the config's ``constants.stream_keys[scorer]``. Spec, 8.2.7:
    "Clusters: the 301 held-out question ids. :math:`B=10{,}000`, seed
    ``cell_rng("amend2-bootstrap", scorer)``."
    """
    if not isinstance(stream_key, str) or not stream_key:
        raise ValueError("stream_key must be a non-empty string")
    if clusters < 1 or resamples < 1:
        raise ValueError("clusters and resamples must be positive")
    draws = bootstrap_draws(clusters, resamples, cell_rng(BOOTSTRAP_STREAM, stream_key))
    return _multiplicities(draws)


@dataclass(frozen=True, eq=False)
class Resampled:
    """The point reading (unit weights) and one value per resample for every key."""

    point: Mapping[str, float]
    star: Mapping[str, FloatArray]


def resample(sized: SizeCells, weights: ArrayLike) -> Resampled:
    """``size_reading`` at unit weights and at every row of ``weights`` (8.2.7)."""
    matrix = np.asarray(weights, dtype=np.float64)
    if matrix.ndim != 2 or matrix.shape[0] == 0 or matrix.shape[1] != sized.clusters:
        raise ValueError(f"weights must be a (resamples, {sized.clusters}) array")
    point = size_reading(sized, np.ones(sized.clusters))
    readings = [size_reading(sized, row) for row in matrix]
    star = {key: np.array([r[key] for r in readings], dtype=np.float64) for key in point}
    return Resampled(MappingProxyType(point), MappingProxyType(star))


def interval(values: ArrayLike) -> dict[str, float | int | None]:
    """The 2.5th and 97.5th percentiles over defined values (U3, U4), and the undefined count."""
    array = np.asarray(values, dtype=np.float64)
    undefined = int(np.count_nonzero(np.isnan(array)))
    if undefined == array.size:
        return {"ci_low": None, "ci_high": None, "undefined": undefined}
    low, high = percentile_interval(array)
    return {"ci_low": low, "ci_high": high, "undefined": undefined}


def _interval_kind(key: str) -> str | None:
    rule = key.partition("/")[2]
    if rule in REFIT_RULES:
        return REFITTED
    if rule in FROZEN_TOP_RULES or rule in DEPLOYED_RULES:
        return CONDITIONAL
    return None


def summarize(res: Resampled) -> dict[str, dict[str, float | int | str | None]]:
    """Point, percentile interval and undefined count per key, with its interval kind.

    Spec, 8.2.7: "FRR intervals are labelled 'conditional on the frozen threshold'."; the
    refitted rules' intervals are labelled "threshold refitted in every resample".
    """
    summary: dict[str, dict[str, float | int | str | None]] = {}
    for key, point in res.point.items():
        summary[key] = {
            "point": None if math.isnan(point) else point,
            **interval(res.star[key]),
            "interval_kind": _interval_kind(key),
        }
    return summary


def paired_delta(res: Resampled, minuend: str, subtrahend: str) -> tuple[float, FloatArray]:
    """``minuend - subtrahend`` at the point and in each resample (paired, 8.2.6)."""
    missing = [key for key in (minuend, subtrahend) if key not in res.point]
    if missing:
        raise ValueError(f"no reading {missing}")
    deltas = np.asarray(res.star[minuend] - res.star[subtrahend], dtype=np.float64)
    return res.point[minuend] - res.point[subtrahend], deltas


def _whole(values: FloatArray) -> bool:
    return bool(np.all(np.isfinite(values)) and np.all(values == np.round(values)))


def f4_p(fires: ArrayLike, rows: ArrayLike, alpha: Fraction) -> float:
    """``p_F4 = (1 + #{b: FRR*_b <= alpha}) / (B + 1)``, compared exactly (Section 8, F4).

    ``fires`` and ``rows`` are the weighted gap-test fires and I-a rows of each resample;
    ``FRR*_b <= alpha`` is decided as ``fires * q <= p * rows`` for ``alpha = p / q``.
    """
    if not isinstance(alpha, Fraction):
        raise ValueError("alpha must be an exact Fraction")
    f = np.asarray(fires, dtype=np.float64)
    r = np.broadcast_to(np.asarray(rows, dtype=np.float64), f.shape)
    if f.ndim != 1 or f.size == 0:
        raise ValueError("fires must be a non-empty 1-D array, one per resample")
    if not (_whole(f) and _whole(r)):
        raise ValueError("fires and rows must be whole numbers")
    if np.any(r <= 0) or np.any(f < 0) or np.any(f > r):
        raise ValueError("every resample needs rows and 0 <= fires <= rows")
    at_or_below = f.astype(np.int64) * alpha.denominator <= alpha.numerator * r.astype(np.int64)
    return (1 + int(np.count_nonzero(at_or_below))) / (f.size + 1)


def logit_slopes(rates: ArrayLike, factors: Sequence[int] = SLOPE_FACTORS) -> FloatArray:
    """Per row, the OLS slope of ``logit(rate)`` on ``log10(factor)`` (F4 amended; U17).

    A row with a rate outside ``(0, 1)`` (or undefined) has no slope: NaN (U7).
    """
    matrix = np.asarray(rates, dtype=np.float64)
    if matrix.ndim != 2 or matrix.shape[1] != len(factors) or len(factors) < 2:
        raise ValueError(f"rates must be rows of {len(factors)} values, one per size")
    x = np.log10(np.asarray(factors, dtype=np.float64))
    centred = x - x.mean()
    valid = np.all((matrix > 0) & (matrix < 1), axis=1)
    with np.errstate(divide="ignore", invalid="ignore"):
        y = np.log(matrix) - np.log1p(-matrix)
        slopes = ((y - y.mean(axis=1, keepdims=True)) @ centred) / float(centred @ centred)
    return np.asarray(np.where(valid, slopes, np.nan), dtype=np.float64)


def logit_slope(rates: Sequence[float], factors: Sequence[int] = SLOPE_FACTORS) -> float:
    """The slope of logit FRR on ``log10(N/N0)`` for one set of rates (F4 amended; U17)."""
    return float(logit_slopes(np.asarray([rates], dtype=np.float64), factors)[0])


@dataclass(frozen=True, eq=False)
class DevelopmentSide:
    """The development side of the 2,000 procedure resamples (8.2.3 stored depth; 8.2.7).

    ``taus[r, a, i]``: ``tau_hat`` at ``REFIT_FACTORS[i]`` on resample ``r``'s multiset at
    ``alphas[a]``; ``predictions[r, a, i]``: ``frr_hat(tau_1*, PREDICTED_FACTORS[i])``.
    ``guard_failures`` counts the refitted uses at which an 8.2.3 guard fails (U19).
    """

    draws: IndexArray
    alphas: tuple[float, ...]
    taus: FloatArray
    predictions: FloatArray
    guard_failures: int
    max_rows_last_stored_above: int
    max_rows_d_not_below_other_items: int

    def __post_init__(self) -> None:
        resamples, alphas = int(np.shape(self.draws)[0]), len(self.alphas)
        if np.shape(self.taus) != (resamples, alphas, len(REFIT_FACTORS)) or np.shape(
            self.predictions
        ) != (resamples, alphas, len(PREDICTED_FACTORS)):
            raise ValueError("taus and predictions need one entry per resample, alpha and m")
        for name in ("draws", "taus", "predictions"):
            copy = np.array(getattr(self, name), copy=True)
            copy.flags.writeable = False
            object.__setattr__(self, name, copy)


def _checked_draws(cal: Calibration, draws: ArrayLike) -> IndexArray:
    indices = np.asarray(draws)
    width = len(cal.questions)
    if indices.ndim != 2 or indices.shape != (indices.shape[0], width) or indices.shape[0] == 0:
        raise ValueError(f"draws must be rows of {width} question indices")
    if not np.issubdtype(indices.dtype, np.integer) or indices.min() < 0 or indices.max() >= width:
        raise ValueError("draws must be whole numbers indexing the calibration questions")
    return np.asarray(indices, dtype=np.intp)


def _refit(cal: Calibration, draw: IndexArray, alpha: float) -> tuple[list[float], list[float]]:
    """``tau_m*`` for every m and ``frr_hat(tau_1*; m)`` on one drawn multiset (8.2.3)."""
    counts = np.bincount(draw, minlength=len(cal.questions))
    weights = {q: int(c) for q, c in zip(cal.questions, counts, strict=True) if c}
    taus = [tau_hat(cal, m, alpha, weights) for m in REFIT_FACTORS]
    return taus, [frr_hat(cal, taus[0], m, weights) for m in PREDICTED_FACTORS]


def _guarded_uses(taus: Sequence[float]) -> list[tuple[float, int]]:
    """8.2.3: every ``(tau_m, m)`` and ``tau_1`` with each ``m > 1`` (the F5 prediction)."""
    refitted = [(taus[REFIT_FACTORS.index(m)], m) for m in PREDICTED_FACTORS]
    return refitted + [(taus[0], m) for m in PREDICTED_FACTORS]


def development_side(
    cal: Calibration, draws: ArrayLike, alphas: Sequence[float] = (0.05, 0.10)
) -> DevelopmentSide:
    """Refit ``tau_hat`` on each drawn development multiset and check the 8.2.3 guards.

    ``draws`` index ``cal.questions`` (``resamples.development_draws``). Every use of the
    estimate with ``m > 1`` is guarded on every calibration row (``guard_report``); the
    failures and the largest row counts are recorded. Spec, 8.2.7 (gate review): "first a
    :math:`2{,}000\\times199` array of indices into the sorted development ids"; 8.2.10:
    "In the run, the 8.2.3 guards are also recorded at every refitted threshold."
    """
    indices = _checked_draws(cal, draws)
    levels = tuple(float(a) for a in alphas)
    if not levels:
        raise ValueError("at least one alpha is needed")
    fits = [[_refit(cal, draw, alpha) for alpha in levels] for draw in indices]
    uses = [use for row in fits for taus, _ in row for use in _guarded_uses(taus)]
    entries = cast(list[dict[str, Any]], guard_report(cal, uses)["uses"])
    return DevelopmentSide(
        draws=indices,
        alphas=levels,
        taus=np.array([[taus for taus, _ in row] for row in fits], dtype=np.float64),
        predictions=np.array([[p for _, p in row] for row in fits], dtype=np.float64),
        guard_failures=sum(1 for entry in entries if not entry["ok"]),
        max_rows_last_stored_above=max(int(e["rows_last_stored_above_t"]) for e in entries),
        max_rows_d_not_below_other_items=max(
            int(e["rows_d_not_below_other_items"]) for e in entries
        ),
    )


def guard_resample_uses(sides: Mapping[str, DevelopmentSide]) -> None:
    """Stop if an 8.2.3 guard fails at any refitted resample use of any scorer (U19).

    Spec, 8.2.3: "If either fails, the work stops (8.2.9)" and "At the resample uses, where
    it was never computed, the held-out runner checks it before reading held-out data".
    """
    if not sides:
        raise ValueError("no development side to check")
    failing = {name: side.guard_failures for name, side in sides.items() if side.guard_failures}
    if failing:
        raise RunStopped(f"8.2.3 guards fail at refitted resample uses (8.2.10): {failing}")


def _drawn_frr(cell: Cell, weights: FloatArray, taus: FloatArray) -> FloatArray:
    """Per resample ``r``, the FRR on the drawn rows at ``taus[r]``.

    Per-question fire counts are cached by threshold value, so each distinct tau is
    scored once.
    """
    clusters = weights.shape[1]
    if cell.question.size and int(cell.question.max()) >= clusters:
        raise ValueError("a cell's question index lies outside the drawn clusters")
    rows = weights @ np.bincount(cell.question, minlength=clusters).astype(np.float64)
    counts = {
        tau: np.bincount(cell.question, weights=(cell.s1 > tau).astype(np.float64),
                         minlength=clusters)
        for tau in set(taus.tolist())
    }  # fmt: skip
    fires = np.array([float(w @ counts[t]) for w, t in zip(weights, taus.tolist(), strict=True)])
    rates = np.divide(fires, rows, out=np.full(fires.size, np.nan), where=rows > 0)
    return np.asarray(rates, dtype=np.float64)


def _frozen(frozen: Mapping[str, Any], *path: str) -> float:
    value: Any = frozen
    try:
        for key in path:
            value = value[key]
    except KeyError as error:
        raise ValueError(f"the frozen values lack {'/'.join(path)}") from error
    return float(value)


def _f5_size(
    observed: FloatArray, predictions: FloatArray, point: float, key: str, m: int,
    frozen: Mapping[str, Any],
) -> Reading:  # fmt: skip
    """F5 at one size: the band of observed minus predicted, both at the refitted tau_1*."""
    band = interval(observed - predictions)
    return {
        "observed": point,
        "predicted": _frozen(frozen, "f5_prediction", key, str(m)),
        "own_haystack": _frozen(frozen, "f5_own_haystack", key, str(m)),
        "band": [band["ci_low"], band["ci_high"]],
        "undefined": band["undefined"],
    }


def _alpha_readings(
    side: DevelopmentSide, a: int, weights: FloatArray, ia: Mapping[str, Cell],
    frozen: Mapping[str, Any],
) -> tuple[Reading, Reading]:  # fmt: skip
    """The procedure interval (C and U) and F5 (U) at ``side.alphas[a]`` (8.2.7, 8.2.10)."""
    key = str(side.alphas[a])
    tau_1 = side.taus[:, a, 0]
    observed_u = {size: _drawn_frr(ia[size], weights, tau_1) for size in SIZES}
    procedure = {
        "C": {
            size: interval(_drawn_frr(ia[size], weights, side.taus[:, a, REFIT_FACTORS.index(m)]))
            for size, m in FACTORS.items()
        },
        "U": {size: interval(observed_u[size]) for size in SIZES},
    }
    frozen_tau, unit = np.array([_frozen(frozen, "c", key, "1")]), np.ones((1, weights.shape[1]))
    f5 = {
        size: _f5_size(
            observed_u[size], side.predictions[:, a, j],
            float(_drawn_frr(ia[size], unit, frozen_tau)[0]), key, m, frozen,
        )
        for j, (size, m) in enumerate(FACTORS.items())
    }  # fmt: skip
    return procedure, f5


def procedure_and_f5(
    side: DevelopmentSide,
    draws: tuple[ArrayLike, ArrayLike],
    ia: Mapping[str, Cell],
    frozen: Mapping[str, Any],
) -> Reading:
    """The two-sample procedure interval (8.2.7) and F5's band (8.2.10) on held-out I-a.

    ``draws`` is ``resamples.procedure_draws(stream_key, 199, 301)``; its development array
    must equal ``side.draws``. Per alpha: C's held-out FRR at ``tau_m*`` (3x..100x) and U's
    at ``tau_1*`` (every size), as percentile intervals with no decision; F5 for U at 3x,
    10x, 30x and 100x: the interval of ``observed_r(tau_1*) - predicted_r(tau_1*)``, with
    the frozen point observation, the frozen prediction and the own-haystack form beside.
    Spec, 8.2.10: "the band is the 95% two-sample bootstrap interval of observed minus
    predicted" and ":math:`\\hat\\tau_1` is refitted in each resample, and observed and
    predicted are both taken at the refitted :math:`\\hat\\tau_1^*`".
    """
    development, heldout = (np.asarray(d) for d in draws)
    if not np.array_equal(development, side.draws):
        raise ValueError("the procedure draws differ from the development side's draws")
    if heldout.ndim != 2 or heldout.shape[0] != side.draws.shape[0]:
        raise ValueError("the held-out draws need one row per development resample")
    missing = [size for size in SIZES if size not in ia]
    if missing:
        raise ValueError(f"held-out I-a cells are needed at every size; missing {missing}")
    weights = _multiplicities(np.asarray(heldout, dtype=np.intp)).astype(np.float64)
    readings = {str(alpha): _alpha_readings(side, a, weights, ia, frozen)
                for a, alpha in enumerate(side.alphas)}  # fmt: skip
    return {
        "resamples": int(weights.shape[0]),
        "procedure_interval": {key: procedure for key, (procedure, _) in readings.items()},
        "f5": {key: f5 for key, (_, f5) in readings.items()},
        "procedure_guards": {
            "guard_failures": side.guard_failures,
            "max_rows_last_stored_above": side.max_rows_last_stored_above,
            "max_rows_d_not_below_other_items": side.max_rows_d_not_below_other_items,
        },
    }
