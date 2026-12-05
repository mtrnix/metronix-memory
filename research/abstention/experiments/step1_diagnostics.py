"""Replication diagnostic for the two Step 1 criteria that the full run missed.

    python -m research.abstention.experiments.step1_diagnostics

The full run (``results/step1/SUMMARY.md``) missed two criteria by small margins:

1. Checkpoint 1, ``N = 10^4``: rejection rate 0.0474-0.0478 at ``alpha = 0.05``
   (``z`` between -3.15 and -3.74; the three ``k`` share one set of draws).
2. Capacity, exponential nulls, sampled, ``n = 10^6``, ``k = 10``, ``lambda = 0.2``:
   simulated 0.063 against the formula's 0.061 (``z = +3.09``).

Those results stand as recorded. This module asks whether each miss is a chance deviation
or a systematic error, with fresh seeds that the full run never used. The decision rule is
fixed here, before the diagnostic is run:

- *Checkpoint cell.* Three sources, each pooled over fresh replicates of 1e5 trials:
  ten replicates of the same brute-force cell (``numpy`` ziggurat exponentials, as in the
  full run); three replicates drawn in full from inverse-CDF exponentials (``-log U``);
  ten replicates from the exact order-statistic sampler. The miss is called **chance** if
  every pooled source is within ``|z| <= 3`` of ``alpha`` at every level and ``k``, and
  **systematic** if the pooled ziggurat source has ``|z| > 3`` at ``alpha = 0.05`` for any
  ``k``. Anything else is reported as **unresolved**.
- *Capacity cell.* Ten fresh replicates of 1e5 trials, pooled, against the formula
  evaluated with 2e6 Monte Carlo draws: **chance** if the pooled ``|z| <= 3``, otherwise
  **systematic**.
"""

from __future__ import annotations

import argparse
import json
import logging
import math
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

import numpy as np

from research.abstention.experiments.common import (
    BASE_SEED,
    cell_rng,
    environment,
    git_revision,
    rate_summary,
    write_csv_gz,
    write_json,
)
from research.abstention.experiments.step1_null import ALPHAS, K_VALUES, KEPT_SCORES
from research.abstention.experiments.step1_summary import load
from research.abstention.experiments.step1_synthetic import DEFAULT_OUT
from research.abstention.stats import block_pvalue, block_statistic
from research.abstention.synthetic.capacity import (
    capacity_pi_with_error,
    simulate_capacity_sampled,
)
from research.abstention.synthetic.families import family
from research.abstention.synthetic.order_stats import (
    brute_force_top,
    exponential_top_order_statistics,
)

Row = dict[str, Any]
LOG = logging.getLogger("step1-diagnostics")

Z_LIMIT = 3.0
PRIMARY_ALPHA = 0.05
CHECKPOINT_N = 10_000
REPLICATE_TRIALS = 100_000
SOURCE_REPLICATES = {"ziggurat": 10, "inverse_cdf": 3, "exact_sampler": 10}
CAPACITY_CELL: dict[str, float] = {"n": 1_000_000, "k": 10, "alpha": 0.05, "lam": 0.2}
CAPACITY_REPLICATES = 10
CAPACITY_FORMULA_MC = 2_000_000
WORKERS = 8
OUT = DEFAULT_OUT / "diagnostics"


def _inverse_cdf_exponentials(rng: np.random.Generator, shape: tuple[int, int]) -> np.ndarray:
    return np.asarray(-np.log1p(-rng.random(shape)), dtype=np.float64)


def _ziggurat_exponentials(rng: np.random.Generator, shape: tuple[int, int]) -> np.ndarray:
    return rng.standard_exponential(shape)


def checkpoint_top(
    source: str, replicate: int, n: int = CHECKPOINT_N, trials: int = REPLICATE_TRIALS
) -> np.ndarray:
    """Top 51 of ``n`` exponentials, ``trials`` rows, for one replicate of one source."""
    rng = cell_rng("diagnostic-checkpoint", source, replicate)
    if source == "ziggurat":
        return brute_force_top(rng, _ziggurat_exponentials, n, KEPT_SCORES, trials)
    if source == "inverse_cdf":
        return brute_force_top(rng, _inverse_cdf_exponentials, n, KEPT_SCORES, trials)
    if source == "exact_sampler":
        return exponential_top_order_statistics(rng, n, KEPT_SCORES, trials)
    raise ValueError(f"unknown source {source!r}")


def checkpoint_rows(source: str, block: str, top: np.ndarray) -> list[Row]:
    """Rejection rates at every ``k`` (``j = 1``) and level for one block of samples."""
    rows: list[Row] = []
    for k in K_VALUES:
        p_value = block_pvalue(block_statistic(top[:, : k + 1], k=k), k=k)
        for alpha in ALPHAS:
            summary = rate_summary(p_value <= alpha, alpha)
            rows.append({"source": source, "block": block, "k": k, "alpha": alpha, **summary})
    return rows


def checkpoint_verdict(rows: list[Row]) -> str:
    """Apply the fixed decision rule to the pooled rows."""
    pooled = [row for row in rows if row["block"] == "pooled"]
    ziggurat = [r for r in pooled if r["source"] == "ziggurat" and r["alpha"] == PRIMARY_ALPHA]
    if any(abs(r["z"]) > Z_LIMIT for r in ziggurat):
        return "systematic"
    if all(abs(r["z"]) <= Z_LIMIT for r in pooled):
        return "chance"
    return "unresolved"


def capacity_replicate(replicate: int, trials: int = REPLICATE_TRIALS) -> float:
    """One fresh replicate of the capacity cell."""
    cell = CAPACITY_CELL
    rng = cell_rng("diagnostic-capacity", replicate)
    exponential = family("exponential")
    k, n = int(cell["k"]), int(cell["n"])
    return simulate_capacity_sampled(rng, exponential, cell["lam"], k, cell["alpha"], n, trials)


def _z(simulated: float, formula: float, formula_se: float, trials: int) -> float:
    return (simulated - formula) / math.sqrt(formula * (1 - formula) / trials + formula_se**2)


def capacity_rows(
    simulated: list[float], formula: float, formula_se: float, trials: int
) -> list[Row]:
    """Per-replicate and pooled comparison with the formula."""
    rows: list[Row] = [
        {
            "block": f"replicate {r}",
            "trials": trials,
            "simulated": value,
            "formula": formula,
            "formula_se": formula_se,
            "z": _z(value, formula, formula_se, trials),
        }
        for r, value in enumerate(simulated)
    ]
    pooled, total = float(np.mean(simulated)), trials * len(simulated)
    rows.append(
        {
            "block": "pooled",
            "trials": total,
            "simulated": pooled,
            "formula": formula,
            "formula_se": formula_se,
            "z": _z(pooled, formula, formula_se, total),
        }
    )
    return rows


def _checkpoint_table(pool: ProcessPoolExecutor) -> list[Row]:
    jobs = [(s, r) for s, count in SOURCE_REPLICATES.items() for r in range(count)]
    tops = list(pool.map(checkpoint_top, [s for s, _ in jobs], [r for _, r in jobs]))
    rows: list[Row] = []
    for (source, replicate), top in zip(jobs, tops, strict=True):
        rows += checkpoint_rows(source, f"replicate {replicate}", top)
    for source in SOURCE_REPLICATES:
        blocks = [top for (s, _), top in zip(jobs, tops, strict=True) if s == source]
        rows += checkpoint_rows(source, "pooled", np.concatenate(blocks))
    return rows


def _capacity_table(pool: ProcessPoolExecutor) -> list[Row]:
    cell = CAPACITY_CELL
    simulated = list(pool.map(capacity_replicate, range(CAPACITY_REPLICATES)))
    rng = cell_rng("diagnostic-capacity-formula")
    lam = np.array([cell["lam"]])
    formula, error = capacity_pi_with_error(
        lam, int(cell["k"]), cell["alpha"], rng, CAPACITY_FORMULA_MC
    )
    return capacity_rows(simulated, float(formula[0]), float(error[0]), REPLICATE_TRIALS)


def _checkpoint_lines(rows: list[Row]) -> list[str]:
    lines = ["| source | trials | k | α | rate | z |", "|---|---|---|---|---|---|"]
    for row in rows:
        if row["block"] == "pooled":
            lines.append(
                f"| {row['source']} | {row['trials']:,} | {row['k']} | {row['alpha']} | "
                f"{row['rate']:.5f} | {row['z']:+.2f} |"
            )
    return lines


def render_diagnostics(out: Path = OUT) -> str:
    """``SUMMARY.md`` for the diagnostic, read back from its tables and manifest."""
    manifest = json.loads((out / "manifest.json").read_text())
    capacity = load(out, "capacity_replication")
    pooled = capacity[-1]
    replicate_z = ", ".join(f"{row['z']:+.2f}" for row in capacity[:-1])
    lines = [
        "# Step 1 replication diagnostic",
        "",
        "Generated by `research/abstention/experiments/step1_diagnostics.py`; the decision "
        "rule is in its docstring and was committed before this run. The full-run results "
        "in `../SUMMARY.md` are unchanged.",
        "",
        f"Run at commit `{manifest['git']['commit'][:12]}` (uncommitted tracked changes: "
        f"{manifest['git']['tracked_changes']}).",
        "",
        f"## Checkpoint cell, N = {CHECKPOINT_N:,}: "
        f"verdict **{manifest['verdicts']['checkpoint']}**",
        "",
        *_checkpoint_lines(load(out, "checkpoint_replication")),
        "",
        f"## Capacity cell: verdict **{manifest['verdicts']['capacity']}**",
        "",
        f"Cell {json.dumps(CAPACITY_CELL)}. Pooled over {pooled['trials']:,} trials: simulated "
        f"{pooled['simulated']:.5f}, formula {pooled['formula']:.5f} "
        f"(Monte Carlo se {pooled['formula_se']:.1e}), z = {pooled['z']:+.2f}. "
        f"Replicate z: {replicate_z}.",
    ]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Step 1 replication diagnostic")
    parser.add_argument("--render-only", action="store_true", help="rewrite SUMMARY.md only")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    if not args.render_only:
        _run_and_write()
    (OUT / "SUMMARY.md").write_text(render_diagnostics(OUT))
    LOG.info("wrote %s", OUT / "SUMMARY.md")


def _run_and_write() -> None:
    revision = git_revision()
    with ProcessPoolExecutor(max_workers=WORKERS) as pool:
        checkpoint = _checkpoint_table(pool)
        capacity = _capacity_table(pool)
    capacity_pooled = capacity[-1]
    verdicts = {
        "checkpoint": checkpoint_verdict(checkpoint),
        "capacity": "chance" if abs(capacity_pooled["z"]) <= Z_LIMIT else "systematic",
    }
    write_csv_gz(OUT / "checkpoint_replication.csv.gz", checkpoint)
    write_csv_gz(OUT / "capacity_replication.csv.gz", capacity)
    write_json(
        OUT / "manifest.json",
        {
            "purpose": "replication of the two Step 1 criteria missed by the full run",
            "base_seed": BASE_SEED,
            "verdicts": verdicts,
            "git": revision,
            "environment": environment(),
        },
    )
    LOG.info("verdicts: %s", verdicts)


if __name__ == "__main__":
    main()
