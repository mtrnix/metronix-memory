"""Tests for the held-out statistics of Amendment 2 (``docs/research/PROPOSAL.md`` 8.2.6-8.2.10).

Toy rows, a toy calibration and short draws only; nothing is loaded or embedded.
"""

from __future__ import annotations

import math
from fractions import Fraction
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from research.abstention.amendment2.dev_analysis import (
    SIZES,
    MemoryRows,
    development_readings,
    threshold_of,
)
from research.abstention.amendment2.estimator import Calibration, frr_hat, tau_hat
from research.abstention.amendment2.heldout_pairs import ALPHA_KEYS
from research.abstention.amendment2.heldout_stats import (
    BOOTSTRAP_RESAMPLES,
    CONDITIONAL,
    REFITTED,
    Cell,
    DevelopmentSide,
    RunStopped,
    SizeCells,
    bootstrap_weights,
    cells,
    development_side,
    f4_p,
    guard_resample_uses,
    interval,
    logit_slope,
    logit_slopes,
    memory_table,
    paired_delta,
    procedure_and_f5,
    resample,
    size_reading,
    summarize,
    weighted_matched_threshold,
)
from research.abstention.amendment2.resamples import development_draws, procedure_draws
from research.abstention.amendment2.rows import SCORE_COLUMNS
from research.abstention.experiments import amend2_heldout_analysis as analysis
from research.abstention.experiments.common import cell_rng, read_csv_gz, write_csv_gz
from research.abstention.experiments.step2_analysis import (
    bootstrap_draws,
    matched_threshold,
    percentile_interval,
    rows_of,
)

CLUSTERS = tuple(f"h{i:02d}" for i in range(12))
FACTOR_OF = {"N0": 1, "3x": 3, "10x": 10, "30x": 30, "100x": 100}
Row = dict[str, str]


def _row(category: str, size: str, query: str, top: np.ndarray, evidence: bool, sha: str) -> Row:
    scores = {c: repr(float(v)) for c, v in zip(SCORE_COLUMNS, top, strict=True)}
    return {"category": category, "size": size, "query_id": query, "haystack_id": f"{query}-h",
            **scores, "top_is_evidence": str(evidence), "n_top_ties": "0",
            "evidence_best_score": "", "evidence_best_rank": "", "top_item_sha": sha}  # fmt: skip


def _top(rng: np.random.Generator, shift: float, tied: bool) -> np.ndarray:
    top = np.sort(rng.gumbel(size=60) * 0.05 + 0.5 + shift)[::-1][:21]
    if tied:
        top[1:] = top[1]  # D_2..D_20 are 0: the gap statistic is undefined
    return top


def _toy_rows(seed: int = 5) -> list[Row]:
    """Per question and size: 5 I-a rows and one III (or II-a) row; I-b at N0."""
    rng = np.random.default_rng(seed)
    rows = []
    for q_index, query in enumerate(CLUSTERS):
        own = "III" if q_index % 4 != 3 else "II-a"
        for s_index, size in enumerate(SIZES):
            kinds = [("I-a", 5, 0.0), (own, 1, 0.08)] + ([("I-b", 1, 0.0)] * (size == "N0"))
            for category, count, bump in kinds:
                for h in range(count):
                    tied = (q_index + h + s_index) % 9 == 0
                    top = _top(rng, 0.02 * s_index + bump, tied)
                    evidence = category == "III" and bool(rng.random() < 0.6)
                    sha = f"sha{int(rng.integers(0, 6))}"
                    rows.append(_row(category, size, query, top, evidence, sha))
    return rows


def _frozen() -> dict[str, Any]:
    c = {"0.05": {"1": 0.74, "3": 0.76, "10": 0.78, "30": 0.80, "100": 0.82}}
    c["0.1"] = {m: t - 0.02 for m, t in c["0.05"].items()}
    by_m = {a: {m: c[a][m] + 0.005 for m in ("3", "10", "30", "100")} for a in c}
    return {
        "c": c,
        "margin_deployed": {"0.05": 0.04, "0.1": 0.03},
        "o_dev": {a: {s: 0.75 + 0.02 * i for i, s in enumerate(SIZES)} for a in c},
        "bound_inversion": by_m,
        "p3_shift": {"not_computed": "no positive tail scale"},
        "own_haystack": {a: {m: t - 0.01 for m, t in by_m[a].items()} for a in c},
    }


@pytest.fixture(scope="module")
def toy() -> tuple[MemoryRows, np.ndarray]:
    rows = _toy_rows()
    return memory_table(rows), np.array([r["top_item_sha"] for r in rows])


def _cells(toy: tuple[MemoryRows, np.ndarray], size: str, alpha: float) -> SizeCells:
    table, sha = toy
    return cells(table, sha, CLUSTERS, _frozen(), size, alpha)


def _same(left: dict[str, float], right: dict[str, float]) -> bool:
    return left.keys() == right.keys() and all(
        (math.isnan(left[k]) and math.isnan(right[k])) or left[k] == right[k] for k in left
    )


def test_weighted_matched_threshold_equals_matched_threshold_on_repeated_values() -> None:
    rng = np.random.default_rng(0)
    for _ in range(200):
        n = int(rng.integers(1, 30))
        values = rng.integers(0, 8, n).astype(np.float64)
        values[rng.random(n) < 0.1] = -math.inf
        weights = rng.integers(0, 4, n)
        weights[int(rng.integers(0, n))] += 1
        allowed = int(rng.integers(0, weights.sum() + 2))

        found = weighted_matched_threshold(values, weights.astype(np.float64), allowed)

        assert found == matched_threshold(np.repeat(values, weights), allowed)


def test_weighted_matched_threshold_never_returns_an_undrawn_value() -> None:
    values = np.array([0.0, 1.0, 3.0])

    found = weighted_matched_threshold(values, np.array([0.0, 1.0, 1.0]), 2)

    assert found == 1.0  # 0.0 has every drawn weight above it, but it was not drawn
    with pytest.raises(ValueError):
        weighted_matched_threshold(values, np.zeros(3), 0)
    with pytest.raises(ValueError):
        weighted_matched_threshold(values, np.ones(3), -1)


def test_unit_weights_reproduce_development_readings(
    toy: tuple[MemoryRows, np.ndarray],
) -> None:
    table, _ = toy
    for alpha in (0.05, 0.1):
        expected = development_readings(table, _frozen(), alpha)["sizes"]
        for size in SIZES:
            reading = size_reading(_cells(toy, size, alpha), np.ones(len(CLUSTERS)))

            dev = expected[size]
            assert (reading["null_rows"], reading["answer_rows"], reading["abstain_rows"]) == (
                dev["null_rows"], dev["answer_rows"], dev["abstention_rows"])  # fmt: skip
            assert reading["null_fires/C"] == dev["c_fires"]
            for rule, rate in dev["frr"].items():
                assert reading[f"frr/{rule}"] == rate
                assert reading[f"plain/{rule}"] == dev["plain"][rule]
                assert reading[f"strict/{rule}"] == dev["strict"][rule]
                assert reading[f"abstention/{rule}"] == dev["abstention_fire"][rule]
            for rule, tau in dev["thresholds"].items():
                assert reading[f"threshold/{rule}"] == tau
            assert reading["top1"] == dev["top1_no_abstention"]


def _typed(rows: list[Row]) -> list[dict[str, Any]]:
    """The rows as a stage holds them before writing: float scores, Python bools."""
    return [{**r, **{c: float(r[c]) for c in SCORE_COLUMNS},
             "top_is_evidence": r["top_is_evidence"] == "True"} for r in rows]  # fmt: skip


def _table_of(records: list[dict[str, Any]]) -> MemoryRows:
    """``MemoryRows`` built straight from typed records, without ``memory_table``."""
    return MemoryRows(
        category=np.array([r["category"] for r in records]),
        size=np.array([r["size"] for r in records]),
        query_id=np.array([r["query_id"] for r in records]),
        top=np.array([[r[c] for c in SCORE_COLUMNS] for r in records], dtype=np.float64),
        top_is_evidence=np.array([r["top_is_evidence"] for r in records], dtype=np.bool_),
    )


def _dev_points(dev: dict[str, Any]) -> dict[str, Any]:
    """One size of ``development_readings`` under the keys of ``size_reading``."""
    points = {"null_rows": dev["null_rows"], "answer_rows": dev["answer_rows"],
              "abstain_rows": dev["abstention_rows"], "null_fires/C": dev["c_fires"],
              "top1": dev["top1_no_abstention"]}  # fmt: skip
    blocks = {"frr": "frr", "plain": "plain", "strict": "strict", "abstention": "abstention_fire"}
    for name, block in blocks.items():
        points |= {f"{name}/{rule}": rate for rule, rate in dev[block].items()}
    return points | {f"threshold/{rule}": tau for rule, tau in dev["thresholds"].items()}


def test_point_path_read_back_from_csv_equals_development_readings(tmp_path: Path) -> None:
    # Arrange: typed rows written and read back as the runner reads them; the same typed rows
    # as the development stage holds them (U34)
    records = _typed(_toy_rows())
    write_csv_gz(tmp_path / "rows_toy.csv.gz", records)
    config = {
        "constants": {"stream_keys": {"toy": "toy"}},
        "scorers": {"toy": {"frozen": _frozen()}},
    }
    back = read_csv_gz(tmp_path / "rows_toy.csv.gz")
    data = analysis.scorer_data("toy", config, back, CLUSTERS, analysis.Resamples(2, 2))

    # Act
    found = analysis.grid(data, SIZES)

    # Assert
    typed, strict_differs = _table_of(records), False
    for alpha in ALPHA_KEYS:
        expected = development_readings(typed, _frozen(), float(alpha))["sizes"]
        for size in SIZES:
            point = {key: r["point"] for key, r in summarize(found[(alpha, size)][1]).items()}
            dev = _dev_points(expected[size])
            assert {key: point[key] for key in dev} == dev, (alpha, size)
            strict_differs |= point["strict/C"] != point["plain/C"]
    assert strict_differs  # a "False" read as true would make every strict rate the plain one


def _repeated(toy: tuple[MemoryRows, np.ndarray], draw: np.ndarray) -> tuple[MemoryRows, Any]:
    """The drawn questions' rows, each copy under its own id."""
    table, sha = toy
    parts = [(np.flatnonzero(table.query_id == CLUSTERS[c]), f"{CLUSTERS[c]}#{k:03d}")
             for k, c in enumerate(draw)]  # fmt: skip
    index = np.concatenate([p for p, _ in parts])
    ids = np.concatenate([np.full(p.size, name) for p, name in parts])
    rows = MemoryRows(table.category[index], table.size[index], ids, table.top[index],
                      table.top_is_evidence[index])  # fmt: skip
    return rows, (sha[index], tuple(sorted(set(ids.tolist()))))


def test_resample_reading_equals_reading_on_explicitly_repeated_rows(
    toy: tuple[MemoryRows, np.ndarray],
) -> None:
    draws = bootstrap_draws(len(CLUSTERS), 4, np.random.default_rng(9))
    for draw in draws:
        weights = np.bincount(draw, minlength=len(CLUSTERS)).astype(np.float64)
        repeated, (sha, ids) = _repeated(toy, draw)
        for size, alpha in (("N0", 0.05), ("10x", 0.05), ("100x", 0.1)):
            weighted = size_reading(_cells(toy, size, alpha), weights)

            plain = size_reading(cells(repeated, sha, ids, _frozen(), size, alpha),
                                 np.ones(len(ids)))  # fmt: skip

            assert _same(weighted, plain)


def test_oho_leaves_floor_alpha_rows_above_by_hand() -> None:
    rows = [_row("I-a", "10x", "h00", np.linspace(0.2, 0.0, 21) + i, False, "s")
            for i in range(40)]  # fmt: skip
    rows.append(_row("III", "10x", "h00", np.linspace(0.2, 0.0, 21) + 38.5, True, "s"))
    table = memory_table(rows)
    sha = np.array([r["top_item_sha"] for r in rows])

    reading = size_reading(cells(table, sha, ("h00",), _frozen(), "10x", 0.05), np.ones(1))

    assert reading["threshold/O-ho"] == 0.2 + 37  # rows with s1 38.2 and 39.2 are above
    assert reading["null_fires/O-ho"] == 2.0 and reading["plain/O-ho"] == 1.0


@pytest.mark.parametrize(("alpha", "allowed"), [(0.05, 2), (0.10, 4)])
def test_oho_allowance_is_floor_of_alpha_times_the_weighted_null_rows(
    alpha: float, allowed: int
) -> None:
    rows = [_row("I-a", "10x", "h00", np.linspace(0.2, 0.0, 21) + i, False, "s")
            for i in range(41)]  # fmt: skip
    rows.append(_row("III", "10x", "h00", np.linspace(0.2, 0.0, 21), True, "s"))
    table = memory_table(rows)
    sha = np.array([r["top_item_sha"] for r in rows])

    reading = size_reading(cells(table, sha, ("h00",), _frozen(), "10x", alpha), np.ones(1))

    assert (math.floor(alpha * 41), math.ceil(alpha * 41)) == (allowed, allowed + 1)
    assert reading["null_fires/O-ho"] == allowed  # 2.05 -> 2 at 0.05, 4.1 -> 4 at 0.10
    assert reading["threshold/O-ho"] == 0.2 + (40 - allowed)


def test_matched_rules_allow_as_many_fires_as_c_in_the_same_resample(
    toy: tuple[MemoryRows, np.ndarray],
) -> None:
    sized = _cells(toy, "100x", 0.05)
    for weights in bootstrap_weights("toy", len(CLUSTERS), resamples=20):
        w = weights[sized.null.question].astype(np.float64)

        reading = size_reading(sized, weights.astype(np.float64))

        allowance = int(reading["null_fires/C"])
        for rule, values in (
            ("margin_matched", sized.null.margin),
            ("gap_matched", sized.null.gap),
        ):
            repeated = np.repeat(values, w.astype(np.int64))
            assert reading[f"threshold/{rule}"] == matched_threshold(repeated, allowance)
            assert reading[f"null_fires/{rule}"] <= allowance
            fired = values > reading[f"threshold/{rule}"]
            assert reading[f"null_fires/{rule}"] == float(np.dot(w, fired))


def test_undefined_gap_statistic_never_fires_in_deployed_or_matched_gap() -> None:
    low = np.linspace(0.2, 0.0, 21)
    tied = np.concatenate([[0.99], np.full(20, 0.5)])
    rows = [_row("I-a", "10x", "h00", tied + 0.001 * i, False, "s") for i in range(5)]
    rows += [_row("III", "10x", "h00", tied, True, "s"), _row("III", "10x", "h00", low, True, "s")]
    table = memory_table(rows)
    sized = cells(table, np.array(["s"] * 7), ("h00",), _frozen(), "10x", 0.05)

    reading = size_reading(sized, np.ones(1))

    assert np.all(np.isneginf(sized.null.gap)) and np.all(np.isnan(sized.null.p_value))
    assert reading["null_fires/C"] == 5.0  # every null fires, so the allowance is every row
    assert reading["threshold/gap_matched"] == -math.inf
    assert reading["plain/gap_matched"] == 0.5  # only the defined III row fires
    assert reading["null_fires/gap_deployed"] == 0.0 and reading["null_fires/gap_matched"] == 0.0


def test_frozen_thresholds_are_the_same_in_every_resample(
    toy: tuple[MemoryRows, np.ndarray],
) -> None:
    sized = _cells(toy, "30x", 0.1)
    tau = threshold_of(_frozen(), "C", "30x", 0.1)
    fired = sized.null.s1 > tau

    for weights in bootstrap_weights("toy", len(CLUSTERS), resamples=10):
        reading = size_reading(sized, weights.astype(np.float64))

        w = weights[sized.null.question]
        assert reading["null_fires/C"] == float(np.dot(w, fired))
        assert reading["frr/C"] == float(np.dot(w, fired)) / float(w.sum())
    np.testing.assert_array_equal(sized.frozen_fired["C"][0], fired)


def test_bootstrap_weights_follow_the_amend2_bootstrap_stream_over_sorted_ids() -> None:
    draws = bootstrap_draws(301, 50, cell_rng("amend2-bootstrap", "bge-small"))

    weights = bootstrap_weights("bge-small", 301, resamples=50)

    assert BOOTSTRAP_RESAMPLES == 10_000
    expected = np.array([np.bincount(d, minlength=301) for d in draws])
    np.testing.assert_array_equal(weights, expected)
    assert np.all(weights.sum(axis=1) == 301)


def test_cells_index_rows_by_the_sorted_cluster_ids_and_refuse_others(
    toy: tuple[MemoryRows, np.ndarray],
) -> None:
    table, sha = toy

    sized = cells(table, sha, CLUSTERS, _frozen(), "N0", 0.05)

    rows = table.cell("I-a", "N0")
    assert [CLUSTERS[i] for i in sized.null.question] == table.query_id[rows].tolist()
    with pytest.raises(ValueError, match="sorted"):
        cells(table, sha, CLUSTERS[::-1], _frozen(), "N0", 0.05)
    with pytest.raises(ValueError, match="not among the clusters"):
        cells(table, sha, CLUSTERS[1:], _frozen(), "N0", 0.05)


def test_keep_drops_rows_from_every_cell(toy: tuple[MemoryRows, np.ndarray]) -> None:
    table, sha = toy
    keep = ~((table.category == "I-a") & (table.query_id == "h00"))

    sized = cells(table, sha, CLUSTERS, _frozen(), "100x", 0.05, keep=keep)

    assert sized.null.question.size == 5 * (len(CLUSTERS) - 1)
    assert 0 not in sized.null.question.tolist()


def test_interval_is_numpy_linear_2_5_and_97_5_percentiles_over_defined_values() -> None:
    values = np.concatenate([np.arange(101.0), [np.nan] * 3])

    result = interval(values)

    assert result == {"ci_low": pytest.approx(2.5, abs=1e-12),
                      "ci_high": pytest.approx(97.5, abs=1e-12), "undefined": 3}  # fmt: skip
    assert interval(np.full(4, np.nan)) == {"ci_low": None, "ci_high": None, "undefined": 4}


def test_summary_labels_frozen_and_refitted_intervals(toy: tuple[MemoryRows, np.ndarray]) -> None:
    res = resample(_cells(toy, "10x", 0.05), bootstrap_weights("toy", len(CLUSTERS), 30))

    summary = summarize(res)

    assert summary["frr/C"]["interval_kind"] == CONDITIONAL
    assert summary["frr/margin_deployed"]["interval_kind"] == CONDITIONAL
    assert summary["strict/O-ho"]["interval_kind"] == REFITTED
    assert summary["top1"]["interval_kind"] is None
    assert CONDITIONAL == "conditional on the frozen threshold"
    low, high = percentile_interval(res.star["frr/C"])
    assert summary["frr/C"] == {"point": res.point["frr/C"], "ci_low": low, "ci_high": high,
                                "undefined": 0, "interval_kind": CONDITIONAL}  # fmt: skip


def test_paired_delta_takes_each_resample_s_own_difference(
    toy: tuple[MemoryRows, np.ndarray],
) -> None:
    res = resample(_cells(toy, "10x", 0.05), bootstrap_weights("toy", len(CLUSTERS), 30))

    point, deltas = paired_delta(res, "strict/C", "strict/margin_matched")

    assert point == res.point["strict/C"] - res.point["strict/margin_matched"]
    np.testing.assert_array_equal(deltas, res.star["strict/C"] - res.star["strict/margin_matched"])


def test_f4_p_counts_resamples_at_or_below_alpha_exactly() -> None:
    fires = np.array([3.0, 4.0, 5.0])

    p = f4_p(fires, np.full(3, 80.0), Fraction(1, 20))

    assert p == (1 + 2) / 4
    assert f4_p(np.array([75.0, 76.0]), np.full(2, 1505.0), Fraction("0.05")) == 2 / 3
    with pytest.raises(ValueError, match="whole"):
        f4_p(np.array([3.5]), np.array([80.0]), Fraction(1, 20))


def test_logit_slope_recovers_a_known_slope_and_is_nan_at_a_zero_rate() -> None:
    x = np.log10([1, 3, 10, 30, 100])
    rates = 1 / (1 + np.exp(-(-2.5 + 0.7 * x)))

    slope = logit_slope(rates.tolist())

    assert slope == pytest.approx(0.7, abs=1e-12)
    assert math.isnan(logit_slope([0.0, 0.1, 0.2, 0.3, 0.4]))
    assert math.isnan(logit_slope([0.1, 0.1, 0.2, 0.3, 1.0]))
    matrix = np.vstack([rates, [0.0, 0.1, 0.2, 0.3, 0.4]])
    np.testing.assert_allclose(logit_slopes(matrix), [0.7, np.nan], atol=1e-12)


def test_top1_ceiling_bounds_every_strict_rate_in_every_resample(
    toy: tuple[MemoryRows, np.ndarray],
) -> None:
    for size in ("N0", "100x"):
        res = resample(_cells(toy, size, 0.05), bootstrap_weights("toy", len(CLUSTERS), 40))

        strict = [k for k in res.star if k.startswith("strict/")]
        assert strict
        for key in strict:
            assert np.all(res.star[key] <= res.star["top1"])
            assert res.point[key] <= res.point["top1"]


def test_memory_table_reads_false_as_false_so_strict_differs_from_plain(tmp_path: Path) -> None:
    low = np.linspace(0.2, 0.0, 21)
    rows: list[dict[str, Any]] = [_row("I-a", "10x", "h00", low, False, "s") for _ in range(5)]
    rows.append(_row("III", "10x", "h00", low + 0.9, False, "s"))
    rows = [{**r, "top_is_evidence": r["top_is_evidence"] == "True"} for r in rows]  # bools
    write_csv_gz(tmp_path / "rows.csv.gz", rows)
    back = read_csv_gz(tmp_path / "rows.csv.gz")

    table = memory_table(back)

    assert back[-1]["top_is_evidence"] == "False" and not table.top_is_evidence.any()
    reading = size_reading(cells(table, np.array(["s"] * 6), ("h00",), _frozen(), "10x", 0.05),
                           np.ones(1))  # fmt: skip
    assert reading["plain/C"] == 1.0 and reading["strict/C"] == 0.0


def test_memory_table_refuses_an_unknown_flag_string() -> None:
    row = _row("III", "10x", "h00", np.linspace(0.2, 0.0, 21), True, "s")
    for flag in ("true", "1", "", "TRUE"):
        with pytest.raises(ValueError, match="top_is_evidence"):
            memory_table([{**row, "top_is_evidence": flag}])
    with pytest.raises(ValueError, match="decreasing"):
        memory_table([{**row, "s02": "0.5"}])
    with pytest.raises(ValueError, match="finite"):
        memory_table([{**row, "s21": "nan"}])
    with pytest.raises(ValueError, match="category"):
        memory_table([{**row, "category": "IV"}])


def _calibration(questions: int, rows: int, n0: int, seed: int) -> Calibration:
    rng = np.random.default_rng(seed)
    query = np.repeat([f"d{i:02d}" for i in range(questions)], rows)
    shift = np.repeat(rng.normal(0.5, 0.01, questions), rows)  # tails stay below every tau
    top = np.sort(rng.gumbel(size=(query.size, 60)) * 0.02 + shift[:, None], axis=1)
    return Calibration(query_id=query, n0=np.full(query.size, n0), top=top[:, ::-1][:, :21])


def _multiset(cal: Calibration, draw: np.ndarray) -> Calibration:
    """The drawn questions' rows, each copy under its own id (no weights)."""
    parts = [(np.flatnonzero(cal.query_id == cal.questions[c]), k) for k, c in enumerate(draw)]
    index = np.concatenate([p for p, _ in parts])
    ids = np.concatenate([np.full(p.size, f"copy{k:03d}") for p, k in parts])
    return Calibration(query_id=ids, n0=cal.n0[index], top=cal.top[index])


def test_development_side_refits_tau_on_the_drawn_multiset() -> None:
    cal = _calibration(5, 31, 40, seed=1)  # 31 rows: no FRR-hat lands exactly on alpha
    draws = bootstrap_draws(5, 3, np.random.default_rng(2))

    side = development_side(cal, draws)

    assert side.taus.shape == (3, 2, 5) and side.predictions.shape == (3, 2, 4)
    for r, draw in enumerate(draws):
        copies = _multiset(cal, draw)
        for a, alpha in enumerate((0.05, 0.1)):
            taus = [tau_hat(copies, m, alpha) for m in (1, 3, 10, 30, 100)]
            assert side.taus[r, a].tolist() == taus
            for j, m in enumerate((3, 10, 30, 100)):
                assert side.predictions[r, a, j] == pytest.approx(
                    frr_hat(copies, taus[0], m), rel=0, abs=1e-15
                )


def test_development_side_counts_second_guard_failures_by_hand() -> None:
    cal = _calibration(4, 20, 30, seed=3)  # d >= n_q - N0 exactly when m - 1 >= 19
    draws = bootstrap_draws(4, 3, np.random.default_rng(4))

    side = development_side(cal, draws)

    assert side.guard_failures == 3 * 2 * 4  # the uses at m = 30 and m = 100
    assert side.max_rows_d_not_below_other_items == 80
    assert side.max_rows_last_stored_above == 0


def test_development_side_counts_guard_failures_at_every_refitted_threshold() -> None:
    base = _calibration(4, 101, 25, seed=5)  # 101 rows: d < n_q - N0 even at m = 100
    special = np.full((101, 21), -1.0)
    special[0] = 5.0  # the last stored score is above every score of the drawn questions
    cal = Calibration(
        query_id=np.concatenate([base.query_id, np.full(101, "zz")]),
        n0=np.full(5 * 101, 25),
        top=np.vstack([base.top, special]),
    )
    draws = np.random.default_rng(6).integers(0, 4, size=(3, 5))  # "zz" (4) is never drawn

    side = development_side(cal, draws)

    assert side.guard_failures == 3 * 2 * 8
    assert side.max_rows_last_stored_above == 1 and side.max_rows_d_not_below_other_items == 0
    with pytest.raises(RunStopped, match="zz-scorer"):
        guard_resample_uses({"ok": development_side(base, draws[:, :4]), "zz-scorer": side})


def _heldout_ia(clusters: int, seed: int) -> dict[str, Cell]:
    rng = np.random.default_rng(seed)
    question = np.repeat(np.arange(clusters), 5)
    ia = {}
    for i, size in enumerate(SIZES):
        s1 = rng.gumbel(size=question.size) * 0.02 + 0.56 + 0.01 * i
        ia[size] = Cell(
            question=question, s1=s1, margin=np.zeros_like(s1), gap=np.zeros_like(s1),
            p_value=np.ones_like(s1), evidence=np.zeros(s1.size, dtype=bool),
            top_sha=np.full(s1.size, "s"),
        )  # fmt: skip
    return ia


def _f5_frozen(cal: Calibration) -> dict[str, Any]:
    tau = {str(a): tau_hat(cal, 1, a) for a in (0.05, 0.1)}
    return {
        "c": {a: {"1": t} for a, t in tau.items()},
        "f5_prediction": {
            a: {str(m): frr_hat(cal, t, m) for m in (3, 10, 30, 100)} for a, t in tau.items()
        },  # fmt: skip
        "f5_own_haystack": {a: {str(m): 0.01 * m for m in (3, 10, 30, 100)} for a in tau},
    }


def test_f5_band_takes_observed_and_predicted_at_the_refitted_tau1() -> None:
    cal, ia = _calibration(6, 30, 40, seed=7), _heldout_ia(8, seed=8)
    draws = procedure_draws("toy", 6, 8, resamples=5)
    side = development_side(cal, development_draws("toy", 6, resamples=5))
    frozen = _f5_frozen(cal)

    result = procedure_and_f5(side, draws, ia, frozen)

    groups = [np.flatnonzero(ia["N0"].question == c) for c in range(8)]
    for alpha in (0.05, 0.1):
        for size, m in (("3x", 3), ("100x", 100)):
            diffs, observed_c = [], []
            for r in range(5):
                w = np.bincount(draws[0][r], minlength=6)
                weights = {q: int(c) for q, c in zip(cal.questions, w, strict=True) if c}
                tau_1, tau_m = tau_hat(cal, 1, alpha, weights), tau_hat(cal, m, alpha, weights)
                rows = rows_of(draws[1][r], groups)
                observed = float(np.mean(ia[size].s1[rows] > tau_1))
                diffs.append(observed - frr_hat(cal, tau_1, m, weights))
                observed_c.append(float(np.mean(ia[size].s1[rows] > tau_m)))
            f5 = result["f5"][str(alpha)][size]
            band = percentile_interval(np.array(diffs))
            assert tuple(f5["band"]) == pytest.approx(band, rel=0, abs=1e-12)
            tau_frozen = frozen["c"][str(alpha)]["1"]
            assert f5["observed"] == float(np.mean(ia[size].s1 > tau_frozen))
            assert f5["predicted"] == frozen["f5_prediction"][str(alpha)][str(m)]
            assert f5["own_haystack"] == frozen["f5_own_haystack"][str(alpha)][str(m)]
            procedure = result["procedure_interval"][str(alpha)]["C"][size]
            low, high = percentile_interval(np.array(observed_c))
            assert (procedure["ci_low"], procedure["ci_high"]) == pytest.approx((low, high))
    assert set(result["procedure_interval"]["0.05"]["U"]) == set(SIZES)
    assert result["procedure_guards"]["guard_failures"] == side.guard_failures


def test_bootstrap_and_procedure_streams_use_the_recorded_stream_key() -> None:
    cal, ia = _calibration(6, 30, 40, seed=7), _heldout_ia(8, seed=8)
    side = development_side(cal, development_draws("minilm", 6, resamples=3))

    with pytest.raises(ValueError, match="development side"):
        procedure_and_f5(
            side, procedure_draws("bge-small", 6, 8, resamples=3), ia, _f5_frozen(cal)
        )
    procedure_and_f5(side, procedure_draws("minilm", 6, 8, resamples=3), ia, _f5_frozen(cal))
    first = bootstrap_weights("minilm", 301, resamples=5)
    np.testing.assert_array_equal(first, bootstrap_weights("minilm", 301, resamples=5))
    assert not np.array_equal(first, bootstrap_weights("bge-small", 301, resamples=5))


def test_guard_resample_uses_passes_when_every_use_holds() -> None:
    side = DevelopmentSide(
        draws=np.zeros((1, 2), dtype=np.intp), alphas=(0.05, 0.1),
        taus=np.zeros((1, 2, 5)), predictions=np.zeros((1, 2, 4)), guard_failures=0,
        max_rows_last_stored_above=0, max_rows_d_not_below_other_items=0,
    )  # fmt: skip

    guard_resample_uses({"bge-small": side})

    with pytest.raises(ValueError):
        guard_resample_uses({})
