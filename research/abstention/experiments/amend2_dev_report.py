"""``SUMMARY.md`` of the Amendment 2 development stage (``docs/research/PROPOSAL.md`` 8.2.9).

Every number is copied from ``readings.json`` or ``manifest.json``; nothing is computed here
except formatting.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

Reading = Mapping[str, Any]
RULES = (
    "C", "U", "O-dev", "margin_deployed", "margin_matched", "gap_deployed", "gap_matched",
    "bound_inversion", "p3_shift", "own_haystack",
)  # fmt: skip


def _num(value: float | None, digits: int = 4) -> str:
    return "n/a" if value is None else f"{value:.{digits}f}"


def _mark(flag: object) -> str:
    return "yes" if flag else "**no**"


def _checks(readings: Reading) -> list[str]:
    section3 = readings["section3"]
    lines = [
        "## Checks",
        "",
        f"- Every memory built: {_mark(readings['all_memories_built'])}"
        + (f" ({'; '.join(readings['unbuilt'])})" if readings["unbuilt"] else ""),
        f"- Section 3: {len(section3['unflagged'])} of {section3['questions']} development "
        f"questions have no flagged turn; all end in `_abs`: "
        f"{_mark(section3['all_unflagged_are_abstention'])}",
    ]
    regression = readings.get("regression")
    if regression is not None:
        changes = regression["top_is_evidence_changes"]
        lines.append(
            f"- Regression against the pilot (bge-small): {regression['matched_rows']} of "
            f"{regression['pilot_rows']} rows matched, largest score difference "
            f"{regression['max_abs_score_difference']:.3g} (tolerance "
            f"{regression['tolerance']:g}), item-count mismatches "
            f"{regression['item_count_mismatches']}: {_mark(regression['within_tolerance'])}; "
            f"`top_is_evidence` changes: {len(changes)}"
        )
        lines += [
            f"  - {c['category']} {c['size']} {c['query_id']} / {c['haystack_id']}: pilot "
            f"{c['pilot']}, now {c['new']}"
            for c in changes
        ]
    return [*lines, ""]


def _guard_lines(name: str, guards: Reading) -> list[str]:
    failing = [u for u in guards["uses"] if not u["ok"]]
    if not failing:
        return [f"- {name}: every use holds ({len(guards['uses'])} uses)"]
    worst = max(failing, key=lambda u: u["rows_last_stored_above_t"])
    return [
        f"- {name}: **{len(failing)} of {len(guards['uses'])} uses fail**; worst: t "
        f"{worst['t']:.4f}, m {worst['m']}, {worst['rows_last_stored_above_t']} rows with the "
        f"last stored score (z{guards['stored_depth']}) > t, "
        f"{worst['rows_d_not_below_other_items']} rows with d >= n_q - N0"
    ]


def _gate(name: str, reading: Reading) -> list[str]:
    gate = reading["gate"]
    lines = [
        f"### {name}: gate {'passed' if gate['passed'] else '**not passed**'}",
        "",
        "| Fit fold | Size | tau | Rows | Fires | FRR |",
        "|---|---|---|---|---|---|",
    ]
    for direction in gate["directions"]:
        for size, cell in direction["sizes"].items():
            lines.append(
                f"| {direction['fit_fold']} | {size} | {cell['tau']:.4f} | {cell['rows']} | "
                f"{cell['fires']} | {cell['frr']:.4f} |"
            )
    low, high = gate["band"]
    for size, pooled in gate["pooled"].items():
        lines.append(
            f"| pooled | {size} | | {pooled['rows']} | {pooled['fires']} | "
            f"{pooled['frr']:.4f} (in [{low}, {high}]: {_mark(pooled['in_band'])}) |"
        )
    lines += ["", f"- FRR in band at 10x and 100x: {_mark(gate['frr_in_band'])}"]
    for direction in gate["directions"]:
        lines += _guard_lines(
            f"8.2.3 guards, fold {direction['fit_fold']} fit", direction["guards"]
        )
    lines += _guard_lines("8.2.3 guards, full fit", gate["full_fit"]["guards"])
    lines += [f"- Every memory built: {_mark(gate['all_memories_built'])}", ""]
    return lines


def _frozen(reading: Reading) -> list[str]:
    frozen = reading["frozen"]
    lines = ["| alpha | U = tau_1 | tau_3 | tau_10 | tau_30 | tau_100 | deployed margin |"]
    lines.append("|---|---|---|---|---|---|---|")
    for alpha, taus in frozen["c"].items():
        lines.append(
            f"| {alpha} | "
            + " | ".join(f"{taus[m]:.4f}" for m in ("1", "3", "10", "30", "100"))
            + f" | {frozen['margin_deployed'][alpha]:.4f} |"
        )
    lines += [
        f"- {rule} not computed: {frozen[rule]['not_computed']}"
        for rule in ("bound_inversion", "p3_shift", "own_haystack")
        if "not_computed" in frozen[rule]
    ]
    prediction = frozen["f5_prediction"]["0.05"]
    lines += [
        "",
        "F5 prediction for U at alpha 0.05 (FRR_hat(tau_1; m)): "
        + ", ".join(f"{m}x {prediction[m]:.4f}" for m in ("3", "10", "30", "100")),
        "",
    ]
    return lines


def _rates(reading: Reading) -> list[str]:
    development = reading["development"]["0.05"]["sizes"]
    lines = [
        "Development rates at alpha 0.05 (descriptive; matched rules fitted in-sample):",
        "",
        "| Size | Rule | FRR (I-a) | strict (III) | plain (III) | fire (II-a) |",
        "|---|---|---|---|---|---|",
    ]
    for size, cell in development.items():
        lines.append(
            f"| {size} | top-1, no abstention (III) | | {_num(cell['top1_no_abstention'])} | | |"
        )
        for rule in (r for r in RULES if r in cell["frr"]):
            lines.append(
                f"| {size} | {rule} | {_num(cell['frr'][rule])} | {_num(cell['strict'][rule])} | "
                f"{_num(cell['plain'][rule])} | {_num(cell['abstention_fire'][rule])} |"
            )
    return [*lines, ""]


def _depth(reading: Reading) -> list[str]:
    depth = reading["stored_depth"]
    return [
        f"Stored depth (8.2.3): t_low {depth['t_low']:.6f}, k {depth['k']} (smallest tau_1 at "
        f"alpha {depth['alpha']} over the full fit, both folds and {depth['resamples']} "
        f"procedure resamples); pairs needing more than 21 scores "
        f"{depth['pairs_needing_more_than_21']}; largest count above t_low "
        f"{depth['largest_count_above_t_low']}.",
        "",
    ]


def _scorer(name: str, reading: Reading) -> list[str]:
    pairs = reading["calibration_pairs"]
    return [
        *_gate(name, reading),
        f"Calibration pairs: {pairs['rows']} rows over {pairs['questions']} questions "
        f"({pairs['per_question_min']}-{pairs['per_question_max']} per question).",
        "",
        *_depth(reading),
        *_frozen(reading),
        *_rates(reading),
    ]


def _manifest_lines(manifest: Reading) -> list[str]:
    memories: Mapping[str, int] = manifest["memories"]
    counts = ", ".join(f"{key} {count}" for key, count in sorted(memories.items()))
    return [
        "## Inputs",
        "",
        f"- Development questions: {manifest['development_questions']}; distinct items: "
        f"{manifest['items']}; calibration pairs: {manifest['calibration_pairs']}",
        f"- Memories by category and size: {counts}",
        f"- Device: {manifest['device']}",
        f"- Git: `{manifest['git']['commit']}`"
        + (" (tracked files changed)" if manifest["git"]["tracked_changes"] else ""),
        "",
    ]


def render_summary(readings: Reading, manifest: Reading) -> str:
    """The development-stage summary: checks, gate per scorer, frozen values, rates."""
    scorers: Sequence[str] = list(readings["scorers"])
    verdict = "passed" if readings["gate_passed"] else "**not passed**"
    lines = [
        "# Amendment 2: development stage and gate",
        "",
        "Development questions only (PROPOSAL.md 8.2.9). No held-out question was read.",
        "",
        f"**Gate (every scorer, every memory built): {verdict}.**",
        "",
        *_manifest_lines(manifest),
        *_checks(readings),
        "## Scorers",
        "",
    ]
    for name in scorers:
        lines += _scorer(name, readings["scorers"][name])
    return "\n".join(lines).rstrip() + "\n"
