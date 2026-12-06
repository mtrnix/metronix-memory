"""``SUMMARY.md`` of the Amendment 2 held-out run (``docs/research/PROPOSAL.md`` 8.2.10).

Every number is copied from ``readings.json`` and ``manifest.json``; nothing is computed here
except formatting. The labels come first: Claim A and Claim B on bge-small, each on its own
line, then each replication claim by claim, then BM25's scope statement (8.2.6: "Claim A and
Claim B are reported separately; there is no combined label").
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

Reading = Mapping[str, Any]
PRIMARY = "0.05"
COMPONENT_SIZES = ("10x", "100x")
F5_SIZES = ("3x", "10x", "30x", "100x")
STRICT_RULES = ("C", "margin_matched", "gap_matched", "margin_deployed", "U", "O-ho")
SCOPE_NOTE = "scope statement, 8.2.6"
MARGIN_BAND = "[0.025, 0.075]"  # 8.2.5: the band of the deployed margin's FRR


def _num(value: object, digits: int = 4) -> str:
    return "n/a" if not isinstance(value, int | float) else f"{value:.{digits}f}"


def _ci(reading: Reading) -> str:
    return f"[{_num(reading.get('ci_low'))}, {_num(reading.get('ci_high'))}]"


def _passes(reading: Reading) -> str:
    if "passes" not in reading:
        return "no label"
    return "passes" if reading["passes"] else "does not pass"


def _label_lines(labels: Reading) -> list[str]:
    claim_a, claim_b = labels["claim_a"], labels["claim_b"]
    sides = "; ".join(f"{size}: {side}" for size, side in claim_a["f5_sides"].items())
    return [
        "## Labels (8.2.6)",
        "",
        f"- **Claim A, calibration** ({claim_a['scorer']}): **{claim_a['label']}**",
        f"  - C's FRR component at alpha 0.05: {claim_a['frr_component']}; F5 for U: "
        f"{claim_a['f5']}" + (f" ({sides})" if sides else ""),
        f"- **Claim B, power** ({claim_b['scorer']}): **{claim_b['label']}**",
        *(
            f"  - {key}: lower 2.5th percentile {_num(c['lower_2_5'])}, {_passes(c)}"
            for key, c in claim_b["comparisons"].items()
        ),
        "",
        "Replications, each claim separately (8.2.6):",
        "",
        *(
            f"- {name}: Claim A {r['claim_a']}; Claim B {r['claim_b']}"
            for name, r in labels["replications"].items()
        ),
        *(f"- {name}: {label} ({SCOPE_NOTE})" for name, label in labels["scope"].items()),
        "",
        "Claim A and Claim B are separate labels; no combined label is given (8.2.6).",
        "",
    ]


def _frr_table(scorers: Reading) -> list[str]:
    lines = [
        "## C's false-refusal rate (I-a)",
        "",
        "| scorer | alpha | size | fires | rows | FRR | 95% interval (conditional) |",
        "|---|---|---|---|---|---|---|",
    ]
    for name, scorer in scorers.items():
        for alpha, by_size in scorer["frr_points"].items():
            for size, point in by_size.items():
                interval = scorer["sizes"][alpha][size]["frr/C"]
                lines.append(
                    f"| {name} | {alpha} | {size} | {point['fires']} | {point['rows']} | "
                    f"{_num(point['frr'])} | {_ci(interval)} |"
                )
    return [*lines, ""]


def _strict_table(scorers: Reading) -> list[str]:
    head = " | ".join(f"strict/{rule}" for rule in STRICT_RULES)
    lines = [
        "## Strict answer rates on III at alpha 0.05, with the top-1 ceiling",
        "",
        f"| scorer | size | {head} | top-1 ceiling |",
        "|---|---|" + "---|" * (len(STRICT_RULES) + 1),
    ]
    for name, scorer in scorers.items():
        for size, readings in scorer["sizes"][PRIMARY].items():
            rates = " | ".join(_num(readings[f"strict/{rule}"]["point"]) for rule in STRICT_RULES)
            top1 = scorer["top1_ceiling"][size]["point"]
            lines.append(f"| {name} | {size} | {rates} | {_num(top1)} |")
    return [*lines, ""]


def _comparison_table(scorers: Reading, holm: Reading) -> list[str]:
    lines = [
        "## Answer-rate comparisons, strict/C minus strict/matched (alpha 0.05)",
        "",
        "| scorer | comparison | point | 95% interval | one-sided p | Holm p | reading |",
        "|---|---|---|---|---|---|---|",
    ]
    for name, scorer in scorers.items():
        for key, c in scorer["comparisons"].items():
            lines.append(
                f"| {name} | {key} | {_num(c['point'])} | {_ci(c)} | {_num(c['p_one_sided'])} "
                f"| {_num(holm.get(f'{name}/{key}'))} | {_passes(c)} |"
            )
    return [*lines, ""]


def _f5_size(size: str, reading: Reading) -> str:
    low, high = reading["band"]
    side = f" {reading['side']}" if reading.get("side") else ""
    return f"{size} [{_num(low)}, {_num(high)}]{side}"


def _f5_lines(scorers: Reading) -> list[str]:
    lines = ["## F5 for U: observed minus predicted at the refitted tau_1 (alpha 0.05)", ""]
    for name, scorer in scorers.items():
        f5 = scorer["f5"][PRIMARY]
        bands = "; ".join(_f5_size(size, f5["sizes"][size]) for size in F5_SIZES)
        holds = f"holds: {f5['holds']}" if "holds" in f5 else "no label"
        lines.append(f"- {name}: {bands}; {holds}")
    return [*lines, ""]


def _f4_lines(scorers: Reading) -> list[str]:
    lines = ["## F4: the deployed gap test (Section 8, each scorer separately)", ""]
    for name, scorer in scorers.items():
        f4 = scorer["f4"]
        cells = ", ".join(f"{cell} p={_num(p)}" for cell, p in f4["cells"].items())
        slope = f4["slope"][PRIMARY]
        holds = f"holds {f4['holds']}" if "holds" in f4 else "no label"
        lines.append(
            f"- {name}: {holds}; {cells}; slope at 0.05 {_num(slope['point'])} {_ci(slope)}"
        )
    return [*lines, ""]


def _hub_lines(scorers: Reading) -> list[str]:
    lines = ["## Hub diagnostic (C at alpha 0.05, 100x I-a false fires; 8.2.7)", ""]
    for name, scorer in scorers.items():
        hub, variant = scorer["hub"], scorer["without_hub"]
        dropped = (
            f"; reported again without hub rows ({variant['rows_dropped']} rows dropped, "
            "no label changed)"
            if variant
            else ""
        )
        lines.append(
            f"- {name}: {hub['false_fires']} false fires, hub share {_num(hub['share'])}, "
            f"above the 0.10 limit: {hub['above_limit']}; {len(hub['tied'])} tied, "
            f"combined share {_num(hub['tied_share'])}{dropped}"
        )
    return [*lines, ""]


def _sentence_size(size: str, reading: Reading) -> str:
    """One size of 8.2.5: the direction, the deployed margin's FRR against its band, and
    whether the sentence is not used there (``delta_margin`` passes)."""
    frr = reading["margin_frr"]
    return (
        f"  - {size}: {reading['direction']}; deployed margin FRR {_num(frr['frr'])} "
        f"({frr['fires']} of {frr['rows']}), in {MARGIN_BAND}: {frr['in_band']}; "
        f"sentence not used at this size: {reading['sentence_not_used']}"
    )


def _sentence_lines(scorers: Reading) -> list[str]:
    lines = ["## Readings behind the sentence of 8.2.5 (no decision)", ""]
    for name, scorer in scorers.items():
        sentence = scorer.get("sentence")
        if sentence is None:
            continue
        lines.append(f"- {name}: applies {sentence['applies']}")
        lines.extend(_sentence_size(size, r) for size, r in sentence["sizes"].items())
    return [*lines, ""]


def _first_step_lines(manifest: Reading) -> list[str]:
    first = manifest["first_step"]
    section3, counts = first["section3"], first["counts"]
    return [
        "## First step (8.2.10)",
        "",
        f"- Every held-out memory built: {not first['chains']['unbuildable']}",
        f"- Section 3: {len(section3['unflagged'])} of {section3['questions']} held-out "
        f"questions have no flagged turn; all end in `_abs`: "
        f"{section3['all_unflagged_are_abstention']}",
        f"- Sessions shared with the development split: "
        f"{first['shared_sessions_with_development']}",
        f"- Counts differing from the expected ones (recorded, not a stop): "
        f"{', '.join(counts['differing']) or 'none'}",
        "",
    ]


def _run_lines(manifest: Reading) -> list[str]:
    earlier: Sequence[str] = manifest["earlier_heldout_outputs"]
    return [
        "## Run",
        "",
        f"- Label: {manifest['label']}",
        f"- Freeze commit {manifest['freeze_commit']}, amendment commit "
        f"{manifest['amendment_commit']}",
        f"- Config SHA-256 {manifest['config_sha256']}; code digest {manifest['code_digest']} "
        f"(unchanged since the freeze: {manifest['code_unchanged_since_freeze']})",
        f"- Commit {manifest['git']['commit']}; held-out questions "
        f"{manifest['heldout_questions']}",
        f"- Earlier held-out score outputs: {len(earlier)}",
        "",
    ]


def render_summary(readings: Reading, manifest: Reading) -> str:
    """The held-out run's ``SUMMARY.md``: labels first, then the numbers behind them."""
    scorers = readings["scorers"]
    lines = [
        "# Amendment 2, the held-out run (PROPOSAL.md 8.2.10)",
        "",
        f"Run label: **{readings['label']}**. Every number is copied from `readings.json` "
        "and `manifest.json`.",
        "",
        *_label_lines(readings["labels"]),
        *_frr_table(scorers),
        *_strict_table(scorers),
        *_comparison_table(scorers, readings["holm"]),
        *_f5_lines(scorers),
        *_f4_lines(scorers),
        *_hub_lines(scorers),
        *_sentence_lines(scorers),
        *_first_step_lines(manifest),
        *_run_lines(manifest),
    ]
    return "\n".join(lines)
