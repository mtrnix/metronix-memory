"""``SUMMARY.md`` and the QQ plot of the Step 2 pilot, from its readings and manifest."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import numpy as np

from research.abstention.experiments.step2_analysis import (
    DECISION_ALPHAS,
    F1_FACTOR,
    F2_FACTOR,
    RHO_LIMIT,
    SIZES,
    PilotTable,
)

Reading = Mapping[str, Any]
PROTOCOL_COMMIT = "a569394"


def qq_plot(table: PilotTable, path: Path) -> None:
    """I-a p-values against uniform quantiles, on linear and logarithmic axes."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    p = table.p_value
    figure, axes = plt.subplots(1, 2, figsize=(10, 4.5))
    for size in SIZES:
        values = np.sort(p[table.cell("I-a", size)])
        values = values[~np.isnan(values)]
        expected = (np.arange(1, values.size + 1) - 0.5) / values.size
        for axis in axes:
            axis.plot(expected, values, ".", markersize=2, label=f"I-a, {size}")
    for axis, scale in zip(axes, ("linear", "log"), strict=True):
        axis.plot([1e-4, 1], [1e-4, 1], color="0.5", linewidth=1, label="uniform")
        axis.set_xscale(scale)
        axis.set_yscale(scale)
        axis.set_xlabel("uniform quantile")
        axis.set_ylabel("observed p-value")
        axis.legend()
    figure.suptitle("Step 2 pilot: null p-values, development I-a, k = 20")
    figure.tight_layout()
    figure.savefig(path, dpi=120)
    plt.close(figure)


def _pct(value: float) -> str:
    return f"{value:.3f}"


def _interval(low: float, high: float) -> str:
    return f"[{low:.3f}, {high:.3f}]"


def _rates_lines(rates: Sequence[Reading], categories: tuple[str, ...]) -> list[str]:
    lines = [
        "| category | size | α | trials | rate | 95% interval | rate / α |",
        "|---|---|---|---|---|---|---|",
    ]
    for r in rates:
        if r["category"] in categories:
            lines.append(
                f"| {r['category']} | {r['size']} | {r['alpha']} | {r['trials']} | "
                f"{_pct(r['rate'])} | {_interval(r['ci_low'], r['ci_high'])} | "
                f"{r['rate'] / r['alpha']:.2f} |"
            )
    return lines


def _decision_lines(readings: Reading) -> list[str]:
    frr = {(r["size"], r["alpha"]): r["rate"] for r in readings["rates"] if r["category"] == "I-a"}
    worst = max(frr[(s, a)] / a for s in SIZES for a in DECISION_ALPHAS)
    n0 = ", ".join(f"{frr[('N0', a)] / a:.2f}" for a in DECISION_ALPHAS)
    margin, decided = readings["comparisons"]["margin"], readings["decisions"]
    rho = "undefined" if margin["rho"] is None else f"{margin['rho']:.3f}"
    return [
        "| Id | Rule (pre-registered) | Value | Holds |",
        "|---|---|---|---|",
        f"| F1 | I-a FRR / α > {F1_FACTOR} at α ∈ {{0.05, 0.10}}, N0 or 10× | largest {worst:.2f} "
        f"| {'**yes**' if decided['F1'] else 'no'} |",
        f"| F2 | I-a FRR / α < {F2_FACTOR} at both α ∈ {{0.05, 0.10}}, N0 | {n0} "
        f"| {'**yes**' if decided['F2'] else 'no'} |",
        f"| F3 | ρ̂ < {RHO_LIMIT} (gap / margin answer rate, matched FRR, N0, α = 0.05) | {rho} "
        f"{_interval(*margin['rho_ci'])} | {'**yes**' if decided['F3'] else 'no'} |",
        "",
        f"The F3 interval {'excludes' if decided['F3_clear'] else 'contains'} {RHO_LIMIT}.",
    ]


def _f3_lines(readings: Reading) -> list[str]:
    m = readings["comparisons"]["margin"]
    return [
        f"- Gap test realised FRR on I-a at N0: f = {_pct(m['gap_frr'])}.",
        f"- Margin threshold τ = {m['tau']:.5f} (cosine units); its FRR on the same nulls "
        f"{_pct(m['baseline_frr'])}.",
        f"- Answer rate on III at N0: gap test {_pct(m['ar_gap'])}, margin "
        f"{_pct(m['ar_baseline'])}; difference {m['difference']:+.3f} "
        f"{_interval(*m['difference_ci'])}.",
        f"- Strict rate (fired and top item is evidence): gap test {_pct(m['strict_gap'])}, "
        f"margin {_pct(m['strict_baseline'])}.",
        f"- Resamples where ρ was undefined: {m['rho_undefined_resamples']}.",
    ]


def _secondary_lines(readings: Reading) -> list[str]:
    c = readings["comparisons"]
    top, at005, m = c["top_score"], c["margin_at_frr_005"], c["margin"]

    def rho(r: Reading) -> str:
        return "undefined" if r["rho"] is None else f"{r['rho']:.3f}"

    return [
        f"- Top score s(1) matched the same way: answer rate {_pct(top['ar_baseline'])}, "
        f"ρ = {rho(top)}, FRR {_pct(top['baseline_frr'])}.",
        f"- Margin threshold set to FRR 0.05: FRR {_pct(at005['baseline_frr'])}, answer rate "
        f"{_pct(at005['ar_baseline'])}, ρ = {rho(at005)}.",
        f"- At 10× with N0 thresholds carried over: margin FRR {_pct(m['frr_10x'])}, answer "
        f"rate {_pct(m['ar_10x'])}; top score FRR {_pct(top['frr_10x'])}, answer rate "
        f"{_pct(top['ar_10x'])}. The gap test's 10× rates are in the tables above.",
    ]


def _calibration_lines(readings: Reading) -> list[str]:
    u, ib = readings["uniformity"], readings["ia_against_ib"]
    lines = [
        f"- I-a, {size}: KS distance {u[size]['ks_distance']:.4f} (naive p "
        f"{u[size]['ks_pvalue']:.3g}; rows share queries, so this p is descriptive); "
        f"undefined p-values {u[size]['undefined']}."
        for size in SIZES
    ]
    return [
        *lines,
        f"- Undefined p-values (spacings D2..Dk all zero), over every row: "
        f"{readings['undefined_p_values']}. They count as not firing.",
        f"- I-b − I-a FRR at α = 0.05: {ib['frr_difference_005']:+.3f}; two-sample KS "
        f"p = {ib['ks_pvalue']:.3g}. Materially different: "
        f"{'**yes**' if ib['materially_different'] else 'no'} (rule: |Δ| > 0.02 or p < 0.01).",
    ]


def render_summary(readings: Reading, manifest: Reading) -> str:
    git, embedding = manifest["git"], manifest["embedding"]
    return "\n".join(
        [
            "# Step 2 pilot: development split",
            "",
            "Generated by `research/abstention/experiments/step2_pilot.py`. Protocol and decision "
            f"rules: `docs/research/PROPOSAL.md`, Section 8.1, committed at `{PROTOCOL_COMMIT}` "
            "before any embedding was computed. All rates use k = 20, j = 1.",
            "",
            f"Run at commit `{git['commit'][:12]}` (uncommitted tracked changes: "
            f"{git['tracked_changes']}). {manifest['development_questions']} development "
            f"questions, {readings['clusters']} bootstrap clusters, {manifest['memories']} scored "
            f"memories. Encoder `{manifest['encoder']['model']}` at "
            f"`{manifest['encoder']['revision'][:12]}` on {embedding['device']}: "
            f"{embedding['items']:,} item texts and {embedding['queries']} queries; "
            f"{embedding['encoded_now']:,} encoded in this run in {embedding['seconds']} s.",
            "",
            "## Decisions",
            "",
            *_decision_lines(readings),
            "",
            "## False-retrieval rate (Categories I-a and I-b)",
            "",
            *_rates_lines(readings["rates"], ("I-a", "I-b")),
            "",
            "## Answer rate of the gap test (Category III)",
            "",
            *_rates_lines(readings["rates"], ("III",)),
            "",
            "## F3 in detail",
            "",
            *_f3_lines(readings),
            "",
            "## Reported beside F3, no decision attached",
            "",
            *_secondary_lines(readings),
            "",
            "## Calibration and I-a against I-b",
            "",
            *_calibration_lines(readings),
            "",
            "![QQ plot of I-a p-values](qq_ia.png)",
            "",
        ]
    )
