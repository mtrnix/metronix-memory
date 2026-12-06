"""Labels and readings of the single held-out run of Amendment 2 (``docs/research/PROPOSAL.md``).

Labels from numbers: every function takes counts, bootstrap differences, intervals or
p-values computed elsewhere, and returns the readings and labels of Section 8.2. Nothing
here reads data, scores a text or draws a resample.

- 8.2.6: C's FRR component (exact band comparisons), the answer-rate component and its four
  comparisons; Claim A (calibration) and Claim B (power), decided on bge-small; MiniLM and
  e5 judged claim by claim as replications; BM25 a scope statement with numbers only. No
  combined label exists.
- 8.2.7: the intersection-union comparisons, the Holm-adjusted p over the 16 answer-rate
  comparisons, the hub diagnostic.
- Section 8, F4 and F5 as amended (8.2.10): F4's six cells; F5 for U from the two-sample
  bands of observed minus predicted, refitted in every resample by the caller.
- 8.2.5: the readings behind the author's sentence, with no decision.
"""

from __future__ import annotations

import math
from collections import Counter
from collections.abc import Collection, Mapping, Sequence
from fractions import Fraction
from numbers import Rational
from types import MappingProxyType
from typing import Any

import numpy as np
from numpy.typing import ArrayLike, NDArray

Band = tuple[Fraction, Fraction]
BoolArray = NDArray[np.bool_]
Reading = dict[str, Any]

PRIMARY_ALPHA_KEY = "0.05"  # alpha = 0.05 decides (8.2.1)
SECONDARY_ALPHA_KEY = "0.1"  # secondary, never in a label (8.2.1)
SECONDARY_READING_KEY = f"secondary_{SECONDARY_ALPHA_KEY}"
FRR_BAND: Band = (Fraction("0.025"), Fraction("0.075"))
SECONDARY_FRR_BAND: Band = (Fraction("0.05"), Fraction("0.15"))
COMPONENT_SIZES = ("10x", "100x")
SIDES = ("below", "in", "above")
FRR_COMPONENTS = ("met", "failed", "not met")
CLAIM_LABELS = ("met", "not met")
F5_SIZES = ("3x", "10x", "30x", "100x")
F5_FAILURES_ALLOWED = 1  # F5 holds if the law fails at more than one size
OBSERVED_ABOVE = "observed above prediction"
OBSERVED_BELOW = "observed below prediction"
COMPARISON_KEYS = ("margin/10x", "margin/100x", "gap/10x", "gap/100x")
INTERVAL_PERCENTILES = (2.5, 97.5)  # the IUT reads the first (8.2.6); exact, see comparison()
HOLM_FAMILY = 16  # 4 scorers x 4 answer-rate comparisons, BM25 included (8.2.7)
F4_SIZES = ("N0", "10x", "100x")
F4_ALPHA_KEYS = (PRIMARY_ALPHA_KEY, SECONDARY_ALPHA_KEY)
F4_FAMILY_LEVEL = Fraction("0.05")
F4_LEVEL = F4_FAMILY_LEVEL / (len(F4_SIZES) * len(F4_ALPHA_KEYS))
HUB_SHARE_LIMIT = Fraction("0.10")
MARGIN_MORE = "margin answered more often"
C_MORE = "C answered more often"
NO_DIFFERENCE = "no difference detected"
BOTH_DIRECTIONS = "both directions"
DECIDING_SCORER = "bge-small"
REPLICATION_SCORERS = ("minilm", "e5-base")
SCOPE_SCORERS = ("bm25",)
SCORER_ROLES: Mapping[str, str] = MappingProxyType(
    {"bge-small": "decides", "minilm": "replication", "e5-base": "replication", "bm25": "scope"}
)
ROLES = ("decides", "replication", "scope")
SCOPE_LABEL = "reported with no label"
LABEL_KEYS = frozenset(
    {"component", "frr_component", "answer_rate_component", "passes", "fails", "holds"}
    | {"side", "sides", "sentence"}
)


def _get(mapping: Mapping[str, Any], key: Any, what: str) -> Any:
    if not isinstance(mapping, Mapping) or key not in mapping:
        raise ValueError(f"{what}: no entry {key!r}")
    return mapping[key]


def _one_of(value: object, allowed: Sequence[str], what: str) -> str:
    if not isinstance(value, str) or value not in allowed:
        raise ValueError(f"{what} must be one of {allowed}, got {value!r}")
    return value


def _flag(mapping: Mapping[str, Any], key: str, what: str) -> bool:
    value = _get(mapping, key, what)
    if not isinstance(value, bool | np.bool_):
        raise ValueError(f"{what}: {key!r} must be a boolean, got {value!r}")
    return bool(value)


def _count(value: object, what: str) -> int:
    if isinstance(value, bool | np.bool_) or not isinstance(value, int | np.integer):
        raise ValueError(f"{what} must be a whole number, got {value!r}")
    return int(value)


# --- FRR component (8.2.6) -------------------------------------------------------------


def band_side(fires: int, rows: int, band: Band) -> str:
    """Where ``fires / rows`` lies against a closed band: ``below``, ``in`` or ``above`` (8.2.6).

    Compared exactly as ``Fraction(fires, rows)``, so a rate on a limit is in the band (the
    gate's precedent, ``estimator._pooled``).
    """
    fires, rows = _count(fires, "fires"), _count(rows, "rows")
    if rows <= 0 or not 0 <= fires <= rows:
        raise ValueError(f"need rows > 0 and 0 <= fires <= rows, got {fires} of {rows}")
    low, high = band
    if low > high:
        raise ValueError(f"band limits out of order: {band}")
    rate = Fraction(fires, rows)
    if rate < low:
        return "below"
    return "above" if rate > high else "in"


def frr_component(sides: Mapping[str, str]) -> str:
    """C's FRR component from its band side at ``10x`` and ``100x`` (8.2.6, [DECISION 4]).

    *Met*: in the band at both sizes. *Failed (over-fires)*: above it at either size. *Not
    met (over-conservative)*: below it at either size, and above it at neither.
    """
    at = [
        _one_of(_get(sides, size, "FRR band sides"), SIDES, "band side")
        for size in COMPONENT_SIZES
    ]
    if "above" in at:
        return "failed"
    return "met" if all(side == "in" for side in at) else "not met"


def _counted_side(counts: Mapping[str, tuple[int, int]], size: str, band: Band) -> str:
    fires, rows = _get(counts, size, "C's FRR counts")
    return band_side(fires, rows, band)


def frr_reading(counts: Mapping[str, tuple[int, int]], band: Band) -> Reading:
    """``{"sides", "component"}`` from C's ``(fires, rows)`` at ``10x`` and ``100x`` (8.2.6)."""
    sides = {size: _counted_side(counts, size, band) for size in COMPONENT_SIZES}
    return {"sides": sides, "component": frr_component(sides)}


def frr_components(counts: Mapping[str, Mapping[str, tuple[int, int]]]) -> Reading:
    """C's FRR component at alpha 0.05, and at 0.10 under ``secondary_0.1`` (8.2.6, U24).

    ``counts[alpha][size] = (fires, rows)``. At 0.10 the band is ``[0.05, 0.15]``; that
    reading is secondary and no label reads it (8.2.1).
    """
    return {
        PRIMARY_ALPHA_KEY: frr_reading(_get(counts, PRIMARY_ALPHA_KEY, "FRR counts"), FRR_BAND),
        SECONDARY_READING_KEY: frr_reading(
            _get(counts, SECONDARY_ALPHA_KEY, "FRR counts"), SECONDARY_FRR_BAND
        ),
    }


def transfer_check(fires: int, rows: int) -> Reading:
    """U at ``N0`` against ``[0.025, 0.075]``: a transfer check with no decision (8.2.6)."""
    return {
        "fires": fires,
        "rows": rows,
        "frr": fires / rows,
        "side": band_side(fires, rows, FRR_BAND),
    }


# --- F5 for U (Section 8, amended; 8.2.10) ---------------------------------------------


def _f5_size(band: Sequence[float]) -> Reading:
    low, high = (float(value) for value in band)
    if not (math.isfinite(low) and math.isfinite(high)) or low > high:
        raise ValueError(f"an F5 band needs finite limits in order, got {band!r}")
    side = OBSERVED_ABOVE if low > 0 else OBSERVED_BELOW if high < 0 else None
    return {"fails": side is not None, "side": side}


def f5_outcome(bands: Mapping[str, Sequence[float]]) -> Reading:
    """F5 for U from the 95% two-sample band of observed minus predicted per size (8.2.10).

    The law fails at a size if the band excludes 0, on the side the band names. F5 holds if
    the law fails at more than one of ``3x``, ``10x``, ``30x`` and ``100x``. The caller
    refits ``tau_1`` in every resample and takes observed and predicted at the refitted
    value (8.2.10, 8.2.14).
    """
    sizes = {size: _f5_size(_get(bands, size, "F5 bands")) for size in F5_SIZES}
    failures = sum(reading["fails"] for reading in sizes.values())
    return {"sizes": sizes, "holds": failures > F5_FAILURES_ALLOWED}


def _f5_parts(f5: Mapping[str, Any]) -> Reading:
    """F5 holds / does not hold, with the side of each size where the law fails (8.2.6)."""
    sizes = _get(f5, "sizes", "F5 outcome")
    failing = {size: _get(sizes, size, "F5 sizes") for size in F5_SIZES}
    return {
        "f5": "holds" if _flag(f5, "holds", "F5 outcome") else "does not hold",
        "f5_sides": {
            size: reading["side"]
            for size, reading in failing.items()
            if _flag(reading, "fails", "F5 size")
        },
    }


# --- Comparisons and Holm (8.2.6, 8.2.7) -----------------------------------------------


def comparison(point: float, deltas: ArrayLike) -> Reading:
    """One paired answer-rate comparison over the bootstrap resamples of 8.2.7.

    It passes if the 2.5th percentile of its paired bootstrap distribution is above 0
    (8.2.6; one-sided 0.025 by intersection-union, 8.2.7). Percentiles are NumPy's linear
    ones over the defined resamples (U3, U4), at exactly 2.5 and 97.5, so ``ci_low`` is the
    2.5th percentile the rule names (``step2_analysis.percentile_interval`` computes its tail
    as ``100 * (1 - 0.95) / 2 = 2.5000000000000022``). ``undefined`` counts the other
    resamples. The one-sided p for Holm is ``(1 + #{delta <= 0}) / (B_defined + 1)`` (U1);
    no decision reads it.
    """
    values = np.asarray(deltas, dtype=np.float64)
    if values.ndim != 1 or np.any(np.isinf(values)):
        raise ValueError("deltas must be a 1-D array of finite values or NaN")
    defined = values[~np.isnan(values)]
    if defined.size == 0:
        raise ValueError("no resample of this comparison is defined")
    low, high = (float(v) for v in np.percentile(defined, INTERVAL_PERCENTILES))
    return {
        "point": float(point),
        "ci_low": low,
        "ci_high": high,
        "lower_2_5": low,
        "passes": low > 0,
        "p_one_sided": (1 + int(np.count_nonzero(defined <= 0))) / (defined.size + 1),
        "undefined": int(values.size - defined.size),
    }


def holm(p_values: Mapping[str, float], family: int = HOLM_FAMILY) -> dict[str, float]:
    """Holm-adjusted p over the family of 16 answer-rate comparisons (8.2.7, U2).

    Step-down: the k-th smallest p times ``(family - k)``, as a running maximum, capped at
    1. The family stays 16, BM25 included (review of 2026-12-06), so any other count is
    refused. Keys are returned in the order given.
    """
    if len(p_values) != family:
        raise ValueError(f"the Holm family has {family} comparisons, got {len(p_values)}")
    for key, p in p_values.items():
        if not 0 <= p <= 1:
            raise ValueError(f"p of {key!r} must lie in [0, 1], got {p!r}")
    adjusted: dict[str, float] = {}
    running = 0.0
    for rank, key in enumerate(sorted(p_values, key=lambda k: p_values[k])):
        running = max(running, min(1.0, (family - rank) * float(p_values[key])))
        adjusted[key] = running
    return {key: adjusted[key] for key in p_values}


def answer_rate_component(comparisons: Mapping[str, Mapping[str, Any]]) -> str:
    """*Met* if all four comparisons pass, else *not met* (8.2.6).

    Exactly ``margin`` and ``gap`` at ``10x`` and ``100x``: nothing else stands in for a
    comparison (the plain rate, deployed points, alpha 0.10 or ``10x`` alone).
    """
    if set(comparisons) != set(COMPARISON_KEYS):
        raise ValueError(
            f"the component needs exactly {COMPARISON_KEYS}, got {sorted(comparisons)}"
        )
    passes = [_flag(comparisons[key], "passes", f"comparison {key}") for key in COMPARISON_KEYS]
    return "met" if all(passes) else "not met"


# --- Claims (8.2.6, review of 2026-12-06) ----------------------------------------------


def claim_a(frr: str, f5: Mapping[str, Any]) -> str:
    """Claim A, calibration: *met* if C's FRR component is met and F5 does not hold for U.

    *Not met* otherwise (8.2.6; the gate review's confirmed reading, 8.2.14).
    """
    component = _one_of(frr, FRR_COMPONENTS, "FRR component")
    return "met" if component == "met" and not _flag(f5, "holds", "F5 outcome") else "not met"


def claim_b(component: str) -> str:
    """Claim B, power: the answer-rate component, *met* or *not met* (8.2.6)."""
    return _one_of(component, CLAIM_LABELS, "answer-rate component")


def _replicated(label: str) -> str:
    return "replicated" if label == "met" else "not replicated"


def replication(frr: str, f5: Mapping[str, Any], component: str) -> Reading:
    """A replication scorer, each claim separately (8.2.6; 8.2.14: claim by claim).

    *Replicated* if the claim is met on the scorer by the same rules. The parts are
    reported beside, as for bge-small. A replication never changes a bge-small label.
    """
    return {
        "claim_a": _replicated(claim_a(frr, f5)),
        "claim_b": _replicated(claim_b(component)),
        "parts": {
            "frr_component": frr,
            **_f5_parts(f5),
            "answer_rate_component": component,
        },
    }


def _claim_inputs(name: str, parts: Mapping[str, Any]) -> tuple[str, Mapping[str, Any], str]:
    """C's FRR component, F5 for U and the answer-rate component, all at alpha 0.05."""
    frr = _get(_get(parts, "frr_component", name), PRIMARY_ALPHA_KEY, f"{name} FRR component")
    f5 = _get(_get(parts, "f5", name), PRIMARY_ALPHA_KEY, f"{name} F5")
    comparisons = _get(parts, "comparisons", name)
    return _get(frr, "component", f"{name} FRR component"), f5, answer_rate_component(comparisons)


def labels(per_scorer: Mapping[str, Mapping[str, Any]]) -> Reading:
    """The labels of 8.2.6, and no other: Claim A and Claim B on bge-small, replications.

    ``per_scorer[name]`` holds ``frr_component`` (:func:`frr_components`), ``f5`` (alpha key
    to :func:`f5_outcome`) and ``comparisons`` (the four :func:`comparison` readings). Only
    alpha 0.05 is read. BM25 is a scope statement: its parts, if given, are not read. There
    is no overall CONFIRMED or NOT CONFIRMED.
    """
    unknown = sorted(set(per_scorer) - set(SCORER_ROLES))
    missing = sorted({DECIDING_SCORER, *REPLICATION_SCORERS} - set(per_scorer))
    if unknown or missing:
        raise ValueError(
            f"labels need {DECIDING_SCORER} and {REPLICATION_SCORERS}; "
            f"missing {missing}, unknown {unknown}"
        )
    frr, f5, component = _claim_inputs(DECIDING_SCORER, per_scorer[DECIDING_SCORER])
    comparisons = per_scorer[DECIDING_SCORER]["comparisons"]
    return {
        "claim_a": {
            "scorer": DECIDING_SCORER,
            "label": claim_a(frr, f5),
            "frr_component": frr,
            **_f5_parts(f5),
        },
        "claim_b": {
            "scorer": DECIDING_SCORER,
            "label": claim_b(component),
            "comparisons": {key: dict(comparisons[key]) for key in COMPARISON_KEYS},
        },
        "replications": {
            name: replication(*_claim_inputs(name, per_scorer[name]))
            for name in REPLICATION_SCORERS
        },
        "scope": {name: SCOPE_LABEL for name in SCOPE_SCORERS},
    }


# --- Role-aware scorer readings (8.2.6, 8.2.10; U46) -----------------------------------


def _copied(tree: Any, *, strip: bool) -> Any:
    """A new nested copy; with ``strip``, every label key is left out, at any depth."""
    if isinstance(tree, Mapping):
        # 8.2.14, review of 2026-12-06: "BM25 is a scope statement with no decision" (also
        # 8.2.1), so F4's "holds" goes too; F4's cells, point FRRs and slope stay.
        return {
            key: _copied(value, strip=strip)
            for key, value in tree.items()
            if not (strip and key in LABEL_KEYS)
        }
    if isinstance(tree, list):
        return [_copied(item, strip=strip) for item in tree]
    if isinstance(tree, tuple):
        return tuple(_copied(item, strip=strip) for item in tree)
    return tree


def _merged(numbers: Mapping[str, Any], parts: Mapping[str, Any], path: str = "") -> Reading:
    """``numbers`` and ``parts`` merged key by key; a leaf set by both is refused."""
    merged: Reading = dict(_copied(numbers, strip=False))
    for key, value in parts.items():
        where = f"{path}/{key}"
        if key not in merged:
            merged[key] = _copied(value, strip=False)
        elif isinstance(merged[key], Mapping) and isinstance(value, Mapping):
            merged[key] = _merged(merged[key], value, where)
        else:
            raise ValueError(f"numbers and parts both set {where}")
    return merged


def scorer_readings(role: str, numbers: Mapping[str, Any], parts: Mapping[str, Any]) -> Reading:
    """One scorer's readings, shaped by its role (8.2.1, 8.2.6, 8.2.10).

    ``decides`` and ``replication``: the numbers and the labelled parts, merged. ``scope``
    (BM25): "its FRRs, answer rates and F5 reading are reported with no label" (8.2.6), so
    only the numbers, with every key in :data:`LABEL_KEYS` left out (``passes``, ``fails``,
    ``holds``, band ``side``, ``component``, ``sentence`` ...); ``parts`` are not reported.
    F4's "holds" is a decision ("size validity fails for that scorer"), so BM25 keeps F4's
    cells, point FRRs and slope only (8.2.14: "BM25 is a scope statement with no decision").
    """
    _one_of(role, ROLES, "role")
    if "role" in numbers or "role" in parts:
        raise ValueError("'role' is set here, not by numbers or parts")
    if role == "scope":
        return {"role": role, **_copied(numbers, strip=True)}
    return {"role": role, **_merged(numbers, parts)}


# --- F4, amended (Section 8, [DECISION 7]) ----------------------------------------------


def _probability(p: object, cell: tuple[str, str]) -> Fraction:
    if isinstance(p, Rational):
        exact = Fraction(p)
    elif isinstance(p, float) and math.isfinite(p):
        exact = Fraction(p)  # the float's exact binary value
    else:
        raise ValueError(f"F4 cell {cell}: p must be a finite number, got {p!r}")
    if not 0 <= exact <= 1:
        raise ValueError(f"F4 cell {cell}: p must lie in [0, 1], got {p!r}")
    return exact


def f4_outcome(
    p_cells: Mapping[tuple[str, str], float | Fraction], level: Fraction = F4_LEVEL
) -> Reading:
    """F4 for one scorer: holds if ``p_F4 < 0.05/6`` in any of the six cells (Section 8, F4).

    Cells are ``(size, alpha)`` for sizes ``N0``, ``10x``, ``100x`` by alpha 0.05 and 0.10;
    ``p_F4 = (1 + #{FRR*_b <= alpha}) / (B + 1)`` is the caller's. Compared exactly; pass a
    ``Fraction`` for a p on the limit, since a float is read as its binary value.
    """
    expected = [(size, alpha) for size in F4_SIZES for alpha in F4_ALPHA_KEYS]
    if set(p_cells) != set(expected):
        raise ValueError(f"F4 needs exactly the six cells {expected}, got {sorted(p_cells)}")
    exact = {cell: _probability(p_cells[cell], cell) for cell in expected}
    return {
        "cells": {f"{size}/{alpha}": float(p) for (size, alpha), p in exact.items()},
        "holds": any(p < level for p in exact.values()),
    }


# --- The sentence of 8.2.5 (no decision) -----------------------------------------------


def _interval_of(reading: Mapping[str, Any], what: str) -> Reading:
    return {key: float(_get(reading, key, what)) for key in ("point", "ci_low", "ci_high")}


def _direction(delta: Mapping[str, float], beside: Mapping[str, float]) -> str:
    """8.2.5 "Direction, per size"; both rules at once give "both directions" (U23).

    Wholly below or above 0: the 95% interval's upper end < 0 or lower end > 0.
    """
    margin_more = delta["ci_high"] < 0 or beside["ci_low"] > 0
    c_more = delta["ci_low"] > 0 or beside["ci_high"] < 0
    if margin_more and c_more:
        return BOTH_DIRECTIONS
    if margin_more:
        return MARGIN_MORE
    return C_MORE if c_more else NO_DIFFERENCE


def _sentence_size(
    margin_frr: tuple[int, int], delta: Mapping[str, Any], beside: Mapping[str, Any]
) -> Reading:
    fires, rows = margin_frr
    delta_interval = _interval_of(delta, "delta_margin")
    beside_interval = _interval_of(beside, "deployed_minus_c")
    return {
        "margin_frr": {
            "fires": fires,
            "rows": rows,
            "frr": fires / rows,
            "in_band": band_side(fires, rows, FRR_BAND) == "in",
        },
        "delta_margin": delta_interval,
        "deployed_minus_c": beside_interval,
        "direction": _direction(delta_interval, beside_interval),
        "sentence_not_used": _flag(delta, "passes", "delta_margin"),
    }


def sentence_readings(
    *,
    margin_frr: Mapping[str, tuple[int, int]],
    delta_margin: Mapping[str, Mapping[str, Any]],
    deployed_minus_c: Mapping[str, Mapping[str, Any]],
    claim_a: str,
    claim_b: str,
) -> Reading:
    """The named readings behind "a margin calibrated once needs no correction and answers as
    often" (8.2.5). They carry no decision and no label.

    Per size ``10x`` and ``100x``: whether the deployed margin's FRR ``(fires, rows)`` lies
    in ``[0.025, 0.075]``; ``delta_margin`` (:func:`comparison`) and the deployed margin's
    strict rate minus C's, with intervals; the direction; ``sentence_not_used`` where
    ``delta_margin`` passes. ``applies``: Claim A met, Claim B not met, and the sentence
    used at one size at least (8.2.5: "If Delta_margin passes (8.2.6) at a size ... the
    sentence is not used for that size, and not at all if it passes at both sizes.").
    """
    _one_of(claim_a, CLAIM_LABELS, "Claim A")
    _one_of(claim_b, CLAIM_LABELS, "Claim B")
    sizes = {
        size: _sentence_size(
            _get(margin_frr, size, "margin FRR"),
            _get(delta_margin, size, "delta_margin"),
            _get(deployed_minus_c, size, "deployed_minus_c"),
        )
        for size in COMPONENT_SIZES
    }
    unused_everywhere = all(s["sentence_not_used"] for s in sizes.values())
    return {
        "applies": claim_a == "met" and claim_b == "not met" and not unused_everywhere,
        "margin_frr_in_band_at_both_sizes": all(
            s["margin_frr"]["in_band"] for s in sizes.values()
        ),
        "sizes": sizes,
    }


# --- Hub diagnostic (8.2.7; U20) -------------------------------------------------------


def _hub_inputs(top_sha: ArrayLike, false_fire: ArrayLike) -> tuple[NDArray[np.str_], BoolArray]:
    sha = np.asarray(top_sha, dtype=np.str_)
    fired = np.asarray(false_fire)
    if fired.dtype != np.bool_ or sha.ndim != 1 or fired.shape != sha.shape:
        raise ValueError("top_sha and false_fire must be aligned 1-D arrays; false_fire boolean")
    return sha, fired


def hub_diagnostic(top_sha: ArrayLike, false_fire: ArrayLike) -> Reading:
    """The share of ``100x`` I-a false fires whose top item is the most frequent one (8.2.7).

    ``top_sha`` and ``false_fire`` are per row of one cell (the runner passes C's fires at
    alpha 0.05, and every other rule's beside, U20). Items tied for most frequent are all
    listed. Ties break by the lowest ``top_item_sha`` (the author's freeze review of
    2026-12-06): ``hub_sha`` is the first in sorted order, its ``share`` is the 0.10 trigger,
    and ``tied_share`` reports the combined share of every tied item beside it.
    ``above_limit``: the share is above 0.10, compared exactly; results are then also
    reported without the hub item's rows and no label changes. No false fire: ``None``.
    """
    sha, fired = _hub_inputs(top_sha, false_fire)
    counts = Counter(str(item) for item in sha[fired])
    false_fires = int(np.count_nonzero(fired))
    if false_fires == 0:
        return {
            "false_fires": 0,
            "hub_sha": None,
            "hub_count": 0,
            "share": None,
            "tied": [],
            "tied_share": None,
            "above_limit": False,
        }
    hub_count = max(counts.values())
    tied = sorted(item for item, count in counts.items() if count == hub_count)
    return {
        "false_fires": false_fires,
        "hub_sha": tied[0],
        "hub_count": hub_count,
        "share": hub_count / false_fires,
        "tied": tied,
        "tied_share": len(tied) * hub_count / false_fires,
        "above_limit": Fraction(hub_count, false_fires) > HUB_SHARE_LIMIT,
    }


def hub_rows(top_sha: ArrayLike, false_fire: ArrayLike, hub: Collection[str]) -> BoolArray:
    """ "Those rows" of 8.2.7: the false fires whose top item is a hub item (U20).

    The runner's ``keep`` for the readings without hub rows is the negation.
    """
    if isinstance(hub, str):
        raise ValueError("pass a collection of hub items, not one string")
    sha, fired = _hub_inputs(top_sha, false_fire)
    return np.asarray(fired & np.isin(sha, sorted(hub)), dtype=np.bool_)
