"""Readings of the single held-out run of Amendment 2 (``docs/research/PROPOSAL.md`` 8.2.10).

Every number is computed from the committed rows read back from disk (8.2.13: Steps 3-7 "are
computed from the committed rows"; 8.2.10: "Verdicts are computed by code."). Per scorer:

- 8.2.7: per alpha and size, every rule's rates with the bootstrap of the held-out ids
  (``cell_rng("amend2-bootstrap", <stream key>)``); the four paired comparisons; the
  procedure interval on the 2,000 procedure resamples; the hub diagnostic, and when it is
  above its limit every reading that uses 100x I-a rows again, "without hub rows".
- 8.2.6: C's FRR component, the answer-rate component, U at N0 as a transfer check; the
  labels (``verdicts.labels``) and the Holm-adjusted p over the 16 comparisons.
- Section 8, F4 and F5 as amended (8.2.10); 8.2.5: the readings behind the sentence.
- 8.2.10, "Discussion only": the held-out N0 rates and the growth law on the pairs.

BM25 is a scope statement: numbers only (``verdicts.scorer_readings``, 8.2.6). Nothing here
reads a text, scores an item or changes a frozen value.
"""

from __future__ import annotations

import copy
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path
from types import MappingProxyType
from typing import Any

import numpy as np
from numpy.typing import NDArray

from research.abstention.amendment2 import verdicts
from research.abstention.amendment2.dev_analysis import SIZES, MemoryRows, threshold_of
from research.abstention.amendment2.estimator import Calibration
from research.abstention.amendment2.freeze import SCORER_ORDER, required
from research.abstention.amendment2.heldout_pairs import (
    ALPHA_KEYS,
    HeldoutPairs,
    growth_law_on_pairs,
    n0_rates,
    pair_thresholds,
)
from research.abstention.amendment2.heldout_stats import (
    BOOTSTRAP_RESAMPLES,
    DevelopmentSide,
    Resampled,
    SizeCells,
    bootstrap_weights,
    cells,
    f4_p,
    interval,
    logit_slope,
    logit_slopes,
    memory_table,
    paired_delta,
    procedure_and_f5,
    resample,
    summarize,
)
from research.abstention.amendment2.resamples import PROCEDURE_RESAMPLES, procedure_draws
from research.abstention.experiments.common import read_csv_gz

PRIMARY = verdicts.PRIMARY_ALPHA_KEY  # alpha 0.05 decides (8.2.1)
COMPONENT_SIZES = verdicts.COMPONENT_SIZES  # 10x and 100x (8.2.6)
MATCHED_BASELINES = ("margin", "gap")  # strict/C - strict/<b>_matched (8.2.6)
HUB_RULE, HUB_SIZE = "C", "100x"  # the hub diagnostic reads C at alpha 0.05 at 100x (U20)
WITHOUT_HUB = "without hub rows"
REFITTED_VALUES = {"O-ho": "s1", "margin_matched": "margin", "gap_matched": "gap"}
GAP_TEST = "gap_deployed"  # F4: the deployed gap test (k = 20, j = 1; U16)
SCOPE_ROLE = "scope"

Reading = dict[str, Any]
BoolArray = NDArray[np.bool_]
Grid = Mapping[tuple[str, str], tuple[SizeCells, Resampled]]

ADDITIONS = MappingProxyType(  # readings beyond the PROPOSAL, labelled as such
    {
        "O-ho at alpha 0.10": "secondary addition to the proposal: refitted with "
        "floor(0.10 x weighted I-a rows) as at 0.05; it enters no label (author's freeze "
        "review of 2026-12-06; design U5)",
    }
)


@dataclass(frozen=True)
class Resamples:
    """Resample counts: 10,000 bootstrap (8.2.7) and 2,000 procedure resamples (8.2.7).

    The config records both (``seeds``); the runner checks them against these. Tests use
    smaller counts with a config sealed for them.
    """

    bootstrap: int = BOOTSTRAP_RESAMPLES
    procedure: int = PROCEDURE_RESAMPLES

    def __post_init__(self) -> None:
        if self.bootstrap < 1 or self.procedure < 1:
            raise ValueError("resample counts must be positive")


@dataclass(frozen=True, eq=False)
class ScorerData:
    """One scorer's committed rows, read back, with what every reading of it needs."""

    name: str
    stream_key: str
    frozen: Mapping[str, Any]
    table: MemoryRows
    top_sha: NDArray[np.str_]
    clusters: tuple[str, ...]
    weights: NDArray[np.int64]
    resamples: Resamples


def json_ready(tree: Any) -> Any:
    """A new JSON-ready copy: NumPy values as Python ones, NaN and infinities as ``None``."""
    if isinstance(tree, Mapping):
        return {str(key): json_ready(value) for key, value in tree.items()}
    if isinstance(tree, list | tuple):
        return [json_ready(item) for item in tree]
    if isinstance(tree, np.ndarray):
        return json_ready(tree.tolist())
    if isinstance(tree, np.generic):
        return json_ready(tree.item())
    if isinstance(tree, float) and not math.isfinite(tree):
        return None
    return tree


def _whole(value: float, what: str) -> int:
    if not math.isfinite(value) or value != round(value):
        raise ValueError(f"{what} must be a whole number, got {value!r}")
    return round(value)


def scorer_data(
    name: str,
    config: Mapping[str, Any],
    rows: Sequence[Mapping[str, str]],
    clusters: Sequence[str],
    resamples: Resamples,
) -> ScorerData:
    """Parse the rows (strict ``"True"``/``"False"`` reader) and draw the bootstrap weights."""
    if "top_item_sha" not in rows[0]:
        raise ValueError(f"{name}: the memory rows lack top_item_sha")
    key = str(required(config, "constants", "stream_keys", name))
    ids = tuple(clusters)
    return ScorerData(
        name=name,
        stream_key=key,
        frozen=required(config, "scorers", name, "frozen"),
        table=memory_table(rows),
        top_sha=np.array([str(r["top_item_sha"]) for r in rows], dtype=np.str_),
        clusters=ids,
        weights=bootstrap_weights(key, len(ids), resamples.bootstrap),
        resamples=resamples,
    )


def grid(data: ScorerData, sizes: Sequence[str], keep: BoolArray | None = None) -> Grid:
    """Per ``(alpha key, size)``: the cells with every frozen rule's firing, and the resamples.

    8.2.7: "Each resample takes all rows of the drawn ids at every size" and "All methods use
    the same resamples."
    """

    def one(alpha: str, size: str) -> tuple[SizeCells, Resampled]:
        sized = cells(
            data.table, data.top_sha, data.clusters, data.frozen, size, float(alpha), keep
        )
        return sized, resample(sized, data.weights)

    return {(alpha, size): one(alpha, size) for alpha in ALPHA_KEYS for size in sizes}


# ------------------------------------------------------------------ rates and comparisons


def _reading_of(res: Resampled, key: str) -> Reading:
    point = res.point[key]
    return {"point": None if math.isnan(point) else point, **interval(res.star[key])}


def _counts(res: Resampled, rule: str) -> tuple[int, int]:
    """``(fires, rows)`` of ``rule`` on the I-a rows at unit weights."""
    fires = _whole(res.point[f"null_fires/{rule}"], f"{rule} fires")
    return fires, _whole(res.point["null_rows"], "I-a rows")


def _count_reading(fires: int, rows: int) -> Reading:
    return {"fires": fires, "rows": rows, "frr": fires / rows}


def frr_points(found: Grid, sizes: Sequence[str] = COMPONENT_SIZES) -> Reading:
    """C's fires and I-a rows at the component sizes, both alphas (8.2.6)."""
    return {
        alpha: {size: _count_reading(*_counts(found[(alpha, size)][1], "C")) for size in sizes}
        for alpha in ALPHA_KEYS
    }


def frr_component(points: Mapping[str, Mapping[str, Mapping[str, int]]]) -> Reading:
    """C's FRR component at 0.05 and the secondary band at 0.10 (8.2.6, U24)."""
    return verdicts.frr_components(
        {
            alpha: {size: (int(r["fires"]), int(r["rows"])) for size, r in by_size.items()}
            for alpha, by_size in points.items()
        }
    )


def comparisons(found: Grid, sizes: Sequence[str] = COMPONENT_SIZES) -> Reading:
    """``strict/C - strict/<b>_matched`` at alpha 0.05 (8.2.6; intersection-union, 8.2.7)."""
    return {
        f"{baseline}/{size}": verdicts.comparison(
            *paired_delta(found[(PRIMARY, size)][1], "strict/C", f"strict/{baseline}_matched")
        )
        for baseline in MATCHED_BASELINES
        for size in sizes
    }


def deployed_minus_c(found: Grid) -> Reading:
    """The deployed margin's strict rate minus C's, with its interval (8.2.5; no decision)."""

    def difference(size: str) -> Reading:
        point, deltas = paired_delta(
            found[(PRIMARY, size)][1], "strict/margin_deployed", "strict/C"
        )
        return {"point": point, **interval(deltas)}

    return {size: difference(size) for size in COMPONENT_SIZES}


def top1_ceiling(found: Grid) -> Reading:
    """The top-1 ceiling on III at every size, no alpha (8.2.6, gate review; U37)."""
    return {size: _reading_of(found[(PRIMARY, size)][1], "top1") for size in SIZES}


# ------------------------------------------------------------------ F4 and F5


def _f4_p(res: Resampled, alpha: str) -> float:
    fires, rows = res.star[f"null_fires/{GAP_TEST}"], res.star["null_rows"]
    return f4_p(fires, rows, Fraction(alpha))


def _slope(found: Grid, alpha: str) -> Reading:
    """F4's slope of logit FRR on ``log10(N/N0)`` over the five sizes, with its interval."""
    key = f"frr/{GAP_TEST}"
    point = logit_slope([found[(alpha, size)][1].point[key] for size in SIZES])
    stars = np.column_stack([found[(alpha, size)][1].star[key] for size in SIZES])
    return {"point": None if math.isnan(point) else point, **interval(logit_slopes(stars))}


def _point_frr(found: Grid, sizes: Sequence[str]) -> Reading:
    key = f"frr/{GAP_TEST}"
    return {
        alpha: {size: _reading_of(found[(alpha, size)][1], key) for size in sizes}
        for alpha in ALPHA_KEYS
    }


def f4_reading(found: Grid) -> Reading:
    """F4 for one scorer: six cells, point FRRs and the slope (Section 8, F4; U16, U17)."""
    p_cells = {
        (size, alpha): _f4_p(found[(alpha, size)][1], alpha)
        for size in verdicts.F4_SIZES
        for alpha in verdicts.F4_ALPHA_KEYS
    }
    return {
        **verdicts.f4_outcome(p_cells),
        "point_frr": _point_frr(found, SIZES),
        "slope": {alpha: _slope(found, alpha) for alpha in ALPHA_KEYS},
    }


def procedure(data: ScorerData, side: DevelopmentSide, found: Grid, cal: Calibration) -> Reading:
    """The procedure interval and F5's bands on the procedure draws (8.2.7, 8.2.10)."""
    ia = {size: found[(PRIMARY, size)][0].null for size in SIZES}
    draws = procedure_draws(
        data.stream_key, len(cal.questions), len(data.clusters), data.resamples.procedure
    )
    return procedure_and_f5(side, draws, ia, data.frozen)


def f5_outcomes(f5: Mapping[str, Mapping[str, Mapping[str, Any]]]) -> Reading:
    """F5 for U per alpha from the bands of observed minus predicted (8.2.10, U18)."""
    return {
        alpha: verdicts.f5_outcome({size: r["band"] for size, r in by_size.items()})
        for alpha, by_size in f5.items()
    }


# ------------------------------------------------------------------ hub diagnostic


def _shares(sized: SizeCells, res: Resampled) -> dict[str, float | None]:
    """Every rule's hub share on the 100x I-a rows; refitted rules at their point fits."""
    frozen = {rule: fired[0] for rule, fired in sized.frozen_fired.items()}
    refitted = {
        rule: getattr(sized.null, values) > res.point[f"threshold/{rule}"]
        for rule, values in REFITTED_VALUES.items()
    }
    return {
        rule: verdicts.hub_diagnostic(sized.null.top_sha, mask)["share"]
        for rule, mask in {**frozen, **refitted}.items()
    }


def hub_reading(found: Grid) -> Reading:
    """The hub diagnostic of 8.2.7: C at alpha 0.05 at 100x, every rule's share beside (U20)."""
    sized = found[(PRIMARY, HUB_SIZE)][0]
    return {
        **verdicts.hub_diagnostic(sized.null.top_sha, sized.frozen_fired[HUB_RULE][0]),
        "rule": HUB_RULE,
        "alpha": PRIMARY,
        "size": HUB_SIZE,
        "beside": {alpha: _shares(*found[(alpha, HUB_SIZE)]) for alpha in ALPHA_KEYS},
    }


def hub_items(hub: Mapping[str, Any]) -> list[str]:
    """The item whose rows the variant drops: ``hub_sha`` alone, ties broken by the lowest sha.

    The author's freeze review of 2026-12-06: tied items' rows are not all dropped.
    """
    return [str(hub["hub_sha"])] if hub["above_limit"] else []


def hub_keep(data: ScorerData, tied: Sequence[str]) -> BoolArray:
    """Every row but "those rows" of 8.2.7: C's 100x I-a false fires on a hub item (U20)."""
    table = data.table
    tau = threshold_of(data.frozen, HUB_RULE, HUB_SIZE, float(PRIMARY))
    in_cell = (table.category == "I-a") & (table.size == HUB_SIZE)
    false_fire = np.asarray(in_cell & (table.top[:, 0] > tau), dtype=np.bool_)
    return np.asarray(~verdicts.hub_rows(data.top_sha, false_fire, tied), dtype=np.bool_)


def _variant_f5(full: Reading) -> Reading:
    outcomes = f5_outcomes(full["f5"])
    return {
        alpha: {HUB_SIZE: {**by_size[HUB_SIZE], **outcomes[alpha]["sizes"][HUB_SIZE]}}
        for alpha, by_size in full["f5"].items()
    }


def _variant_procedure(full: Reading) -> Reading:
    return {
        alpha: {rule: {HUB_SIZE: by_rule[rule][HUB_SIZE]} for rule in ("C", "U")}
        for alpha, by_rule in full["procedure_interval"].items()
    }


def without_hub(
    data: ScorerData, found: Grid, side: DevelopmentSide, cal: Calibration, tied: Sequence[str]
) -> Reading:
    """Every reading that uses 100x I-a rows, again without "those rows" (8.2.7; U20).

    Reported beside the full results and labelled "without hub rows"; no label reads it
    (8.2.10: "No question, haystack or row is excluded after the freeze.").
    """
    keep = hub_keep(data, tied)
    variant = grid(data, (HUB_SIZE,), keep)
    merged = {**found, **variant}
    full = procedure(data, side, merged, cal)
    f4_cells = {f"{HUB_SIZE}/{a}": _f4_p(variant[(a, HUB_SIZE)][1], a) for a in ALPHA_KEYS}
    return {
        "label": WITHOUT_HUB,
        "rows_dropped": int(np.count_nonzero(~keep)),
        "sizes": {a: {HUB_SIZE: summarize(variant[(a, HUB_SIZE)][1])} for a in ALPHA_KEYS},
        "comparisons": comparisons(variant, (HUB_SIZE,)),
        "frr_component": frr_component(frr_points(merged)),
        "f4": {
            "cells": f4_cells,
            "point_frr": _point_frr(variant, (HUB_SIZE,)),
            "slope": {alpha: _slope(merged, alpha) for alpha in ALPHA_KEYS},
        },
        "f5": _variant_f5(full),
        "procedure_interval": _variant_procedure(full),
    }


# ------------------------------------------------------------------ one scorer


def discussion(frozen: Mapping[str, Any], pair_rows: Sequence[Mapping[str, str]]) -> Reading:
    """The held-out N0 rates and the growth law on the held-out pairs (8.2.10; U21, U22)."""
    pairs = HeldoutPairs.from_rows(pair_rows, pair_thresholds(frozen))
    return {
        "n0_rates_on_pairs": {a: n0_rates(pairs, frozen, float(a)) for a in ALPHA_KEYS},
        "growth_law_on_pairs": growth_law_on_pairs(pairs),
    }


def _numbers(
    data: ScorerData,
    found: Grid,
    side: DevelopmentSide,
    cal: Calibration,
    pair_rows: Sequence[Mapping[str, str]],
    prediction: Mapping[str, Any],
) -> Reading:
    full = procedure(data, side, found, cal)
    hub = hub_reading(found)
    tied = hub_items(hub)
    return {
        "sizes": {a: {s: summarize(found[(a, s)][1]) for s in SIZES} for a in ALPHA_KEYS},
        "top1_ceiling": top1_ceiling(found),
        "comparisons": comparisons(found),
        "deployed_minus_c": deployed_minus_c(found),
        "frr_points": frr_points(found),
        "u_transfer_n0": verdicts.transfer_check(*_counts(found[(PRIMARY, "N0")][1], "U")),
        "f4": f4_reading(found),
        "f5": {alpha: {"sizes": by_size} for alpha, by_size in full["f5"].items()},
        "procedure_interval": full["procedure_interval"],
        "procedure_guards": full["procedure_guards"],
        "procedure_resamples": full["resamples"],
        "bootstrap_resamples": int(data.weights.shape[0]),
        "hub": hub,
        "without_hub": without_hub(data, found, side, cal, tied) if hub["above_limit"] else None,
        "discussion": discussion(data.frozen, pair_rows),
        "predictions": copy.deepcopy(dict(prediction)),
    }


def _parts(found: Grid, numbers: Mapping[str, Any]) -> Reading:
    """The labelled parts of a decides or replication scorer (8.2.6, 8.2.5)."""
    frr = frr_component(numbers["frr_points"])
    f5 = f5_outcomes({alpha: r["sizes"] for alpha, r in numbers["f5"].items()})
    component = verdicts.answer_rate_component(numbers["comparisons"])
    margin_frr = {
        size: _counts(found[(PRIMARY, size)][1], "margin_deployed") for size in COMPONENT_SIZES
    }
    sentence = verdicts.sentence_readings(
        margin_frr=margin_frr,
        delta_margin={s: numbers["comparisons"][f"margin/{s}"] for s in COMPONENT_SIZES},
        deployed_minus_c=numbers["deployed_minus_c"],
        claim_a=verdicts.claim_a(frr[PRIMARY]["component"], f5[PRIMARY]),
        claim_b=verdicts.claim_b(component),
    )
    return {
        "frr_component": frr,
        "f5": f5,
        "answer_rate_component": component,
        "sentence": sentence,
    }


def analyse_scorer(
    name: str,
    config: Mapping[str, Any],
    rows: Sequence[Mapping[str, str]],
    pairs: Sequence[Mapping[str, str]],
    cal: Calibration,
    side: DevelopmentSide,
    clusters: Sequence[str],
    resamples: Resamples,
) -> Reading:
    """One scorer's readings from its committed rows and held-out pairs (8.2.6, 8.2.7, 8.2.10).

    ``clusters`` are the sorted held-out ids; ``cal`` and ``side`` the development
    calibration and the development side of the procedure draws, both checked by the
    runner's guards. The result is shaped by the scorer's role (``scorer_readings``, U46).
    """
    data = scorer_data(name, config, rows, clusters, resamples)
    found = grid(data, SIZES)
    prediction = required(config, "predictions", name)
    numbers = _numbers(data, found, side, cal, pairs, prediction)
    role = str(required(config, "constants", "roles", name))
    parts = {} if role == SCOPE_ROLE else _parts(found, numbers)
    return verdicts.scorer_readings(role, numbers, parts)


def analyse(config: Mapping[str, Any], per_scorer: Mapping[str, Mapping[str, Any]]) -> Reading:
    """Labels and the Holm-adjusted p over the 16 comparisons, BM25 included (8.2.6, 8.2.7)."""
    scorers = {name: json_ready(per_scorer[name]) for name in SCORER_ORDER}
    p_values = {
        f"{name}/{key}": float(scorers[name]["comparisons"][key]["p_one_sided"])
        for name in SCORER_ORDER
        for key in verdicts.COMPARISON_KEYS
    }
    return {
        "additions": dict(ADDITIONS),
        "labels": verdicts.labels(scorers),
        "holm": verdicts.holm(p_values),
        "scorers": scorers,
        "quoted_predictions": copy.deepcopy(list(required(config, "quoted_predictions"))),
    }


def analyse_folder(
    folder: Path,
    config: Mapping[str, Any],
    calibrations: Mapping[str, Calibration],
    sides: Mapping[str, DevelopmentSide],
    clusters: Sequence[str],
    resamples: Resamples,
) -> Reading:
    """Read every scorer's ``rows_`` and ``heldout_pairs_`` files back and analyse them."""
    per_scorer = {
        name: analyse_scorer(
            name, config, read_csv_gz(folder / f"rows_{name}.csv.gz"),
            read_csv_gz(folder / f"heldout_pairs_{name}.csv.gz"), calibrations[name],
            sides[name], clusters, resamples,
        )
        for name in SCORER_ORDER
    }  # fmt: skip
    return analyse(config, per_scorer)
