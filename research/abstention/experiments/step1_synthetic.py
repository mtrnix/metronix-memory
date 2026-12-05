"""Run Step 1 of docs/research/PROPOSAL.md: the synthetic study.

    uv run --extra research python -m research.abstention.experiments.step1_synthetic

writes one compressed table per experiment, ``manifest.json`` and ``SUMMARY.md`` to
``research/abstention/results/step1/``. Every cell has its own seed derived from
``common.BASE_SEED`` and the cell's parameters, so results do not depend on the number of
workers or the order in which cells finish. ``--smoke`` runs every cell with a few
hundred trials into a separate directory, to check the pipeline end to end.
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
import time
from collections.abc import Callable
from concurrent.futures import Future, ProcessPoolExecutor
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np

from research.abstention.experiments import step1_laws as laws
from research.abstention.experiments import step1_mixtures as mixtures
from research.abstention.experiments import step1_null as null
from research.abstention.experiments.common import (
    BASE_SEED,
    REPO_ROOT,
    environment,
    git_revision,
    write_csv_gz,
    write_json,
)
from research.abstention.experiments.step1_summary import render_summary
from research.abstention.synthetic.families import FAMILIES

Row = dict[str, Any]
LOG = logging.getLogger("step1")
PROGRESS_EVERY = 50
DEFAULT_OUT = REPO_ROOT / "research" / "abstention" / "results" / "step1"
SMOKE_OUT = REPO_ROOT / "research" / "abstention" / "results" / "step1-smoke"


@dataclass(frozen=True)
class Plan:
    """Trials per cell for each experiment."""

    prop1_trials: int
    prop1_chunks: int
    family_trials: int
    gapped_trials: int
    mixture_trials: int
    cluster_trials: int
    drift_trials: int
    drift_quadrature: int
    drift_margin_trials: int
    capacity_mc: int
    brute_small_trials: int
    brute_large_trials: int
    sampled_trials: int


FULL = Plan(
    100_000,
    10,
    100_000,
    100_000,
    100_000,
    100_000,
    200_000,
    400_000,
    200_000,
    200_000,
    100_000,
    20_000,
    100_000,
)
SMOKE = Plan(400, 2, 300, 300, 300, 300, 400, 2_000, 2_000, 2_000, 300, 100, 300)


@dataclass(frozen=True)
class Task:
    experiment: str
    function: Callable[..., Any]
    kwargs: dict[str, Any]
    weight: float


def _null_tasks(plan: Plan) -> list[Task]:
    chunk = plan.prop1_trials // plan.prop1_chunks
    tasks = [
        Task("prop1", null.prop1_top, {"n": n, "chunk": c, "trials": chunk}, n * chunk)
        for n in null.PROP1_SIZES
        for c in range(plan.prop1_chunks)
    ]
    tasks += [
        Task(
            "families",
            null.family_cell,
            {"name": name, "n": n, "trials": plan.family_trials},
            plan.family_trials * 50,
        )
        for name in FAMILIES
        for n in null.FAMILY_SIZES
    ]
    tasks += [
        Task(
            "gapped",
            null.gapped_cell,
            {"tail": tail, "k": k, "n": n, "trials": plan.gapped_trials},
            plan.gapped_trials * 10,
        )
        for tail in ("exponential", "halfnormal")
        for k in null.GAPPED_K
        for n in null.gapped_sizes(k)
    ]
    return tasks


def _mixture_tasks(plan: Plan) -> list[Task]:
    tasks = [
        Task(
            "mixtures",
            mixtures.mixture_cell,
            {"mixture": m, "n": n, "trials": plan.mixture_trials},
            plan.mixture_trials * 100,
        )
        for m in mixtures.mixture_grid()
        for n in mixtures.MIXTURE_SIZES
    ]
    tasks += [
        Task(
            "clusters",
            mixtures.cluster_cell,
            {"cluster_size": size, "mean": mean, "n": n, "trials": plan.cluster_trials},
            plan.cluster_trials * 100,
        )
        for size in mixtures.CLUSTER_SIZES
        for mean in mixtures.CLUSTER_MEANS
        for n in mixtures.CLUSTER_MEMORY_SIZES
    ]
    return tasks


def _capacity_validation_tasks(plan: Plan) -> list[Task]:
    settings = [
        ("brute", "exponential", 1_000, plan.brute_small_trials),
        ("brute", "exponential", 10_000, plan.brute_large_trials),
        ("sampled", "exponential", 1_000_000, plan.sampled_trials),
    ]
    settings += [
        ("sampled", "gaussian", n, plan.sampled_trials) for n in (1_000, 100_000, 10_000_000)
    ]
    settings += [("sampled", "cosine_d384", n, plan.sampled_trials) for n in (1_000, 100_000)]
    return [
        Task(
            "capacity_validation",
            laws.capacity_validation_cell,
            {
                "method": method,
                "null_name": name,
                "n": n,
                "k": k,
                "alpha": laws.VALIDATION_ALPHA,
                "lam": lam,
                "trials": trials,
            },
            n * trials if method == "brute" else trials * 100,
        )
        for method, name, n, trials in settings
        for k in laws.VALIDATION_K
        for lam in laws.VALIDATION_LAMBDAS
    ]


def _law_tasks(plan: Plan, thresholds: dict[str, laws.DriftThresholds]) -> list[Task]:
    tasks = [
        Task(
            "drift",
            laws.drift_cell,
            {
                "population": p,
                "multiplier": m,
                "trials": plan.drift_trials,
                "thresholds": thresholds[p],
            },
            plan.drift_trials * 50,
        )
        for p in laws.DRIFT_POPULATIONS
        for m in laws.DRIFT_MULTIPLIERS
    ]
    tasks += [
        Task(
            "capacity_table",
            laws.capacity_table_cell,
            {"k": k, "alpha": alpha, "n_mc": plan.capacity_mc},
            plan.capacity_mc * k,
        )
        for k in laws.CAPACITY_K
        for alpha in laws.CAPACITY_ALPHAS
    ]
    return tasks + _capacity_validation_tasks(plan)


def _as_rows(result: Any) -> list[Row]:
    return [result] if isinstance(result, dict) else list(result)


def _run_tasks(tasks: list[Task], workers: int) -> dict[str, list[Any]]:
    """Run tasks largest first; results are grouped in task order, not completion order."""
    order = sorted(range(len(tasks)), key=lambda i: -tasks[i].weight)
    with ProcessPoolExecutor(max_workers=workers) as pool:
        futures: dict[int, Future[Any]] = {
            index: pool.submit(tasks[index].function, **tasks[index].kwargs) for index in order
        }
        results: dict[int, Any] = {}
        for done, index in enumerate(order, start=1):
            results[index] = futures[index].result()
            if done % PROGRESS_EVERY == 0 or done == len(order):
                LOG.info("%d/%d cells done", done, len(order))
    grouped: dict[str, list[Any]] = {}
    for index, task in enumerate(tasks):
        grouped.setdefault(task.experiment, []).append(results[index])
    return grouped


def _prop1_rows(tasks: list[Task], tops: list[Any]) -> list[Row]:
    by_size: dict[int, list[tuple[int, Any]]] = {}
    for task, top in zip(tasks, tops, strict=True):
        by_size.setdefault(task.kwargs["n"], []).append((task.kwargs["chunk"], top))
    rows: list[Row] = []
    for n in sorted(by_size):
        stacked = np.concatenate([top for _, top in sorted(by_size[n], key=lambda item: item[0])])
        rows.extend(null.prop1_rows(n, stacked))
    return rows


def _thresholds_table(thresholds: dict[str, laws.DriftThresholds]) -> list[Row]:
    return [
        {
            "population": population,
            "alpha": alpha,
            "n0": laws.DRIFT_N0,
            "top_threshold": item.top[alpha],
            "margin_threshold": item.margin[alpha],
        }
        for population, item in thresholds.items()
        for alpha in item.top
    ]


def run(plan: Plan, out: Path, workers: int, label: str) -> None:
    """Run every Step 1 experiment and write tables, manifest and summary to ``out``."""
    started = datetime.now(UTC)
    clock = time.perf_counter()
    revision = git_revision()
    thresholds = {
        p: laws.calibrate_drift(
            p, quadrature=plan.drift_quadrature, margin_trials=plan.drift_margin_trials
        )
        for p in laws.DRIFT_POPULATIONS
    }
    tasks = _null_tasks(plan) + _mixture_tasks(plan) + _law_tasks(plan, thresholds)
    LOG.info("Step 1 (%s): %d cells on %d workers", label, len(tasks), workers)
    grouped = _run_tasks(tasks, workers)
    prop1_tasks = [task for task in tasks if task.experiment == "prop1"]
    tables: dict[str, list[Row]] = {"prop1": _prop1_rows(prop1_tasks, grouped.pop("prop1"))}
    for experiment, results in grouped.items():
        tables[experiment] = [row for result in results for row in _as_rows(result)]
    tables["drift_thresholds"] = _thresholds_table(thresholds)
    for experiment, rows in tables.items():
        write_csv_gz(out / f"{experiment}.csv.gz", rows)
    finished = datetime.now(UTC)
    write_json(
        out / "manifest.json",
        {
            "step": 1,
            "label": label,
            "command": " ".join(
                ["python", "-m", "research.abstention.experiments.step1_synthetic", *sys.argv[1:]]
            ),
            "plan": asdict(plan),
            "base_seed": BASE_SEED,
            "workers": workers,
            "git": revision,
            "environment": environment(),
            "started_utc": started.isoformat(timespec="seconds"),
            "finished_utc": finished.isoformat(timespec="seconds"),
            "wall_seconds": round(time.perf_counter() - clock, 1),
            "cells": len(tasks),
            "tables": {name: len(rows) for name, rows in tables.items()},
        },
    )
    (out / "SUMMARY.md").write_text(render_summary(out))
    LOG.info("wrote %s", out)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--smoke", action="store_true", help="tiny trial counts, separate output")
    parser.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 2))
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    if args.workers < 1:
        parser.error("--workers must be at least 1")
    plan, label = (SMOKE, "smoke") if args.smoke else (FULL, "full")
    out = args.out or (SMOKE_OUT if args.smoke else DEFAULT_OUT)
    run(plan, out, args.workers, label)


if __name__ == "__main__":
    main()
