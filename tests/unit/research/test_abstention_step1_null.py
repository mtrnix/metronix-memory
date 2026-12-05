"""Tests for the Step 1 null experiments (Propositions 1 and 2, DFR reversal)."""

from __future__ import annotations

import numpy as np
import pytest

from research.abstention.experiments.step1_null import (
    ALPHAS,
    curvature_start,
    family_cell,
    gapped_cell,
    j_values,
    prop1_rows,
    prop1_top,
)
from research.abstention.synthetic.families import family


def _rows_at(rows: list[dict[str, object]], **match: object) -> list[dict[str, object]]:
    return [row for row in rows if all(row[key] == value for key, value in match.items())]


def test_j_values_cover_first_middle_and_last_block() -> None:
    assert j_values(20) == [1, 10, 19]
    assert j_values(2) == [1]


def test_prop1_top_keeps_at_most_fifty_one_scores() -> None:
    assert prop1_top(n=30, chunk=0, trials=10).shape == (10, 30)
    assert prop1_top(n=200, chunk=0, trials=10).shape == (10, 51)


def test_prop1_top_is_reproducible_per_chunk() -> None:
    np.testing.assert_array_equal(prop1_top(100, 3, 5), prop1_top(100, 3, 5))
    assert not np.array_equal(prop1_top(100, 3, 5), prop1_top(100, 4, 5))


def test_prop1_rows_flag_the_preregistered_cells_and_skip_impossible_k() -> None:
    rows = prop1_rows(n=100, top=prop1_top(100, 0, 4_000))

    assert {row["k"] for row in rows} == {10, 20, 50}
    assert {row["alpha"] for row in rows} == set(ALPHAS)
    assert all(row["preregistered"] == (row["j"] == 1) for row in rows)
    small = prop1_rows(n=21, top=prop1_top(21, 0, 100))
    assert {row["k"] for row in small} == {10, 20}


def test_prop1_rows_are_near_alpha_on_exponential_scores() -> None:
    rows = prop1_rows(n=100, top=prop1_top(100, 0, 20_000))

    assert max(abs(float(row["z"])) for row in rows) < 4.5  # type: ignore[arg-type]


def test_ifr_family_has_no_pathwise_violation_and_is_not_anti_conservative() -> None:
    rows = family_cell("gaussian", n=500, trials=4_000)

    assert rows
    assert all(row["pathwise_violations"] == 0 for row in rows)
    assert all(row["pathwise_checked"] == 4_000 for row in rows)
    assert all(float(row["z"]) < 4.0 for row in rows)  # type: ignore[arg-type]


def test_dfr_family_over_fires_and_dominates_the_other_way() -> None:
    rows = family_cell("pareto_3", n=1_000, trials=4_000)
    primary = _rows_at(rows, k=20, j=1, alpha=0.05)[0]

    assert all(row["pathwise_violations"] == 0 for row in rows)
    assert float(primary["rate"]) > 0.1  # type: ignore[arg-type]


def test_curvature_start_is_zero_for_whole_support_families() -> None:
    assert curvature_start("gaussian") == 0.0
    assert curvature_start("pareto_3") == 0.0


@pytest.mark.parametrize("name", ["student_t3", "lognormal_1"])
def test_curvature_start_marks_where_the_transform_turns_convex(name: str) -> None:
    start = curvature_start(name)
    phi = family(name).phi
    beyond = np.linspace(start + 0.05, start + 15.0, 300)
    before = np.linspace(0.05, max(start - 0.3, 0.06), 50)

    assert start > 0.0
    assert np.all(np.diff(phi(beyond), 2) > 0)
    assert np.any(np.diff(phi(before), 2) < 0)


def test_gapped_exponential_cell_is_exact_conditionally_and_within_the_bound() -> None:
    rows = gapped_cell("exponential", k=5, n=14, trials=40_000)
    row = _rows_at(rows, alpha=0.10)[0]

    assert abs(float(row["conditional_z"])) < 4.0  # type: ignore[arg-type]
    assert float(row["rate"]) <= float(row["bound"]) + 4 * np.sqrt(0.25 / 40_000)  # type: ignore[arg-type]
    assert abs(float(row["event_rate"]) - float(row["event_probability"])) < 0.01  # type: ignore[arg-type]
