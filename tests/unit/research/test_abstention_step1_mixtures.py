"""Tests for the Step 1 mixture and fixed-cluster experiments."""

from __future__ import annotations

import numpy as np

from research.abstention.experiments.step1_mixtures import (
    cluster_cell,
    mixture_cell,
    mixture_grid,
    mixture_theory,
)
from research.abstention.synthetic.mixtures import GaussianMixture


def test_mixture_grid_has_location_and_scale_mixtures_without_duplicates() -> None:
    grid = mixture_grid()

    assert len(grid) == len(set(grid)) == 66
    assert any(mixture.sd > 1.0 and mixture.mean == 0.0 for mixture in grid)


def test_theory_of_a_globally_ifr_mixture_gives_the_nominal_bound() -> None:
    theory = mixture_theory(GaussianMixture(eps=0.05, mean=1.0))

    assert theory["globally_ifr"] is True
    assert theory["u_star_survival"] == 0.0


def test_globally_ifr_mixture_cell_stays_at_or_below_alpha() -> None:
    rows = mixture_cell(GaussianMixture(eps=0.05, mean=1.0), n=1_000, trials=4_000)

    assert {row["k"] for row in rows} == {10, 20, 50}
    assert all(row["bound"] == row["alpha"] for row in rows)
    assert all(float(row["z"]) < 4.0 for row in rows)


def test_separated_mixture_cell_respects_the_proposition_bound() -> None:
    trials = 4_000
    rows = mixture_cell(GaussianMixture(eps=1e-3, mean=5.0), n=1_000, trials=trials)

    assert all(row["globally_ifr"] is False for row in rows)
    assert any(float(row["bound"]) > float(row["alpha"]) for row in rows)
    for row in rows:
        slack = 4 * np.sqrt(0.25 / trials)
        assert float(row["rate"]) <= float(row["bound"]) + slack


def test_single_far_item_makes_the_test_fire() -> None:
    rows = cluster_cell(cluster_size=1, mean=6.0, n=500, trials=2_000)
    primary = next(row for row in rows if row["k"] == 20 and row["alpha"] == 0.05)

    assert float(primary["rate"]) > 0.5
