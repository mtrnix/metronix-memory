"""Tests for the readings of the held-out run of Amendment 2 (``docs/research/PROPOSAL.md``
8.2.5-8.2.7, Section 8 F4 as amended in 8.2.10).

The toy run of ``test_amend2_heldout_runner`` (its fixtures, rebuilt for this module) and
small synthetic grids. Every expected number is counted by hand from the rows the run wrote
or from the grid's cells; nothing real is read, loaded, embedded or scored.
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from fractions import Fraction
from typing import Any

import numpy as np
import pytest

from research.abstention.amendment2.dev_analysis import GAP_J, GAP_K, SIZES
from research.abstention.amendment2.heldout_pairs import ALPHA_KEYS
from research.abstention.amendment2.heldout_stats import Resampled, logit_slope
from research.abstention.amendment2.rows import SCORE_COLUMNS
from research.abstention.experiments import amend2_heldout_analysis as analysis
from research.abstention.experiments.amend2_heldout_report import render_summary
from research.abstention.experiments.common import cell_rng, read_csv_gz
from research.abstention.experiments.step2_analysis import bootstrap_draws
from research.abstention.stats import block_pvalue, block_statistic
from tests.unit.research import test_amend2_heldout_runner as runner_tests
from tests.unit.research.amend2_heldout_toy import TOY_RESAMPLES, ToyRepo

# The toy held-out run and its fixtures, shared with the runner tests (module scope).
toy = runner_tests.toy
base_config = runner_tests.base_config
big = runner_tests.big
big_checked = runner_tests.big_checked
big_run = runner_tests.big_run
BigRun = runner_tests.BigRun
BIG = runner_tests.BIG
SCORERS = runner_tests.SCORERS

MARGIN_BAND = "[0.025, 0.075]"  # 8.2.5: the band of the deployed margin's FRR
F4_SIZES = ("N0", "10x", "100x")  # F4's cells (Section 8, amended in 8.2.10)

Row = dict[str, str]
Grid = dict[tuple[str, str], tuple[Any, Resampled]]  # the cells are not read here


def _cell(rows: Sequence[Row], category: str, size: str) -> list[Row]:
    return [r for r in rows if (r["category"], r["size"]) == (category, size)]


def _resampled(point: Mapping[str, float], resamples: int = 3) -> Resampled:
    """A reading whose every resample equals its point."""
    return Resampled(point, {key: np.full(resamples, value) for key, value in point.items()})


# ------------------------------------------------------------------ F4 (Section 8, 8.2.10)


def _gap_test_fires(rows: Sequence[Row], alpha: str) -> np.ndarray:
    """The deployed gap test (k = 20, j = 1) by hand: ``p <= alpha``; an undefined p never
    fires (Section 8, F4)."""
    top = np.array([[float(r[c]) for c in SCORE_COLUMNS] for r in rows], dtype=np.float64)
    p = block_pvalue(block_statistic(top, k=GAP_K, j=GAP_J), k=GAP_K, j=GAP_J)
    defined = ~np.isnan(p)
    return np.asarray(defined & (np.where(defined, p, 1.0) <= float(alpha)), dtype=np.bool_)


def _f4_p_by_hand(rows: Sequence[Row], fired: np.ndarray, alpha: str, stream: str) -> float:
    """``(1 + #{b: FRR*_b <= alpha}) / (B + 1)`` over the scorer's bootstrap (8.2.7)."""
    question = np.array([BIG.index(r["query_id"]) for r in rows])
    rng = cell_rng("amend2-bootstrap", stream)
    draws = bootstrap_draws(len(BIG), TOY_RESAMPLES.bootstrap, rng)
    at_or_below = 0
    for draw in draws:
        weight = np.bincount(draw, minlength=len(BIG))[question]
        fires, total = int(weight @ fired), int(weight.sum())
        at_or_below += Fraction(fires, total) <= Fraction(alpha)
    return (1 + at_or_below) / (len(draws) + 1)


def test_f4_reads_the_deployed_gap_test_on_ia_rows_by_hand(big_run: BigRun, big: ToyRepo) -> None:
    fired_anywhere = 0
    for name in SCORERS:
        rows = read_csv_gz(big_run.out / f"rows_{name}.csv.gz")
        f4 = big_run.readings["scorers"][name]["f4"]
        stream = big.config["constants"]["stream_keys"][name]
        for alpha in ALPHA_KEYS:
            for size in SIZES:
                null = _cell(rows, "I-a", size)
                fired = _gap_test_fires(null, alpha)
                fired_anywhere += int(fired.sum())

                assert f4["point_frr"][alpha][size]["point"] == int(fired.sum()) / len(null)
                if size in F4_SIZES:
                    expected = _f4_p_by_hand(null, fired, alpha, stream)
                    assert f4["cells"][f"{size}/{alpha}"] == expected
    assert fired_anywhere > 0  # the toy's gap test fires somewhere


def test_f4_slope_is_the_logit_slope_over_n0_to_100x_in_that_order() -> None:
    rows = 100
    fires = dict(zip(SIZES, (1, 2, 4, 8, 16), strict=True))  # the FRR rises with N
    grid: Grid = {
        (alpha, size): (
            None,
            _resampled(
                {
                    "frr/gap_deployed": count / rows,
                    "null_fires/gap_deployed": float(count),
                    "null_rows": float(rows),
                }
            ),
        )
        for alpha in ALPHA_KEYS
        for size, count in fires.items()
    }

    f4 = analysis.f4_reading(grid)

    expected = logit_slope([fires[size] / rows for size in SIZES])
    assert expected > 0
    for alpha in ALPHA_KEYS:
        assert f4["slope"][alpha]["point"] == expected
        assert f4["point_frr"][alpha]["100x"]["point"] == 16 / rows


# ------------------------------------------------------------------ comparisons (8.2.5, 8.2.6)


def test_each_comparison_point_is_strict_c_minus_strict_matched(big_run: BigRun) -> None:
    nonzero = 0
    for name in SCORERS:
        scorer = big_run.readings["scorers"][name]
        for baseline in ("margin", "gap"):
            for size in ("10x", "100x"):
                rates = scorer["sizes"]["0.05"][size]
                point = scorer["comparisons"][f"{baseline}/{size}"]["point"]

                matched = rates[f"strict/{baseline}_matched"]["point"]
                assert point == rates["strict/C"]["point"] - matched
                nonzero += point != 0
    assert nonzero > 0  # a reversed sign would show


def test_deployed_minus_c_is_the_deployed_margin_s_strict_rate_minus_c_s() -> None:
    res = _resampled({"strict/margin_deployed": 0.30, "strict/C": 0.10})
    grid: Grid = {(analysis.PRIMARY, size): (None, res) for size in ("10x", "100x")}

    found = analysis.deployed_minus_c(grid)

    for size in ("10x", "100x"):
        assert found[size]["point"] == pytest.approx(0.20, abs=1e-15)
        assert found[size]["ci_low"] == pytest.approx(0.20, abs=1e-15)


# ------------------------------------------------------------------ hub, transfer check


def test_hub_reads_c_at_100x_and_the_transfer_check_reads_u_at_n0_at_alpha_0_05(
    big_run: BigRun, big: ToyRepo
) -> None:
    differs = 0
    for name in SCORERS:
        rows = read_csv_gz(big_run.out / f"rows_{name}.csv.gz")
        c = big.config["scorers"][name]["frozen"]["c"]["0.05"]
        scorer = big_run.readings["scorers"][name]
        at_100x, at_n0 = _cell(rows, "I-a", "100x"), _cell(rows, "I-a", "N0")
        c_fires = sum(float(r["s01"]) > c["100"] for r in at_100x)
        u_fires = sum(float(r["s01"]) > c["1"] for r in at_n0)

        assert scorer["hub"]["false_fires"] == c_fires
        assert (scorer["u_transfer_n0"]["fires"], scorer["u_transfer_n0"]["rows"]) == (
            u_fires,
            len(at_n0),
        )
        differs += c_fires != sum(float(r["s01"]) > c["1"] for r in at_100x)
    assert differs > 0  # C and U fire differently at 100x somewhere in the toy


# ------------------------------------------------------------------ the sentence of 8.2.5


def _sentence_size_line(size: str, reading: Mapping[str, Any]) -> str:
    frr = reading["margin_frr"]
    return (
        f"  - {size}: {reading['direction']}; deployed margin FRR {frr['frr']:.4f} "
        f"({frr['fires']} of {frr['rows']}), in {MARGIN_BAND}: {frr['in_band']}; "
        f"sentence not used at this size: {reading['sentence_not_used']}"
    )


def test_summary_shows_each_size_s_margin_band_and_where_the_sentence_is_not_used(
    big_run: BigRun,
) -> None:
    readings = json.loads(json.dumps(big_run.readings))
    changed = readings["scorers"]["bge-small"]["sentence"]["sizes"]
    changed["10x"]["sentence_not_used"] = True
    changed["100x"]["margin_frr"]["in_band"] = False

    lines = render_summary(readings, big_run.manifest).splitlines()

    for name in ("bge-small", "minilm", "e5-base"):
        sentence = readings["scorers"][name]["sentence"]
        start = lines.index(f"- {name}: applies {sentence['applies']}")
        expected = [_sentence_size_line(s, r) for s, r in sentence["sizes"].items()]
        assert lines[start + 1 : start + 3] == expected
    assert _sentence_size_line("10x", changed["10x"]).endswith("at this size: True")
    assert f"in {MARGIN_BAND}: False;" in _sentence_size_line("100x", changed["100x"])
    assert not any(line.startswith("- bm25: applies") for line in lines)


# ------------------------------------------------------------------ F4 (Section 8, 8.2.10)


def test_summary_gives_f4_no_label_for_the_scope_scorer(big_run: BigRun) -> None:
    lines = (big_run.out / "SUMMARY.md").read_text().splitlines()
    f4_lines = {
        name: next(line for line in lines if line.startswith(f"- {name}: ") and " p=" in line)
        for name in runner_tests.SCORERS
    }

    assert f4_lines["bm25"].startswith("- bm25: no label; N0/0.05 p=")
    for name in ("bge-small", "minilm", "e5-base"):
        holds = big_run.readings["scorers"][name]["f4"]["holds"]
        assert f4_lines[name].startswith(f"- {name}: holds {holds}; N0/0.05 p=")


def test_hub_variant_drops_only_the_lowest_sha_of_tied_items() -> None:
    """Author's freeze review: ties break by lowest top_item_sha; tied rows are not all dropped."""
    hub = {"above_limit": True, "hub_sha": "a", "tied": ["a", "b", "c"]}

    assert analysis.hub_items(hub) == ["a"]
    assert analysis.hub_items({**hub, "above_limit": False}) == []


def test_summary_hub_line_reports_the_combined_share_of_tied_items(big_run: BigRun) -> None:
    lines = (big_run.out / "SUMMARY.md").read_text().splitlines()

    for name in runner_tests.SCORERS:
        hub = big_run.readings["scorers"][name]["hub"]
        line = next(
            line for line in lines if line.startswith(f"- {name}: ") and "hub share" in line
        )
        assert f"{len(hub['tied'])} tied" in line and "combined share" in line


def test_oho_at_alpha_0_10_is_labelled_a_secondary_addition(big_run: BigRun) -> None:
    additions = big_run.readings["additions"]

    assert additions["O-ho at alpha 0.10"].startswith("secondary addition to the proposal")
