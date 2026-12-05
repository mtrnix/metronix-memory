"""Tests for the shape-corrected gap statistic (PROPOSAL Section 8.2.12)."""

from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path

import numpy as np
import pytest
from scipy import integrate, optimize
from scipy.special import gammaln

from research.abstention.experiments import step2_shape
from research.abstention.experiments.common import cell_rng
from research.abstention.experiments.step2_analysis import (
    Context,
    PilotTable,
    bootstrap_draws,
    matched_threshold,
    percentile_interval,
    rows_of,
)
from research.abstention.experiments.step2_shape import (
    analyse_shape,
    conformal_threshold,
    definition_commits,
    ensure_fresh,
    gamma_quartiles,
    render_shape_summary,
    write_shape_results,
)
from research.abstention.shape import (
    GAMMA_GRID,
    invariant_loglik,
    pooled_gamma,
    shape_statistic,
)
from research.abstention.stats import block_statistic

GIT = {"commit": "0" * 40, "tracked_changes": False}
DEFINITION = {"text": "1" * 40, "code": "2" * 40}


def _power_tail_tops(gamma: float, rows: int, n: int = 500, seed: int = 0) -> np.ndarray:
    """Top 21 of ``n`` draws with an exact bounded power tail, each row shifted and scaled."""
    rng = np.random.default_rng(seed)
    endpoint = rng.uniform(0.5, 0.9, size=(rows, 1))
    scale = rng.uniform(0.1, 0.4, size=(rows, 1))
    draws = endpoint - scale * rng.uniform(size=(rows, n)) ** (1.0 / gamma)
    return np.flip(np.sort(draws, axis=1), axis=1)[:, :21]


def _exponential_tops(rows: int, n: int = 500, seed: int = 1) -> np.ndarray:
    draws = np.random.default_rng(seed).exponential(size=(rows, n))
    return np.flip(np.sort(draws, axis=1), axis=1)[:, :21]


def test_the_grid_runs_from_one_to_ten_thousand_then_infinity() -> None:
    assert GAMMA_GRID[0] == 1.0
    assert GAMMA_GRID[-2] == pytest.approx(1e4)
    assert np.isinf(GAMMA_GRID[-1])
    assert len(GAMMA_GRID) == 162


def test_at_infinite_gamma_the_statistic_is_the_plain_gap_ratio() -> None:
    tops = _power_tail_tops(5.0, 50)

    np.testing.assert_allclose(shape_statistic(tops, np.inf), block_statistic(tops), rtol=1e-12)


def test_statistic_and_likelihood_do_not_depend_on_location_or_scale() -> None:
    tops = _power_tail_tops(8.0, 30)
    moved = 3.0 * tops - 1.25

    np.testing.assert_allclose(shape_statistic(moved, 8.0), shape_statistic(tops, 8.0), rtol=1e-6)
    np.testing.assert_allclose(invariant_loglik(moved, 8.0), invariant_loglik(tops, 8.0))


def test_large_gamma_likelihood_approaches_the_exponential_limit() -> None:
    tops = _exponential_tops(20)

    np.testing.assert_allclose(
        invariant_loglik(tops, 1e7), invariant_loglik(tops, np.inf), atol=1e-3
    )


@pytest.mark.parametrize("gamma", [3.0, 10.0])
def test_pooled_gamma_recovers_an_exact_power_tail(gamma: float) -> None:
    tops = _power_tail_tops(gamma, 4000)

    assert pooled_gamma(tops) == pytest.approx(gamma, rel=0.1)


def test_pooled_gamma_is_large_for_exponential_scores() -> None:
    assert pooled_gamma(_exponential_tops(800)) > 50.0


def test_a_top_score_beyond_the_fitted_endpoint_gives_an_infinite_statistic() -> None:
    tops = _power_tail_tops(2.0, 5)
    tops[:, 0] = tops[:, 1] + 100.0 * (tops[:, 1] - tops[:, 20])

    assert np.all(np.isposinf(shape_statistic(tops, 2.0)))


def _brute_force_statistic(top: np.ndarray, gamma: float) -> float:
    """Endpoint by a bounded search on the censored likelihood, then the gap ratio on z."""
    d = top[1] - top[20]
    e = (top[1] - top[:21]) / d
    delta = e[1:20]

    def negative(theta: float) -> float:
        v = math.exp(theta)
        return -float(
            (gamma - 1) * np.log(v + delta).sum() + gamma * theta - 20 * gamma * math.log1p(v)
        )

    grid = np.linspace(-10.0, 12.0, 20001)
    start = grid[int(np.argmin([negative(t) for t in grid]))]
    found = optimize.minimize_scalar(
        negative, bounds=(start - 0.01, start + 0.01), method="bounded", options={"xatol": 1e-12}
    )
    z = -np.log(math.exp(found.x) + e)
    spacings = np.arange(1, 21) * (z[:20] - z[1:21])
    return float(spacings[0] / spacings[1:].mean())


def test_finite_gamma_statistic_matches_a_brute_force_endpoint_fit() -> None:
    tops = _power_tail_tops(5.0, 8, seed=11)

    expected = [_brute_force_statistic(row, 5.0) for row in tops]

    np.testing.assert_allclose(shape_statistic(tops, 5.0), expected, rtol=1e-5)


@pytest.mark.parametrize("gamma", [1.5, 5.0, 50.0])
def test_invariant_likelihood_matches_direct_quadrature(gamma: float) -> None:
    tops = _power_tail_tops(4.0, 4, seed=12)
    w = (tops[:, 2:20] - tops[:, 20:21]) / (tops[:, 1:2] - tops[:, 20:21])

    def log_f(row: np.ndarray) -> float:
        def integrand(u: float) -> float:
            return float(
                u**18 * (1 - u) ** (2 * gamma - 1) * np.prod((1 - u * row) ** (gamma - 1))
            )

        value, _ = integrate.quad(integrand, 0.0, 1.0, epsabs=0.0, epsrel=1e-12, limit=200)
        return float(gammaln(21) + 19 * math.log(gamma) + math.log(value))

    expected = [log_f(row) for row in w]

    np.testing.assert_allclose(invariant_loglik(tops, gamma), expected, atol=1e-6)


def test_rows_without_spread_are_undefined_and_left_out_of_pooling() -> None:
    tops = _power_tail_tops(4.0, 400)
    flat = np.vstack([tops, np.full((3, 21), 0.5)])

    assert np.all(np.isnan(shape_statistic(flat[-3:], 4.0)))
    assert np.all(np.isnan(invariant_loglik(flat[-3:], 4.0)))
    assert pooled_gamma(flat) == pooled_gamma(tops)


def test_conformal_threshold_fires_on_floor_alpha_n_plus_one_minus_one_rows() -> None:
    null = np.random.default_rng(4).normal(size=995)

    threshold = conformal_threshold(null, 0.05)

    assert int((null > threshold).sum()) == 48


def test_conformal_threshold_uses_n_plus_one() -> None:
    null = np.random.default_rng(7).normal(size=999)

    threshold = conformal_threshold(null, 0.05)

    assert int((null > threshold).sum()) == 49  # floor(0.05 * 1000) - 1


def test_conformal_threshold_counts_undefined_values_as_never_firing() -> None:
    null = np.concatenate([np.random.default_rng(5).normal(size=995), [np.nan] * 5])

    threshold = conformal_threshold(null, 0.05)

    assert int((null > threshold).sum()) == 49


def test_conformal_threshold_is_infinite_when_too_many_nulls_are_infinite() -> None:
    null = np.concatenate([np.random.default_rng(6).normal(size=900), [np.inf] * 95])

    assert np.isposinf(conformal_threshold(null, 0.05))


def _table_with_power_tails(
    gamma: float = 6.0, queries: int = 60, other_gamma: float | None = None
) -> PilotTable:
    """I-a nulls with a bounded power tail; III rows hold one related item above them.

    ``other_gamma`` gives every row outside I-a at N0 a different tail shape.
    """
    labels, tops = [], []
    for q in range(queries):
        for category, size, repeats in (("I-a", "N0", 5), ("I-a", "10x", 5), ("III", "N0", 1)):
            shape = (
                gamma if (category, size) == ("I-a", "N0") or other_gamma is None else other_gamma
            )
            top = _power_tail_tops(shape, repeats, seed=1000 * q + len(tops))
            if category == "III" and q % 2 == 0:
                top = np.concatenate([top[:, :1] + 0.5, top[:, :-1]], axis=1)
            labels += [(category, size, f"q{q:02d}")] * repeats
            tops.append(top)
    category, size, query = (np.array(column) for column in zip(*labels, strict=True))
    return PilotTable(category, size, query, np.vstack(tops), category == "III")


def test_exploratory_reading_fits_on_ia_n0_and_matches_the_margin() -> None:
    table = _table_with_power_tails()

    reading = analyse_shape(table, resamples=50)

    assert reading["calibratable"] is True
    assert reading["gamma"] == pytest.approx(6.0, rel=0.5)
    assert reading["null_fires"] == 14  # floor(0.05 * 301) - 1 of 300 I-a rows
    assert reading["margin_null_fires"] <= reading["null_fires"]
    assert reading["answer_fires_variant"] >= 30  # every planted related item fires
    assert reading["rho"] == reading["answer_fires_variant"] / reading["answer_fires_margin"]
    assert reading["below_limit"] is (reading["rho"] < 0.8)
    assert reading["to_ablation"] is reading["below_limit"]
    assert reading["rho_ci"][0] <= reading["rho"] <= reading["rho_ci"][1]
    assert set(reading["carried_10x"]) == {"frr_variant", "frr_margin"}
    assert set(reading["plain_recalibrated"]) >= {"null_fires", "answer_fires_variant", "rho"}
    assert reading["beyond_endpoint"]["I-a N0"] >= 0


def _replace_top(table: PilotTable, top: np.ndarray) -> PilotTable:
    return PilotTable(table.category, table.size, table.query_id, top, table.top_is_evidence)


def _uncalibratable_table() -> PilotTable:
    table = _table_with_power_tails()
    null = table.cell("I-a", "N0")
    top = table.top.copy()
    top[null[:40], 0] = top[null[:40], 1] + 1e3 * (top[null[:40], 1] - top[null[:40], 20])
    return _replace_top(table, top)


def test_exploratory_reading_reports_an_uncalibratable_variant_without_rho() -> None:
    reading = analyse_shape(_uncalibratable_table(), resamples=20)

    assert reading["calibratable"] is False
    assert reading["rho"] is None
    assert reading["to_ablation"] is True
    assert len(reading["gamma_quartiles"]) == 3
    assert reading["beyond_endpoint"]["I-a N0"] >= 40


def test_uncalibratable_summary_still_reports_the_shape_and_the_endpoint_counts() -> None:
    reading = analyse_shape(_uncalibratable_table(), resamples=20)

    summary = render_shape_summary(reading, {**GIT, "definition": DEFINITION})

    assert "γ̂ = " in summary
    assert "beyond the fitted endpoint" in summary
    assert "plain gap ratio" in summary


def test_gamma_is_pooled_on_development_ia_at_n0_only() -> None:
    table = _table_with_power_tails(gamma=6.0, other_gamma=1.5)

    reading = analyse_shape(table, resamples=5)

    assert reading["gamma"] == pooled_gamma(table.top[table.cell("I-a", "N0")])


def test_carried_10x_rates_use_the_10x_rows_with_everything_frozen() -> None:
    table = _table_with_power_tails()

    reading = analyse_shape(table, resamples=5)

    rows = table.cell("I-a", "10x")
    stat = np.nan_to_num(shape_statistic(table.top[rows], reading["gamma"]), nan=-np.inf)
    assert reading["carried_10x"]["frr_variant"] == pytest.approx(
        float((stat > reading["threshold"]).mean())
    )
    assert reading["carried_10x"]["frr_margin"] == pytest.approx(
        float((table.margin[rows] > reading["tau_margin"]).mean())
    )


def test_interval_refits_shape_threshold_and_margin_in_every_resample() -> None:
    table = _table_with_power_tails()
    resamples = 4
    context = Context.build(table, resamples)
    null_groups, answer_groups = context.groups("I-a", "N0"), context.groups("III", "N0")

    expected = []
    for draw in context.draws:
        null, answer = rows_of(draw, null_groups), rows_of(draw, answer_groups)
        gamma = pooled_gamma(table.top[null])
        stat = np.nan_to_num(shape_statistic(table.top, gamma), nan=-np.inf)
        threshold = conformal_threshold(stat[null], 0.05)
        tau = matched_threshold(table.margin[null], int((stat[null] > threshold).sum()))
        fires = int((stat[answer] > threshold).sum())
        expected.append(fires / int((table.margin[answer] > tau).sum()))

    reading = analyse_shape(table, resamples=resamples)

    assert reading["rho_ci"] == pytest.approx(percentile_interval(np.array(expected)))


def test_a_margin_that_never_fires_leaves_rho_undefined_and_the_variant_secondary() -> None:
    table = _table_with_power_tails()
    top = table.top.copy()
    answer = table.cell("III", "N0")
    top[answer, 0] = top[answer, 1]

    reading = analyse_shape(_replace_top(table, top), resamples=5)

    assert reading["answer_fires_margin"] == 0
    assert reading["rho"] is None
    assert reading["below_limit"] is False
    assert reading["to_ablation"] is False
    assert reading["rho_ci"] is None
    assert reading["margin_zero_resamples"] == 5
    assert "no interval" in render_shape_summary(reading, {**GIT, "definition": DEFINITION})


def test_undefined_nulls_never_fire_and_do_not_use_the_allowance() -> None:
    table = _table_with_power_tails()
    top = table.top.copy()
    flat = table.cell("I-a", "N0")[:100]
    top[flat] = 0.5

    reading = analyse_shape(_replace_top(table, top), resamples=5)

    assert reading["calibratable"] is True
    assert reading["null_fires"] == 14  # 100 undefined rows count as never firing


def test_resamples_left_out_of_the_interval_are_counted_by_cause() -> None:
    reading = analyse_shape(_table_with_power_tails(), resamples=20)

    assert reading["uncalibratable_resamples"] >= 0
    assert reading["margin_zero_resamples"] >= 0


def test_gamma_quartiles_are_observed_grid_values_even_with_infinity() -> None:
    assert gamma_quartiles([5.0] * 1000 + [math.inf] * 1000) == [5.0, 5.0, math.inf]


@pytest.mark.parametrize(
    "change",
    [
        lambda top: top[:, ::-1],
        lambda top: np.where(np.arange(top.size).reshape(top.shape) == 0, np.nan, top),
        lambda top: top[:, :20],
    ],
    ids=["increasing", "not-finite", "too-few-columns"],
)
def test_analysis_refuses_scores_that_are_not_a_decreasing_finite_top_21(change) -> None:
    table = _table_with_power_tails(queries=4)

    with pytest.raises(ValueError):
        analyse_shape(_replace_top(table, change(table.top)), resamples=2)


def test_definition_commits_are_read_from_git_and_must_be_clean() -> None:
    answers = {"status": "", "log-text": "a" * 40, "log-code": "b" * 40}

    def run(*args: str) -> str:
        if args[0] == "status":
            return answers["status"]
        return answers["log-text"] if "docs/research/PROPOSAL.md" in args else answers["log-code"]

    assert definition_commits(run) == {"text": "a" * 40, "code": "b" * 40}
    answers["status"] = " M research/abstention/shape.py"
    with pytest.raises(RuntimeError):
        definition_commits(run)
    answers["status"], answers["log-code"] = "", ""
    with pytest.raises(RuntimeError):
        definition_commits(run)


def test_the_clean_tree_check_covers_the_helpers_and_the_input_rows() -> None:
    seen: list[tuple[str, ...]] = []

    def run(*args: str) -> str:
        seen.append(args)
        return "" if args[0] == "status" else "c" * 40

    definition_commits(run)

    status = next(args for args in seen if args[0] == "status")
    for path in (
        "docs/research/PROPOSAL.md",
        "research/abstention/shape.py",
        "research/abstention/experiments/step2_shape.py",
        "research/abstention/experiments/step2_analysis.py",
        "research/abstention/experiments/common.py",
        "research/abstention/experiments/step2_pilot.py",
        "research/abstention/stats.py",
        "research/abstention/results/step2/rows.csv.gz",
    ):
        assert path in status
    code = next(
        args for args in seen if args[0] == "log" and "docs/research/PROPOSAL.md" not in args
    )
    assert code[:3] == ("log", "-1", "--format=%H")
    assert "research/abstention/experiments/step2_analysis.py" not in code


@pytest.mark.parametrize("name", ["readings.json", "SUMMARY.md"])
def test_results_are_never_overwritten(tmp_path: Path, name: str) -> None:
    ensure_fresh(tmp_path)
    (tmp_path / name).write_text("{}")

    with pytest.raises(FileExistsError):
        ensure_fresh(tmp_path)


def test_main_refuses_before_reading_any_rows(tmp_path: Path, monkeypatch) -> None:
    (tmp_path / "readings.json").write_text("{}")

    def no_rows(path: Path) -> None:
        raise AssertionError("rows were read")

    monkeypatch.setattr(step2_shape, "read_csv_gz", no_rows)

    with pytest.raises(FileExistsError):
        step2_shape.main(["--out", str(tmp_path)])


def test_main_records_the_environment_and_the_input_fingerprint(
    tmp_path: Path, monkeypatch
) -> None:
    rows = tmp_path / "rows.csv.gz"
    rows.write_bytes(b"pilot rows")
    table = _table_with_power_tails(queries=6)
    monkeypatch.setattr(step2_shape, "PILOT_ROWS", rows)
    monkeypatch.setattr(step2_shape, "read_csv_gz", lambda path: path)
    monkeypatch.setattr(step2_shape, "table_from_rows", lambda read: table)
    monkeypatch.setattr(step2_shape, "git_revision", lambda: dict(GIT))
    monkeypatch.setattr(step2_shape, "definition_commits", lambda: dict(DEFINITION))
    monkeypatch.setattr(step2_shape, "RESAMPLES", 3)

    step2_shape.main(["--out", str(tmp_path / "out")])

    written = json.loads((tmp_path / "out" / "readings.json").read_text())
    assert written["input"]["sha256"] == hashlib.sha256(b"pilot rows").hexdigest()
    assert written["input"]["resamples"] == 3
    assert written["input"]["seed_key"] == "step2-bootstrap"
    assert set(written["environment"]) >= {"python", "numpy", "scipy"}
    assert written["git"]["definition"] == DEFINITION


def test_the_recorded_seed_key_is_the_one_the_resamples_use() -> None:
    table = _table_with_power_tails(queries=6)

    context = Context.build(table, 7)

    expected = bootstrap_draws(len(context.clusters), 7, cell_rng(step2_shape.SEED_KEY))
    np.testing.assert_array_equal(context.draws, expected)


def test_reading_states_whether_the_interval_settles_the_rule() -> None:
    reading = analyse_shape(_table_with_power_tails(), resamples=20)

    low, high = reading["rho_ci"]
    assert reading["rho_clear"] is (not low <= 0.80 <= high)
    assert "statistically clear" in render_shape_summary(
        reading, {**GIT, "definition": DEFINITION}
    )


def test_undefined_rows_are_counted_per_reported_cell() -> None:
    table = _table_with_power_tails()
    top = table.top.copy()
    top[table.cell("I-a", "N0")[:7]] = 0.5
    top[table.cell("III", "N0")[:2]] = 0.5

    reading = analyse_shape(_replace_top(table, top), resamples=5)

    assert reading["undefined_rows"] == {"I-a N0": 7, "I-a 10x": 0, "III N0": 2}


def test_summary_labels_the_reading_exploratory_and_states_the_rule(tmp_path: Path) -> None:
    reading = analyse_shape(_table_with_power_tails(), resamples=20)
    provenance = {**GIT, "definition": DEFINITION}

    summary = render_shape_summary(reading, provenance)

    assert "EXPLORATORY" in summary
    assert "ρ̂ = " in summary
    assert ("ablation" in summary) is True
    assert DEFINITION["text"][:12] in summary and DEFINITION["code"][:12] in summary
    write_shape_results(tmp_path, reading, provenance)
    assert (tmp_path / "readings.json").stat().st_size > 0
    assert (tmp_path / "SUMMARY.md").read_text() == summary
