"""Exploratory: the shape-corrected variant on the Step 2 development rows (Section 8.2.12).

One run on the committed pilot rows (``results/step2/rows.csv.gz``), no new data:

- ``gamma`` pooled over development I-a at N0 (``research.abstention.shape``);
- split-conformal threshold at alpha = 0.05 on the same rows, in-sample, as F3 does;
- top-1 margin matched to the variant's realised I-a fires; ``rho`` = variant fires /
  margin fires on Category III at N0, decided from the counts as F3 is;
- 95% interval from the pilot's 2,000 cluster resamples, refitting ``gamma``, the
  threshold and the margin in every resample; resamples with no finite threshold or with
  no margin fire are left out of it and counted by cause;
- beside it, with no decision: the plain gap ratio under the same conformal wrapper
  (``gamma = inf``), the beyond-endpoint counts, and FRR at 10x with everything carried.

If ``rho < 0.80``, or no finite threshold exists, the variant becomes an ablation.

The run refuses to start unless the definition (``docs/research/PROPOSAL.md``), this code,
the helpers it calls and the input rows are committed and unchanged, and it never
overwrites an earlier reading. It records both definition commits, the environment and the
SHA-256 of the input rows.
"""

from __future__ import annotations

import argparse
import hashlib
import math
import subprocess
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from research.abstention.experiments.common import (
    REPO_ROOT,
    environment,
    git_revision,
    read_csv_gz,
    write_json,
)
from research.abstention.experiments.step2_analysis import (
    PRIMARY_ALPHA,
    RESAMPLES,
    RHO_LIMIT,
    Context,
    FloatArray,
    IndexArray,
    PilotTable,
    Reading,
    f3_holds,
    matched_threshold,
    percentile_interval,
    rows_of,
)
from research.abstention.experiments.step2_pilot import table_from_rows
from research.abstention.shape import GAMMA_GRID, K, loglik_table, shape_statistic

PILOT_ROWS = REPO_ROOT / "research" / "abstention" / "results" / "step2" / "rows.csv.gz"
OUT = REPO_ROOT / "research" / "abstention" / "results" / "step2_shape"
SEED_KEY = "step2-bootstrap"  # the key Context.build draws the pilot's resamples from
TEXT_PATHS = ("docs/research/PROPOSAL.md",)
CODE_PATHS = ("research/abstention/shape.py", "research/abstention/experiments/step2_shape.py")
GUARDED_PATHS = (
    "research/abstention/experiments/step2_analysis.py",
    "research/abstention/experiments/common.py",
    "research/abstention/experiments/step2_pilot.py",
    "research/abstention/stats.py",
    "research/abstention/results/step2/rows.csv.gz",
)
RESULT_FILES = ("readings.json", "SUMMARY.md")

GitRunner = Callable[..., str]


def _git(*args: str) -> str:
    completed = subprocess.run(
        ["git", *args], cwd=REPO_ROOT, capture_output=True, text=True, check=True
    )
    return completed.stdout.strip()


def definition_commits(run: GitRunner = _git) -> dict[str, str]:
    """Last commits of the definition text and of this code.

    The text, the code, the helpers it calls and the input rows must all be clean.
    """
    if run("status", "--porcelain", "--", *TEXT_PATHS, *CODE_PATHS, *GUARDED_PATHS):
        raise RuntimeError("commit the definition, the code and its inputs before the run")
    commits = {
        "text": run("log", "-1", "--format=%H", "--", *TEXT_PATHS),
        "code": run("log", "-1", "--format=%H", "--", *CODE_PATHS),
    }
    missing = [name for name, commit in commits.items() if not commit]
    if missing:
        raise RuntimeError(f"no commit holds the {' and '.join(missing)} of the definition")
    return commits


def ensure_fresh(out: Path) -> None:
    """Refuse to run where a reading already exists."""
    for name in RESULT_FILES:
        if (out / name).exists():
            raise FileExistsError(f"{out / name} exists; name a new --out directory")


def gamma_quartiles(gammas: Sequence[float]) -> list[float]:
    """Quartiles as observed grid values, so an infinite ``gamma`` stays infinite."""
    return [float(x) for x in np.percentile(gammas, [25, 50, 75], method="inverted_cdf")]


def _check_top(top: FloatArray) -> None:
    if top.ndim != 2 or top.shape[1] < K + 1:
        raise ValueError(f"need the top {K + 1} scores of every memory")
    if not np.all(np.isfinite(top[:, : K + 1])):
        raise ValueError("scores must be finite")
    if np.any(np.diff(top[:, : K + 1], axis=1) > 0):
        raise ValueError("scores must be in decreasing order")


def conformal_threshold(null: FloatArray, alpha: float) -> float:
    """Split-conformal threshold: fire iff the statistic is strictly above it.

    Allows ``floor(alpha (n + 1)) - 1`` of the ``n`` calibration values above it; undefined
    values never fire. ``+inf`` when no finite threshold meets that allowance.
    """
    allowed = math.floor(alpha * (null.size + 1)) - 1
    if allowed < 0:
        return math.inf
    return matched_threshold(np.where(np.isnan(null), -np.inf, null), allowed)


def _fires(stat: FloatArray, threshold: float) -> np.ndarray:
    return np.asarray(np.nan_to_num(stat, nan=-np.inf) > threshold)


@dataclass(frozen=True)
class Precomputed:
    """Per memory: invariant log-likelihood and statistic at every grid ``gamma``."""

    loglik: FloatArray
    stat: FloatArray
    margin: FloatArray
    evidence: np.ndarray

    @classmethod
    def build(cls, table: PilotTable, grid: Sequence[float] = GAMMA_GRID) -> Precomputed:
        stat = np.column_stack([shape_statistic(table.top, gamma) for gamma in grid])
        return cls(loglik_table(table.top, tuple(grid)), stat, table.margin, table.top_is_evidence)

    def plain(self) -> Precomputed:
        """The same reading with ``gamma`` forced to infinity (the last grid column)."""
        forced = np.full_like(self.loglik, -np.inf)
        forced[:, -1] = 0.0
        return Precomputed(forced, self.stat, self.margin, self.evidence)


def compare(pre: Precomputed, null: IndexArray, answer: IndexArray) -> Reading:
    column = int(np.argmax(np.nansum(pre.loglik[null], axis=0)))
    stat = pre.stat[:, column]
    threshold = conformal_threshold(stat[null], PRIMARY_ALPHA)
    base: Reading = {"gamma": GAMMA_GRID[column], "column": column, "threshold": threshold}
    if math.isinf(threshold):
        return {**base, "calibratable": False, "rho": None, "below_limit": False}
    fired = _fires(stat, threshold)
    tau = matched_threshold(pre.margin[null], int(fired[null].sum()))
    margin_fired = pre.margin > tau
    counts = {
        "answer_fires_gap": int(fired[answer].sum()),
        "answer_fires_baseline": int(margin_fired[answer].sum()),
    }
    variant, margin = counts["answer_fires_gap"], counts["answer_fires_baseline"]
    return {
        **base,
        "calibratable": True,
        "null_rows": int(null.size),
        "null_fires": int(fired[null].sum()),
        "tau_margin": tau,
        "margin_null_fires": int(margin_fired[null].sum()),
        "answer_rows": int(answer.size),
        "answer_fires_variant": variant,
        "answer_fires_margin": margin,
        "rho": None if margin == 0 else variant / margin,
        "below_limit": f3_holds(counts),
        "strict_variant": float((fired[answer] & pre.evidence[answer]).mean()),
        "strict_margin": float((margin_fired[answer] & pre.evidence[answer]).mean()),
    }


def _resampled(pre: Precomputed, context: Context, calibratable: bool) -> Reading:
    """Bootstrap quartiles of ``gamma``; with a calibratable point, the interval for rho."""
    null_groups, answer_groups = context.groups("I-a", "N0"), context.groups("III", "N0")
    readings = [
        compare(pre, rows_of(draw, null_groups), rows_of(draw, answer_groups))
        for draw in context.draws
    ]
    result: Reading = {"gamma_quartiles": gamma_quartiles([r["gamma"] for r in readings])}
    if not calibratable:
        return result
    rhos = [r["rho"] for r in readings if r["rho"] is not None]
    interval = percentile_interval(np.asarray(rhos, dtype=np.float64)) if rhos else None
    return {
        **result,
        "rho_ci": interval,
        # as F3: an interval containing 0.80 means the decision is not statistically clear
        "rho_clear": None if interval is None else not interval[0] <= RHO_LIMIT <= interval[1],
        "uncalibratable_resamples": sum(not r["calibratable"] for r in readings),
        "margin_zero_resamples": sum(r["calibratable"] and r["rho"] is None for r in readings),
    }


def _carried(pre: Precomputed, table: PilotTable, point: Reading) -> Reading:
    null = table.cell("I-a", "10x")
    fired = _fires(pre.stat[:, point["column"]], point["threshold"])
    return {
        "frr_variant": float(fired[null].mean()),
        "frr_margin": float((pre.margin[null] > point["tau_margin"]).mean()),
    }


def analyse_shape(table: PilotTable, resamples: int) -> Reading:
    _check_top(np.asarray(table.top, dtype=np.float64))
    context = Context.build(table, resamples)
    pre = Precomputed.build(table)
    null, answer = table.cell("I-a", "N0"), table.cell("III", "N0")
    point = compare(pre, null, answer)
    plain = compare(pre.plain(), null, answer)
    stat = pre.stat[:, point["column"]]
    cells = {"I-a N0": null, "I-a 10x": table.cell("I-a", "10x"), "III N0": answer}
    reading: Reading = {
        **point,
        "to_ablation": not point["calibratable"] or point["below_limit"],
        "likelihood_gain_over_plain": float(
            2 * (np.nansum(pre.loglik[null, point["column"]]) - np.nansum(pre.loglik[null, -1]))
        ),
        "beyond_endpoint": {
            name: int(np.isposinf(stat[rows]).sum()) for name, rows in cells.items()
        },
        "undefined_rows": {
            name: int(np.isnan(pre.stat[rows, -1]).sum()) for name, rows in cells.items()
        },
        "plain_recalibrated": {
            key: plain.get(key)
            for key in (
                "threshold",
                "null_fires",
                "answer_fires_variant",
                "answer_fires_margin",
                "rho",
            )
        },
    }
    if point["calibratable"]:
        reading["carried_10x"] = _carried(pre, table, point)
    return {**reading, **_resampled(pre, context, point["calibratable"])}


def _number(value: Any, digits: int = 3) -> str:
    return "undefined" if value is None else f"{value:.{digits}f}"


def _shape_lines(reading: Mapping[str, Any]) -> list[str]:
    """What is reported whether or not a threshold exists."""
    plain = reading["plain_recalibrated"]
    return [
        f"- Pooled shape γ̂ = {reading['gamma']:.3g} (bootstrap quartiles "
        f"{', '.join(f'{g:.3g}' for g in reading['gamma_quartiles'])}); twice the "
        f"log-likelihood gain over γ = ∞: {reading['likelihood_gain_over_plain']:.1f}.",
        f"- Top score beyond the fitted endpoint: {reading['beyond_endpoint']}; "
        f"undefined rows (no spread): {reading['undefined_rows']}.",
        f"- Beside it, no decision: the plain gap ratio under the same conformal wrapper "
        f"fires on {plain['null_fires']} nulls and {plain['answer_fires_variant']} answers "
        f"(ρ = {_number(plain['rho'])}).",
    ]


def render_shape_summary(reading: Mapping[str, Any], provenance: Mapping[str, Any]) -> str:
    verdict = "**moves to the ablations**" if reading["to_ablation"] else "stays secondary"
    definition = provenance["definition"]
    lines = [
        "# Shape-corrected variant: EXPLORATORY check on the development rows",
        "",
        "Generated by `research/abstention/experiments/step2_shape.py` from "
        "`../step2/rows.csv.gz`. Definition: `docs/research/PROPOSAL.md`, Section 8.2.12, "
        f"last changed in commit `{definition['text'][:12]}`; code last changed in commit "
        f"`{definition['code'][:12]}`; both committed before this run. EXPLORATORY: the "
        "development rows were read in the Step 2 pilot, and the pilot's outcome is why this "
        f"check exists. Run at commit `{str(provenance['commit'])[:12]}` (uncommitted tracked "
        f"changes: {provenance['tracked_changes']}).",
        "",
        "Rule: ρ̂ < 0.80 (decided from the answer counts), or no finite threshold, moves the "
        f"variant to the ablations. Result: the variant {verdict}.",
        "",
    ]
    if not reading["calibratable"]:
        return "\n".join(
            [
                *lines,
                "No finite split-conformal threshold exists; ρ̂ is not computed.",
                "",
                *_shape_lines(reading),
                "",
            ]
        )
    if reading["rho_ci"] is None:
        interval = "no interval (every resample left out)"
    else:
        low, high = reading["rho_ci"]
        clear = "statistically clear" if reading["rho_clear"] else "not statistically clear"
        interval = f"95% interval [{low:.3f}, {high:.3f}], so the decision is {clear}"
    carried = reading["carried_10x"]
    return "\n".join(
        [
            *lines,
            *_shape_lines(reading),
            f"- I-a at N0: the variant fires on {reading['null_fires']} of "
            f"{reading['null_rows']}; the margin matched to it "
            f"(τ = {reading['tau_margin']:.5f}) on {reading['margin_null_fires']}.",
            f"- Category III at N0: variant {reading['answer_fires_variant']}, margin "
            f"{reading['answer_fires_margin']} of {reading['answer_rows']}. "
            f"**ρ̂ = {_number(reading['rho'])}**, {interval}; "
            f"left out of the interval: {reading['uncalibratable_resamples']} resamples with no "
            f"finite threshold, {reading['margin_zero_resamples']} where the margin never fires.",
            f"- Strict rates (fired and top item is evidence): variant "
            f"{reading['strict_variant']:.3f}, margin {reading['strict_margin']:.3f}.",
            f"- Carried unchanged to 10×: variant FRR {carried['frr_variant']:.3f}, margin "
            f"{carried['frr_margin']:.3f}.",
            "",
        ]
    )


def write_shape_results(
    out: Path,
    reading: Mapping[str, Any],
    provenance: Mapping[str, Any],
    record: Mapping[str, Any] | None = None,
) -> None:
    """Render first, so a rendering error leaves nothing behind; then write both files."""
    summary = render_shape_summary(reading, provenance)
    payload = {**reading, **(record or {}), "git": dict(provenance), "exploratory": True}
    write_json(out / "readings.json", payload)
    (out / "SUMMARY.md").write_text(summary, encoding="utf-8")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Exploratory shape-corrected variant (dev)")
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args(argv)
    ensure_fresh(args.out)
    provenance = {**git_revision(), "definition": definition_commits()}
    record = {
        "input": {
            "rows": PILOT_ROWS.name,
            "sha256": hashlib.sha256(PILOT_ROWS.read_bytes()).hexdigest(),
            "resamples": RESAMPLES,
            "seed_key": SEED_KEY,
        },
        "environment": environment(),
    }
    table = table_from_rows(read_csv_gz(PILOT_ROWS))
    write_shape_results(args.out, analyse_shape(table, RESAMPLES), provenance, record)


if __name__ == "__main__":
    main()
