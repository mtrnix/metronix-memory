"""Tests for the held-out verdicts of Amendment 2 (``docs/research/PROPOSAL.md`` 8.2.5-8.2.7).

Toy numbers only: no data is read, no text is scored, no resample is drawn from data.
"""

from __future__ import annotations

import copy
import math
import random
from collections.abc import Mapping, Sequence
from fractions import Fraction
from typing import Any

import numpy as np
import pytest

from research.abstention.amendment2.verdicts import (
    COMPARISON_KEYS,
    F4_LEVEL,
    F5_SIZES,
    FRR_BAND,
    HOLM_FAMILY,
    SCORER_ROLES,
    SECONDARY_FRR_BAND,
    answer_rate_component,
    band_side,
    claim_a,
    claim_b,
    comparison,
    f4_outcome,
    f5_outcome,
    frr_component,
    frr_components,
    holm,
    hub_diagnostic,
    hub_rows,
    labels,
    replication,
    scorer_readings,
    sentence_readings,
    transfer_check,
)
from research.abstention.experiments import amend2_dev

ROWS = 1505  # held-out I-a rows per size (8.2.6)
IN_BAND = 75  # 75 / 1505 = 0.0498
LABEL_KEYS_OF_THE_DESIGN = frozenset(
    {"component", "frr_component", "answer_rate_component", "passes", "fails", "holds"}
    | {"side", "sides", "sentence"}
)


def _constant(value: float, resamples: int = 40) -> np.ndarray:
    """Every percentile of a constant array is that value."""
    return np.full(resamples, value)


def _interval(low: float, high: float) -> dict[str, Any]:
    """A comparison whose 2.5th and 97.5th percentiles are exactly ``low`` and ``high``.

    20 lows and 20 highs: the 2.5th percentile sits at position 0.975 (both neighbours low),
    the 97.5th at 38.025 (both neighbours high).
    """
    return comparison((low + high) / 2, np.array([low] * 20 + [high] * 20))


def _passing(passes: bool) -> dict[str, Any]:
    return comparison(0.02, _constant(0.01)) if passes else comparison(-0.01, _constant(-0.01))


def _comparisons(*passing: bool) -> dict[str, dict[str, Any]]:
    return {key: _passing(p) for key, p in zip(COMPARISON_KEYS, passing, strict=True)}


def _f5(failures: int) -> dict[str, Any]:
    """F5 with the law failing (observed above prediction) at the first ``failures`` sizes."""
    bands = {
        size: (0.01, 0.05) if index < failures else (-0.02, 0.02)
        for index, size in enumerate(F5_SIZES)
    }
    return f5_outcome(bands)


def _frr(
    ten: int = IN_BAND, hundred: int = IN_BAND, secondary: tuple[int, int] = (150, 150)
) -> dict[str, Any]:
    return frr_components(
        {
            "0.05": {"10x": (ten, ROWS), "100x": (hundred, ROWS)},
            "0.1": {"10x": (secondary[0], ROWS), "100x": (secondary[1], ROWS)},
        }
    )


def _parts(
    frr: Mapping[str, Any] | None = None,
    f5_failures: int = 0,
    passing: Sequence[bool] = (True, True, True, True),
) -> dict[str, Any]:
    """One scorer's labelled parts. F5 at alpha 0.10 always holds and the secondary FRR band
    is met: a label that read either secondary reading would differ (8.2.1)."""
    return {
        "frr_component": _frr() if frr is None else frr,
        "f5": {"0.05": _f5(f5_failures), "0.1": _f5(4)},
        "comparisons": _comparisons(*passing),
    }


def _all_scorers(**changed: dict[str, Any]) -> dict[str, dict[str, Any]]:
    scorers = {name: _parts() for name in ("bge-small", "minilm", "e5-base", "bm25")}
    return {**scorers, **{name.replace("_", "-"): parts for name, parts in changed.items()}}


def _key_paths(tree: Any, path: tuple[str, ...] = ()) -> list[tuple[str, ...]]:
    """Every key path of a nested reading, F4's subtree included."""
    if isinstance(tree, Mapping):
        paths: list[tuple[str, ...]] = []
        for key, value in tree.items():
            paths += [(*path, key), *_key_paths(value, (*path, key))]
        return paths
    if isinstance(tree, list | tuple):
        return [p for item in tree for p in _key_paths(item, path)]
    return []


def _strings(tree: Any) -> list[str]:
    if isinstance(tree, Mapping):
        return [*map(str, tree), *(s for value in tree.values() for s in _strings(value))]
    if isinstance(tree, list | tuple):
        return [s for item in tree for s in _strings(item)]
    return [tree] if isinstance(tree, str) else []


# --- FRR component (8.2.6) -------------------------------------------------------------


@pytest.mark.parametrize(
    ("fires", "side"), [(37, "below"), (38, "in"), (112, "in"), (113, "above")]
)
def test_band_side_of_1505_rows_by_hand(fires: int, side: str) -> None:
    result = band_side(fires, ROWS, FRR_BAND)

    assert result == side


@pytest.mark.parametrize(
    ("ten", "hundred", "component"),
    [
        (38, 112, "met"),
        (38, 113, "failed"),
        (37, 112, "not met"),
        (37, 113, "failed"),
        (113, 38, "failed"),
        (37, 37, "not met"),
        (112, 37, "not met"),
    ],
)
def test_frr_component_by_band_at_both_sizes_by_hand(
    ten: int, hundred: int, component: str
) -> None:
    sides = {"10x": band_side(ten, ROWS, FRR_BAND), "100x": band_side(hundred, ROWS, FRR_BAND)}

    result = frr_component(sides)

    assert result == component


def test_band_limits_are_inclusive() -> None:
    rows = 1520  # 38 / 1520 = 1/40 and 114 / 1520 = 3/40 exactly

    sides = [band_side(fires, rows, FRR_BAND) for fires in (37, 38, 114, 115)]

    assert (Fraction(1, 40), Fraction(3, 40)) == FRR_BAND
    assert sides == ["below", "in", "in", "above"]


def test_band_side_refuses_impossible_counts() -> None:
    for fires, rows in ((-1, 10), (11, 10), (0, 0), (True, 10), (2.0, 10)):
        with pytest.raises(ValueError):
            band_side(fires, rows, FRR_BAND)  # type: ignore[arg-type]


def test_frr_component_refuses_a_missing_size_or_an_unknown_side() -> None:
    for sides in ({"10x": "in"}, {"10x": "in", "100x": "inside"}):
        with pytest.raises(ValueError):
            frr_component(sides)


def test_secondary_alpha_band_is_reported_and_never_labels_a_claim() -> None:
    primary_met = _frr(secondary=(60, 300))  # secondary: 60/1505 below, 300/1505 above
    primary_failed = _frr(ten=200, secondary=(150, 150))

    met = labels(_all_scorers(bge_small=_parts(frr=primary_met)))
    failed = labels(_all_scorers(bge_small=_parts(frr=primary_failed)))

    assert (Fraction(1, 20), Fraction(3, 20)) == SECONDARY_FRR_BAND
    assert set(primary_met) == {"0.05", "secondary_0.1"}
    assert primary_met["secondary_0.1"] == {
        "sides": {"10x": "below", "100x": "above"},
        "component": "failed",
    }
    assert primary_met["0.05"]["component"] == "met"
    assert met["claim_a"]["label"] == "met"
    assert primary_failed["secondary_0.1"]["component"] == "met"
    assert failed["claim_a"]["label"] == "not met"


def test_u_at_n0_is_reported_against_the_primary_band_as_a_transfer_check() -> None:
    result = transfer_check(37, ROWS)

    assert result == {"fires": 37, "rows": ROWS, "frr": 37 / ROWS, "side": "below"}


# --- F5 (Section 8, amended; 8.2.10) ---------------------------------------------------


@pytest.mark.parametrize(
    ("failures", "holds"), [(0, False), (1, False), (2, True), (3, True), (4, True)]
)
def test_f5_holds_only_when_the_law_fails_at_two_or_more_sizes(failures: int, holds: bool) -> None:
    result = _f5(failures)

    assert result["holds"] is holds
    assert sum(result["sizes"][size]["fails"] for size in F5_SIZES) == failures


def test_f5_side_names_the_side_of_each_failure() -> None:
    bands = {"3x": (0.01, 0.03), "10x": (-0.03, -0.01), "30x": (0.0, 0.02), "100x": (-0.02, 0.0)}

    result = f5_outcome(bands)

    assert result["sizes"] == {
        "3x": {"fails": True, "side": "observed above prediction"},
        "10x": {"fails": True, "side": "observed below prediction"},
        "30x": {"fails": False, "side": None},
        "100x": {"fails": False, "side": None},
    }
    assert result["holds"] is True


def test_f5_outcome_refuses_a_missing_size_or_an_undefined_band() -> None:
    complete = {size: (-0.01, 0.01) for size in F5_SIZES}
    broken = [
        {k: v for k, v in complete.items() if k != "30x"},
        {**complete, "10x": (float("nan"), 0.01)},
        {**complete, "10x": (0.02, 0.01)},
    ]

    for bands in broken:
        with pytest.raises(ValueError):
            f5_outcome(bands)


# --- Claims (8.2.6, review of 2026-12-06) ------------------------------------------------


@pytest.mark.parametrize(
    ("frr", "failures", "label"),
    [
        ("met", 0, "met"),
        ("met", 1, "met"),
        ("met", 2, "not met"),
        ("failed", 0, "not met"),
        ("not met", 0, "not met"),
        ("failed", 2, "not met"),
    ],
)
def test_claim_a_needs_frr_met_and_f5_not_holding(frr: str, failures: int, label: str) -> None:
    result = claim_a(frr, _f5(failures))

    assert result == label


def test_comparison_passes_only_when_the_lower_2_5_percentile_is_above_zero() -> None:
    at_zero = np.array([-1.0, 0.0, *[1.0] * 39])  # 41 values: the 2.5th percentile is the 2nd
    just_above = np.array([-1.0, 1e-9, *[1.0] * 39])

    zero = comparison(0.3, at_zero)
    above = comparison(0.3, just_above)

    assert zero["lower_2_5"] == 0.0 and zero["passes"] is False
    assert above["lower_2_5"] == 1e-9 and above["passes"] is True
    assert zero["ci_low"] == zero["lower_2_5"] and zero["ci_high"] == 1.0
    assert zero["p_one_sided"] == pytest.approx(3 / 42)
    assert above["p_one_sided"] == pytest.approx(2 / 42)


def test_comparison_p_counts_non_positive_defined_deltas_plus_one() -> None:
    deltas = np.array([-0.1, 0.0, 0.2, 0.3, np.nan])

    result = comparison(0.1, deltas)

    assert result["p_one_sided"] == pytest.approx(3 / 5)
    assert result["undefined"] == 1
    assert result["ci_low"] == pytest.approx(-0.1 + 0.075 * 0.1)  # position 0.075 of 0..3
    assert result["ci_high"] == pytest.approx(0.2 + 0.925 * 0.1)  # position 2.925
    assert result["point"] == 0.1


def _linear_percentile(values: Sequence[float], percent: Fraction) -> Fraction:
    """NumPy's default (linear) percentile, by hand in exact arithmetic."""
    ordered = sorted(Fraction(v) for v in values)
    position = (len(ordered) - 1) * percent / 100
    below = math.floor(position)
    above = min(below + 1, len(ordered) - 1)
    return ordered[below] + (position - below) * (ordered[above] - ordered[below])


def test_comparison_interval_is_the_linear_2_5_and_97_5_percentiles_by_hand() -> None:
    rng = np.random.default_rng(3)
    for size in (7, 40, 41, 10_000):
        deltas = rng.integers(-30, 60, size) / 282  # strict-rate differences on a lattice

        result = comparison(0.0, deltas)

        low = _linear_percentile(deltas.tolist(), Fraction(5, 2))
        high = _linear_percentile(deltas.tolist(), Fraction(195, 2))
        assert result["lower_2_5"] == pytest.approx(float(low), abs=1e-15)
        assert result["ci_low"] == result["lower_2_5"]
        assert result["ci_high"] == pytest.approx(float(high), abs=1e-15)
        assert result["passes"] is (result["lower_2_5"] > 0)


def test_comparison_refuses_when_no_resample_is_defined() -> None:
    for deltas in (np.array([np.nan, np.nan]), np.array([]), np.array([0.1, np.inf])):
        with pytest.raises(ValueError):
            comparison(0.0, deltas)


@pytest.mark.parametrize("failing", range(4))
def test_claim_b_needs_all_four_comparisons(failing: int) -> None:
    passing = [index != failing for index in range(4)]

    one_fails = claim_b(answer_rate_component(_comparisons(*passing)))
    all_pass = claim_b(answer_rate_component(_comparisons(True, True, True, True)))

    assert one_fails == "not met"
    assert all_pass == "met"


def test_answer_rate_component_refuses_any_set_but_the_four_comparisons() -> None:
    four = _comparisons(True, True, True, True)
    wrong = [
        {k: v for k, v in four.items() if k != "gap/100x"},
        {**four, "margin/N0": _passing(True)},
        {**four, "gap/10x": {"point": 0.1}},
    ]

    for comparisons in wrong:
        with pytest.raises(ValueError):
            answer_rate_component(comparisons)


def test_replications_are_judged_claim_by_claim() -> None:
    per_scorer = _all_scorers(
        minilm=_parts(passing=(True, True, False, True)),
        e5_base=_parts(frr=_frr(ten=30)),
    )

    result = labels(per_scorer)

    assert result["replications"]["minilm"] == {
        "claim_a": "replicated",
        "claim_b": "not replicated",
        "parts": {
            "frr_component": "met",
            "f5": "does not hold",
            "f5_sides": {},
            "answer_rate_component": "not met",
        },
    }
    assert result["replications"]["e5-base"]["claim_a"] == "not replicated"
    assert result["replications"]["e5-base"]["claim_b"] == "replicated"
    assert result["replications"]["e5-base"]["parts"]["frr_component"] == "not met"
    assert result["claim_a"]["label"] == "met" and result["claim_b"]["label"] == "met"


def test_replication_reports_the_f5_sides_beside_each_claim() -> None:
    result = replication("met", _f5(2), "met")

    assert result["claim_a"] == "not replicated"
    assert result["claim_b"] == "replicated"
    assert result["parts"]["f5"] == "holds"
    assert result["parts"]["f5_sides"] == {
        "3x": "observed above prediction",
        "10x": "observed above prediction",
    }


def test_claim_labels_are_decided_on_bge_small_with_the_parts_beside() -> None:
    per_scorer = _all_scorers(
        bge_small=_parts(f5_failures=2, passing=(True, False, True, True)),
        minilm=_parts(frr=_frr(ten=200)),
    )

    result = labels(per_scorer)

    assert result["claim_a"] == {
        "scorer": "bge-small",
        "label": "not met",
        "frr_component": "met",
        "f5": "holds",
        "f5_sides": {"3x": "observed above prediction", "10x": "observed above prediction"},
    }
    assert result["claim_b"]["scorer"] == "bge-small"
    assert result["claim_b"]["label"] == "not met"
    assert result["claim_b"]["comparisons"]["margin/100x"]["passes"] is False
    assert set(result["claim_b"]["comparisons"]) == set(COMPARISON_KEYS)


def test_labels_refuse_a_missing_labelled_scorer_or_an_unknown_scorer() -> None:
    complete = _all_scorers()
    wrong = [
        {k: v for k, v in complete.items() if k != "e5-base"},
        {**complete, "mpnet": _parts()},
        {**complete, "bge-small": {"f5": {}, "comparisons": {}}},
    ]

    for per_scorer in wrong:
        with pytest.raises(ValueError):
            labels(per_scorer)


def test_scope_scorer_readings_hold_numbers_only_and_there_is_no_combined_label() -> None:
    comparisons = {
        key: {**c, "p_holm": 0.2} for key, c in _comparisons(True, False, True, False).items()
    }
    f4 = f4_outcome({(s, a): 0.5 for s in ("N0", "10x", "100x") for a in ("0.05", "0.1")})
    numbers = {
        "comparisons": comparisons,
        "u_transfer_n0": transfer_check(70, ROWS),
        "f5": {"0.05": {"sizes": {"10x": {"band": [0.01, 0.03], "observed": 0.3}}}},
        "f4": f4,
        "without_hub": {"frr_component": _frr(), "f4": f4},
    }
    parts = {
        "frr_component": _frr(),
        "answer_rate_component": "not met",
        "f5": {"0.05": _f5(2)},
        "sentence": {"applies": True},
    }

    scope = scorer_readings("scope", numbers, parts)
    all_labels = labels(_all_scorers())

    assert [p for p in _key_paths(scope) if p[-1] in LABEL_KEYS_OF_THE_DESIGN] == []
    assert scope["role"] == "scope"
    # 8.2.14: "BM25 is a scope statement with no decision": F4's numbers, not "holds"
    assert scope["f4"] == {"cells": f4["cells"]} and "holds" in f4
    assert scope["without_hub"]["f4"] == {"cells": f4["cells"]}
    assert scope["comparisons"]["margin/10x"]["p_holm"] == 0.2
    assert scope["comparisons"]["margin/10x"]["ci_low"] == 0.01
    assert scope["u_transfer_n0"] == {"fires": 70, "rows": ROWS, "frr": 70 / ROWS}
    assert scope["f5"]["0.05"]["sizes"]["10x"]["band"] == [0.01, 0.03]
    assert set(all_labels) == {"claim_a", "claim_b", "replications", "scope"}
    assert all_labels["scope"] == {"bm25": "reported with no label"}
    assert not {"CONFIRMED", "NOT CONFIRMED"} & set(_strings(all_labels))


def test_scope_scorer_keeps_the_descriptive_label_of_the_hub_variant() -> None:
    numbers = {"without_hub": {"label": "without hub rows", "rows_dropped": 3}}

    scope = scorer_readings("scope", numbers, {})

    assert scope["without_hub"] == {"label": "without hub rows", "rows_dropped": 3}


def test_labelled_scorer_readings_merge_numbers_and_parts_and_refuse_a_shared_leaf() -> None:
    numbers = {"f5": {"0.05": {"sizes": {"10x": {"band": [0.01, 0.03]}}}}, "top1": 0.4}
    parts = {"f5": {"0.05": {"sizes": {"10x": {"fails": True}}, "holds": False}}}

    merged = scorer_readings("decides", numbers, parts)

    assert merged == {
        "role": "decides",
        "f5": {"0.05": {"sizes": {"10x": {"band": [0.01, 0.03], "fails": True}}, "holds": False}},
        "top1": 0.4,
    }
    with pytest.raises(ValueError):
        scorer_readings("replication", numbers, {"top1": 0.5})
    with pytest.raises(ValueError):
        scorer_readings("replication", {"role": "scope"}, {})
    with pytest.raises(ValueError):
        scorer_readings("overall", numbers, parts)


def test_verdicts_do_not_mutate_their_inputs() -> None:
    per_scorer = _all_scorers(minilm=_parts(f5_failures=3))
    numbers = {"comparisons": _comparisons(True, True, False, False), "f4": {"holds": False}}
    parts = {"frr_component": _frr()}
    before = copy.deepcopy((per_scorer, numbers, parts))

    labels(per_scorer)
    scorer_readings("scope", numbers, parts)
    scorer_readings("decides", numbers, parts)

    assert (per_scorer, numbers, parts) == before


def test_scorer_roles_name_the_four_scorers_of_the_development_stage() -> None:
    assert set(SCORER_ROLES) == set(amend2_dev.SCORERS)
    assert dict(SCORER_ROLES) == {
        "bge-small": "decides",
        "minilm": "replication",
        "e5-base": "replication",
        "bm25": "scope",
    }


# --- Holm (8.2.7) ----------------------------------------------------------------------


def _holm_rejects(p: Sequence[Fraction], level: Fraction) -> list[bool]:
    """Holm's step-down procedure at ``level``: reject in order while p_(k) <= level/(n-k)."""
    rejected = [False] * len(p)
    for rank, index in enumerate(sorted(range(len(p)), key=lambda i: p[i])):
        if p[index] * (len(p) - rank) > level:
            break
        rejected[index] = True
    return rejected


def _holm_brute_force(p: Sequence[Fraction]) -> list[Fraction]:
    """Each hypothesis's adjusted p: the smallest level <= 1 that rejects it, else 1."""
    n = len(p)
    levels = sorted({q * (n - rank) for rank, q in enumerate(sorted(p))} | {Fraction(1)})
    levels = [level for level in levels if level <= 1]
    return [next((lv for lv in levels if _holm_rejects(p, lv)[i]), Fraction(1)) for i in range(n)]


def test_holm_adjusts_by_hand_and_needs_sixteen() -> None:
    p_values = {"d": 0.04, "b": 0.01, "a": 0.005, "c": 0.03}
    fifteen = {f"h{i}": 0.01 for i in range(15)}

    result = holm(p_values, family=4)

    assert result == pytest.approx({"a": 0.02, "b": 0.03, "c": 0.06, "d": 0.06})
    assert list(result) == list(p_values)
    assert HOLM_FAMILY == 16
    with pytest.raises(ValueError):
        holm(fifteen)


def test_holm_equals_the_step_down_procedure_by_brute_force() -> None:
    rng = random.Random(7)
    for _ in range(200):
        p = [Fraction(rng.randint(0, 400), 1000) for _ in range(HOLM_FAMILY)]  # ties likely
        keys = [f"scorer{i // 4}/{i % 4}" for i in range(HOLM_FAMILY)]

        result = holm(dict(zip(keys, map(float, p), strict=True)))

        expected = _holm_brute_force(p)
        assert [result[k] for k in keys] == pytest.approx([float(e) for e in expected])


def test_holm_refuses_p_values_outside_zero_one() -> None:
    for bad in (-0.1, 1.5, float("nan")):
        with pytest.raises(ValueError):
            holm({"a": bad, "b": 0.1}, family=2)


# --- F4 (Section 8, amended) -----------------------------------------------------------


def _f4_cells(special: float | Fraction) -> dict[tuple[str, str], float | Fraction]:
    cells: dict[tuple[str, str], float | Fraction] = {
        (size, alpha): 0.5 for size in ("N0", "10x", "100x") for alpha in ("0.05", "0.1")
    }
    return {**cells, ("100x", "0.1"): special}


def test_f4_holds_if_any_cell_is_below_0_05_over_6() -> None:
    exactly = f4_outcome(_f4_cells(Fraction(1, 120)))
    below = f4_outcome(_f4_cells(83 / 10_001))  # (1 + 82) / (B + 1): 83 * 120 < 10001
    above = f4_outcome(_f4_cells(84 / 10_001))  # 84 * 120 > 10001

    assert Fraction(1, 120) == F4_LEVEL
    assert exactly["holds"] is False
    assert below["holds"] is True
    assert above["holds"] is False
    assert below["cells"]["100x/0.1"] == 83 / 10_001
    assert set(below["cells"]) == {
        f"{s}/{a}" for s in ("N0", "10x", "100x") for a in ("0.05", "0.1")
    }


def test_f4_refuses_anything_but_the_six_cells() -> None:
    six = _f4_cells(0.5)
    wrong = [
        {k: v for k, v in six.items() if k != ("N0", "0.05")},
        {**six, ("3x", "0.05"): 0.5},
        {**six, ("10x", "0.05"): float("nan")},
    ]

    for cells in wrong:
        with pytest.raises(ValueError):
            f4_outcome(cells)


# --- The sentence of 8.2.5 -------------------------------------------------------------


@pytest.mark.parametrize(
    ("delta", "beside", "direction"),
    [
        ((-0.05, -0.01), (-0.02, 0.02), "margin answered more often"),
        ((-0.02, 0.02), (0.01, 0.03), "margin answered more often"),
        ((0.01, 0.05), (-0.02, 0.02), "C answered more often"),
        ((-0.02, 0.02), (-0.03, -0.01), "C answered more often"),
        ((-0.02, 0.02), (-0.02, 0.02), "no difference detected"),
        ((-0.02, 0.0), (0.0, 0.02), "no difference detected"),
        ((-0.05, -0.01), (-0.03, -0.01), "both directions"),
    ],
)
def test_sentence_direction_rules_per_size(
    delta: tuple[float, float], beside: tuple[float, float], direction: str
) -> None:
    result = sentence_readings(
        margin_frr={"10x": (IN_BAND, ROWS), "100x": (IN_BAND, ROWS)},
        delta_margin={"10x": _interval(*delta), "100x": _interval(-0.02, 0.02)},
        deployed_minus_c={"10x": _interval(*beside), "100x": _interval(-0.02, 0.02)},
        claim_a="met",
        claim_b="not met",
    )

    assert result["sizes"]["10x"]["direction"] == direction
    assert result["sizes"]["100x"]["direction"] == "no difference detected"
    assert result["sizes"]["10x"]["delta_margin"]["ci_low"] == delta[0]
    assert result["sizes"]["10x"]["deployed_minus_c"]["ci_high"] == beside[1]


def test_sentence_is_not_used_at_a_size_where_delta_margin_passes() -> None:
    result = sentence_readings(
        margin_frr={"10x": (IN_BAND, ROWS), "100x": (120, ROWS)},
        delta_margin={"10x": _interval(0.01, 0.05), "100x": _interval(-0.02, 0.02)},
        deployed_minus_c={"10x": _interval(-0.02, 0.02), "100x": _interval(-0.02, 0.02)},
        claim_a="met",
        claim_b="not met",
    )

    assert result["applies"] is True
    assert result["sizes"]["10x"]["sentence_not_used"] is True
    assert result["sizes"]["100x"]["sentence_not_used"] is False
    assert result["sizes"]["10x"]["margin_frr"] == {
        "fires": IN_BAND,
        "rows": ROWS,
        "frr": IN_BAND / ROWS,
        "in_band": True,
    }
    assert result["sizes"]["100x"]["margin_frr"]["in_band"] is False
    assert result["margin_frr_in_band_at_both_sizes"] is False


def test_a_margin_frr_below_the_band_is_not_in_band() -> None:
    flat = {"10x": _interval(-0.02, 0.02), "100x": _interval(-0.02, 0.02)}

    result = sentence_readings(
        margin_frr={"10x": (10, ROWS), "100x": (IN_BAND, ROWS)},  # 10 / 1505 = 0.0066
        delta_margin=flat,
        deployed_minus_c=flat,
        claim_a="met",
        claim_b="not met",
    )

    assert result["sizes"]["10x"]["margin_frr"]["in_band"] is False
    assert result["sizes"]["100x"]["margin_frr"]["in_band"] is True
    assert result["margin_frr_in_band_at_both_sizes"] is False


def test_sentence_does_not_apply_when_delta_margin_passes_at_both_sizes() -> None:
    flat = {"10x": _interval(-0.02, 0.02), "100x": _interval(-0.02, 0.02)}

    result = sentence_readings(
        margin_frr={"10x": (IN_BAND, ROWS), "100x": (IN_BAND, ROWS)},
        delta_margin={"10x": _interval(0.01, 0.05), "100x": _interval(0.02, 0.04)},
        deployed_minus_c=flat,
        claim_a="met",
        claim_b="not met",
    )

    assert result["sizes"]["10x"]["sentence_not_used"] is True
    assert result["sizes"]["100x"]["sentence_not_used"] is True
    assert result["applies"] is False


@pytest.mark.parametrize(
    ("a", "b", "applies"),
    [("met", "not met", True), ("met", "met", False), ("not met", "not met", False)],
)
def test_sentence_applies_only_when_claim_a_is_met_and_claim_b_is_not(
    a: str, b: str, applies: bool
) -> None:
    flat = {"10x": _interval(-0.02, 0.02), "100x": _interval(-0.02, 0.02)}

    result = sentence_readings(
        margin_frr={"10x": (IN_BAND, ROWS), "100x": (IN_BAND, ROWS)},
        delta_margin=flat,
        deployed_minus_c=flat,
        claim_a=a,
        claim_b=b,
    )

    assert result["applies"] is applies
    assert result["margin_frr_in_band_at_both_sizes"] is True


# --- Hub diagnostic (8.2.7) ------------------------------------------------------------


def test_hub_share_by_hand_with_ties_and_none_without_false_fires() -> None:
    sha = np.array(["a", "b", "a", "c", "b", "a", "d"])
    fired = np.array([True, True, True, False, True, False, True])
    ten_items = np.array([f"s{i}" for i in range(10)])

    tied = hub_diagnostic(sha, fired)
    none = hub_diagnostic(sha, np.zeros(7, dtype=bool))
    at_limit = hub_diagnostic(ten_items, np.ones(10, dtype=bool))

    assert tied == {
        "false_fires": 5,
        "hub_sha": "a",
        "hub_count": 2,
        "share": 0.4,
        "tied": ["a", "b"],
        "tied_share": 0.8,
        "above_limit": True,
    }
    assert none["share"] is None and none["hub_sha"] is None and none["tied"] == []
    assert none["tied_share"] is None and at_limit["tied_share"] == 1.0
    assert none["above_limit"] is False and none["false_fires"] == 0
    assert at_limit["share"] == 0.1 and at_limit["above_limit"] is False


def test_hub_rows_are_only_the_false_fires_whose_top_item_is_a_hub_item() -> None:
    sha = np.array(["a", "b", "a", "c", "b", "a", "d"])
    fired = np.array([True, True, True, False, True, False, True])

    rows = hub_rows(sha, fired, ["a", "b"])

    np.testing.assert_array_equal(rows, [True, True, True, False, True, False, False])


def test_hub_inputs_must_be_aligned_flags() -> None:
    sha = np.array(["a", "b"])

    for fired in (np.array([1, 0]), np.array([True])):
        with pytest.raises(ValueError):
            hub_diagnostic(sha, fired)
    with pytest.raises(ValueError):
        hub_rows(sha, np.array([True, False]), "a")
