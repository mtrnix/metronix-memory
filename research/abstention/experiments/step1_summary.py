"""Render ``SUMMARY.md`` for Step 1 from the committed result tables.

Every number in the summary is read back from the ``*.csv.gz`` files of the run, so the
summary can be regenerated from the raw results alone:

    python -m research.abstention.experiments.step1_summary research/abstention/results/step1

The decision rules are fixed here, before the full run:

- a rate is "within Monte Carlo error" of its target when ``|z| <= Z_LIMIT``;
- a uniformity test "rejects" when its p-value is below ``KS_LEVEL``;
- an over-firing claim across many cells uses a one-sided Bonferroni threshold at
  family-wise level ``FAMILYWISE_LEVEL``.
"""

from __future__ import annotations

import json
import math
import sys
from collections.abc import Callable, Iterable, Sequence
from pathlib import Path
from typing import Any

from scipy import stats

from research.abstention.experiments.common import read_csv_gz

Row = dict[str, Any]

Z_LIMIT = 3.0
KS_LEVEL = 0.01
FAMILYWISE_LEVEL = 0.01
TWO_SIDED_TAIL = 2 * float(stats.norm.sf(Z_LIMIT))
PRIMARY_K = 20
PRIMARY_ALPHA = 0.05
FAMILY_COLUMNS = (21, 100, 10_000, 1_000_000)
TAIL_ORDER = {"exponential": 0, "ifr": 1, "dfr": 2}


# --- loading and formatting ---------------------------------------------------------------


def _convert(value: str) -> Any:
    if value in ("True", "False"):
        return value == "True"
    for kind in (int, float):
        try:
            return kind(value)
        except ValueError:
            continue
    return value


def load(out: Path, name: str) -> list[Row]:
    """Read one result table with numbers and booleans converted back."""
    rows = read_csv_gz(out / f"{name}.csv.gz")
    return [{key: _convert(value) for key, value in row.items()} for row in rows]


def _num(value: float, digits: int = 4) -> str:
    if math.isnan(value):
        return "–"
    if value == float("-inf"):
        return "−∞"
    return f"{value:.{digits}f}"


def _table(headers: Sequence[str], rows: Iterable[Sequence[str]]) -> str:
    lines = ["| " + " | ".join(headers) + " |", "|" + "---|" * len(headers)]
    lines += ["| " + " | ".join(str(cell) for cell in row) + " |" for row in rows]
    return "\n".join(lines)


def _where(rows: list[Row], keep: Callable[[Row], bool] | None = None, **match: Any) -> list[Row]:
    selected = [row for row in rows if all(row[key] == value for key, value in match.items())]
    return [row for row in selected if keep is None or keep(row)]


def _one(rows: list[Row], **match: Any) -> Row:
    found = _where(rows, **match)
    if len(found) != 1:
        raise ValueError(f"expected one row for {match}, found {len(found)}")
    return found[0]


def _bonferroni_z(count: int) -> float:
    return float(stats.norm.isf(FAMILYWISE_LEVEL / max(count, 1)))


def _above_bound(row: Row) -> bool:
    bound = row["bound"]
    error = math.sqrt(bound * (1.0 - bound) / row["trials"])
    return bool(row["rate"] > bound + Z_LIMIT * error)


def _verdict(met: bool) -> str:
    return "met" if met else "NOT met"


def _section(*parts: str) -> str:
    return "\n\n".join(parts)


# --- Proposition 1 -------------------------------------------------------------------------


def _checkpoint_row(rows: list[Row]) -> list[str]:
    ordered = sorted(rows, key=lambda r: r["alpha"])
    rates = [f"{_num(r['rate'])} ({r['z']:+.2f})" for r in ordered]
    max_z = max(abs(r["z"]) for r in ordered)
    return [
        f"{ordered[0]['n']:,}",
        str(ordered[0]["k"]),
        *rates,
        f"{max_z:.2f}",
        _num(ordered[0]["ks_pvalue"], 3),
    ]


def _checkpoint_section(prop1: list[Row]) -> str:
    preregistered = _where(prop1, preregistered=True)
    cells = sorted({(r["n"], r["k"]) for r in preregistered})
    body = [_checkpoint_row(_where(preregistered, n=n, k=k)) for n, k in cells]
    alphas = sorted({r["alpha"] for r in prop1})
    worst_z = max(abs(r["z"]) for r in preregistered)
    worst_ks = min(r["ks_pvalue"] for r in preregistered)
    passed = worst_z <= Z_LIMIT and worst_ks >= KS_LEVEL
    comparisons = len(cells) * len(alphas)
    return _section(
        "## 1. Checkpoint 1 (pre-registered): the exact null on exponential scores",
        "Exponential scores drawn in full (no order-statistic shortcut), $j=1$. Each cell: "
        "rejection rate (z-score against $\\alpha$), largest $|z|$, and the Kolmogorov–Smirnov "
        "p-value of the p-values against $U(0,1)$.",
        _table(["N", "k", *[f"FRR α={a}" for a in alphas], "max abs z", "KS p"], body),
        f"Criterion: every $|z|\\le {Z_LIMIT}$ and every KS p $\\ge {KS_LEVEL}$. Under "
        f"exactness about {comparisons * TWO_SIDED_TAIL:.2f} of the {comparisons} rate "
        f"comparisons and {len(cells) * KS_LEVEL:.2f} of the {len(cells)} KS tests would fail "
        "by chance.",
        f"**Result: {'PASS' if passed else 'FAIL'}** (largest $|z|$ = {worst_z:.2f}, "
        f"smallest KS p = {_num(worst_ks, 3)}).",
    )


def _prop1_extra_section(prop1: list[Row]) -> str:
    extra = _where(prop1, preregistered=False)
    tests = {(r["n"], r["k"], r["j"]): r["ks_pvalue"] for r in extra}
    big_z = sum(abs(r["z"]) > Z_LIMIT for r in extra)
    ks_rejections = sum(p < KS_LEVEL for p in tests.values())
    small = _where(extra, lambda r: r["n"] <= 51, j=1, alpha=PRIMARY_ALPHA)
    body = [
        [str(r["n"]), str(r["k"]), _num(r["rate"]), f"{r['z']:+.2f}", _num(r["ks_pvalue"], 3)]
        for r in sorted(small, key=lambda r: (r["n"], r["k"]))
    ]
    return _section(
        "### Proposition 1 beyond the checkpoint: small N and blocks $j>1$",
        f"{len(extra)} further rate comparisons over {len(tests)} cells "
        "($N\\in\\{11,21,51\\}$, and $j\\in\\{\\lfloor k/2\\rfloor,k-1\\}$ at every $N$). "
        f"$|z|>{Z_LIMIT}$: {big_z} (expected by chance {len(extra) * TWO_SIDED_TAIL:.1f}); "
        f"KS p < {KS_LEVEL}: {ks_rejections} (expected {len(tests) * KS_LEVEL:.1f}); "
        f"largest $|z|$ {max(abs(r['z']) for r in extra):.2f}; "
        f"smallest KS p {_num(min(tests.values()), 4)}.",
        _table(["N", "k", f"FRR at α={PRIMARY_ALPHA}", "z", "KS p"], body),
    )


# --- Proposition 2 -------------------------------------------------------------------------


def _pathwise_cells(rows: list[Row]) -> list[Row]:
    """One row per (n, k, j): the pathwise columns repeat across the levels."""
    return _where(rows, alpha=rows[0]["alpha"])


def _family_line(name: str, rows: list[Row], bonferroni: float) -> list[str]:
    cells = _pathwise_cells(rows)
    violations = sum(r["pathwise_violations"] for r in cells)
    checked = sum(r["pathwise_checked"] for r in cells)
    excesses = [r["pathwise_worst_log_excess"] for r in cells]
    finite = [value for value in excesses if not math.isnan(value)]
    worst = f"{max(finite):.1e}" if finite else "–"
    over = sum(r["z"] > bonferroni for r in rows)
    ratios = []
    for n in FAMILY_COLUMNS:
        primary = _where(rows, n=n, k=PRIMARY_K, j=1, alpha=PRIMARY_ALPHA)
        ratios.append(_num(primary[0]["ratio"], 2) if primary else "–")
    max_z = max(r["z"] for r in rows)
    return [
        name,
        rows[0]["tail"],
        f"{violations}/{checked:,}",
        worst,
        f"{max_z:+.2f}",
        str(over),
        *ratios,
    ]


def _families_section(families: list[Row]) -> str:
    tails = {r["family"]: r["tail"] for r in families}
    names = sorted(tails, key=lambda name: (TAIL_ORDER[tails[name]], name))
    bonferroni = _bonferroni_z(len(families))
    body = [_family_line(name, _where(families, family=name), bonferroni) for name in names]
    small = _where(families, lambda r: r["tail"] != "dfr" and r["n"] <= 51)
    headers = [
        "family",
        "tail",
        "pathwise viol./checked",
        "worst",
        "max z",
        "z > Bonf.",
        *[f"N={n:,}" for n in FAMILY_COLUMNS],
    ]
    return _section(
        "## 2. Proposition 2: every null family, $N$ from $k+1$ to $10^6$",
        "Exact order-statistic sampling, $k\\in\\{10,20,50\\}$, "
        "$j\\in\\{1,\\lfloor k/2\\rfloor,k-1\\}$, four levels. *Pathwise* counts samples that "
        "break $T_j\\le T_j^E$ by more than a relative $10^{-9}$ (for DFR tails the reverse "
        "inequality, on samples whose $(k+1)$-th score lies in the decreasing-hazard region). "
        "*Worst* is the largest log-excess seen; negative means the inequality held with room. "
        "*z > Bonf.* counts rows whose over-firing is significant at family-wise level "
        f"{FAMILYWISE_LEVEL} (one-sided z > {bonferroni:.2f} over {len(families)} rows). "
        f"Last columns: FRR/α at $k={PRIMARY_K}$, $j=1$, $\\alpha={PRIMARY_ALPHA}$.",
        _table(headers, body),
        f"Small memories ($N\\le 51$, exponential and IFR families): {len(small)} rows, "
        f"largest z {max(r['z'] for r in small):+.2f}.",
    )


def _gapped_line(row: Row) -> list[str]:
    if row["conditional_trials"]:
        conditional = f"{_num(row['conditional_rate'])} ({row['conditional_z']:+.2f})"
    else:
        conditional = "no samples"
    return [
        row["tail"],
        str(row["k"]),
        str(row["n"]),
        _num(row["event_probability"]),
        conditional,
        _num(row["rate"]),
        _num(row["bound"]),
    ]


def _gapped_section(gapped: list[Row]) -> str:
    primary = sorted(
        _where(gapped, alpha=PRIMARY_ALPHA), key=lambda r: (r["tail"], r["k"], r["n"])
    )
    sampled = _where(gapped, lambda r: r["conditional_trials"] > 0)
    exact = max(abs(r["conditional_z"]) for r in _where(sampled, tail="exponential"))
    log_concave = max(r["conditional_z"] for r in _where(sampled, tail="halfnormal"))
    headers = [
        "tail",
        "k",
        "N",
        "P(A_0)",
        f"FRR given A_0 (z), α={PRIMARY_ALPHA}",
        "FRR",
        "bound 2(3)",
    ]
    return _section(
        "### The conditional statement 2(2) and the unconditional bound 2(3)",
        "Half the mass in a tail above $u=0$ (exponential: A2; half-normal: A2′), half in a "
        "body $U(-101,-100)$. $A_0$ = the top $k+1$ scores are all in the tail.",
        _table(headers, [_gapped_line(row) for row in primary]),
        f"All levels: exponential tail, largest $|z|$ given $A_0$ = {exact:.2f}; half-normal "
        f"tail, largest z given $A_0$ = {log_concave:+.2f}; rows above the bound by more than "
        f"{Z_LIMIT} standard errors: {sum(_above_bound(r) for r in gapped)}.",
    )


# --- mixtures and clusters -----------------------------------------------------------------


def _mixture_line(rows: list[Row], bonferroni: float) -> list[str]:
    first = rows[0]
    primary = _where(rows, k=PRIMARY_K, alpha=PRIMARY_ALPHA)
    worst = max(primary, key=lambda r: r["ratio"])
    flagged = sorted({r["n"] for r in primary if r["z"] > bonferroni})
    u_star = "IFR everywhere" if first["globally_ifr"] else _num(first["u_star"], 2)
    return [
        f"{first['eps']:g}",
        f"{first['mean']:g}",
        f"{first['sd']:g}",
        u_star,
        f"{worst['ratio']:.2f} (N={worst['n']:,})",
        _num(worst["bound"], 3),
        ", ".join(f"{n:,}" for n in flagged) or "none",
    ]


def _mixtures_section(mixture_rows: list[Row]) -> str:
    keys = sorted({(r["sd"], r["mean"], r["eps"]) for r in mixture_rows})
    bonferroni = _bonferroni_z(len(mixture_rows))
    body = [
        _mixture_line(_where(mixture_rows, sd=sd, mean=mean, eps=eps), bonferroni)
        for sd, mean, eps in keys
    ]
    significant = [r for r in mixture_rows if r["z"] > bonferroni]
    by_k = {
        k: sum(r["k"] == k for r in significant) for k in sorted({r["k"] for r in mixture_rows})
    }
    headers = ["ε", "μ", "s", "u*", "worst FRR/α", "bound there", "N with significant over-firing"]
    return _section(
        "## 3. Where Proposition 2 stops holding: two-component Gaussian mixtures",
        "$(1-\\varepsilon)N(0,1)+\\varepsilon N(\\mu,s^2)$, i.i.d., $N\\in\\{21,\\dots,10^6\\}$. "
        "$u^*$ is the last point where the mixture hazard decreases. Columns: worst FRR/α over "
        "$N$ at $k=20$, $\\alpha=0.05$; the Proposition 2(3) bound at that $N$; the sizes where "
        f"over-firing is significant at family-wise level {FAMILYWISE_LEVEL} (one-sided "
        f"z > {bonferroni:.2f}).",
        _table(headers, body),
        f"Significant over-firing, all $k$ and levels: {len(significant)} of "
        f"{len(mixture_rows)} rows (by k: {by_k}). Rows above the Proposition 2(3) bound by more "
        f"than {Z_LIMIT} standard errors: {sum(_above_bound(r) for r in mixture_rows)}.",
    )


def _cluster_table(clusters: list[Row], n: int) -> str:
    sizes = sorted({r["cluster_size"] for r in clusters})
    means = sorted({r["mean"] for r in clusters})
    body = [
        [
            str(m),
            *[
                _num(
                    _one(clusters, n=n, cluster_size=m, mean=mu, k=PRIMARY_K, alpha=PRIMARY_ALPHA)[
                        "rate"
                    ],
                    3,
                )
                for mu in means
            ],
        ]
        for m in sizes
    ]
    return _table(["m", *[f"μ={mu:g}" for mu in means]], body)


def _clusters_section(clusters: list[Row]) -> str:
    parts = [
        "## 4. Fixed topical clusters (not i.i.d.; no proposition applies)",
        f"Exactly $m$ items from $N(\\mu,1)$, the rest from $N(0,1)$. Firing rate at "
        f"$k={PRIMARY_K}$, $j=1$, $\\alpha={PRIMARY_ALPHA}$.",
    ]
    for n in sorted({r["n"] for r in clusters}):
        parts += [f"N = {n:,}", _cluster_table(clusters, n)]
    return _section(*parts)


# --- laws ----------------------------------------------------------------------------------


def _drift_line(row: Row) -> list[str]:
    interval = f"{_num(row['top_rate'])} [{_num(row['top_ci_low'])}, {_num(row['top_ci_high'])}]"
    return [
        f"{row['multiplier']}×",
        f"{row['n']:,}",
        interval,
        _num(row["top_predicted"]),
        _num(row["top_upper_bound"]),
        f"{row['top_z_vs_prediction']:+.2f}",
        _num(row["margin_rate"]),
        _num(row["gap_rate"]),
    ]


def _drift_section(drift: list[Row]) -> str:
    headers = [
        "N/N0",
        "N",
        "top-score FRR [95% CI]",
        "predicted",
        "upper bound",
        "z vs prediction",
        "margin FRR",
        "gap-test FRR",
    ]
    parts = [
        "## 5. Proposition 3: drift of calibrated thresholds",
        "Gaussian nulls per query; *homogeneous* = one distribution for all queries, "
        "*heterogeneous* = location $N(0,0.5^2)$ and log-scale $U(-0.5,0.5)$ per query. "
        "Thresholds calibrated at $N_0=500$: top score from the exact formula, margin by "
        "simulation. The gap test is not calibrated.",
    ]
    for population in sorted({r["population"] for r in drift}):
        for alpha in sorted({r["alpha"] for r in drift}):
            rows = _where(drift, population=population, alpha=alpha)
            body = [_drift_line(r) for r in sorted(rows, key=lambda r: r["multiplier"])]
            parts += [f"{population}, α = {alpha}", _table(headers, body)]
    worst = max(abs(r["top_z_vs_prediction"]) for r in drift)
    parts.append(
        f"Largest $|z|$ of simulation against the formula: {worst:.2f} "
        f"(criterion $\\le {Z_LIMIT}$: {_verdict(worst <= Z_LIMIT)})."
    )
    return _section(*parts)


def _capacity_table(table: list[Row]) -> str:
    rows = _where(table, alpha=PRIMARY_ALPHA)
    lambdas = sorted({r["lambda"] for r in rows})
    ks = sorted({r["k"] for r in rows})
    body = [
        [f"k={k}", *[_num(_one(rows, k=k, **{"lambda": lam})["pi"], 3) for lam in lambdas]]
        for k in ks
    ]
    body.append(
        [
            "limit e^(−λ/α)",
            *[_num(_one(rows, k=ks[0], **{"lambda": lam})["limit"], 3) for lam in lambdas],
        ]
    )
    body.append(["top-1 e^(−λ)", *[_num(math.exp(-lam), 3) for lam in lambdas]])
    return _table(["", *[f"λ={lam:g}" for lam in lambdas]], body)


def _validation_z(row: Row) -> float:
    variance = row["predicted"] * (1 - row["predicted"]) / row["trials"] + row["predicted_se"] ** 2
    return (row["simulated"] - row["predicted"]) / math.sqrt(variance) if variance > 0 else 0.0


def _validation_line(row: Row) -> list[str]:
    interval = f"{_num(row['simulated'], 3)} [{_num(row['ci_low'], 3)}, {_num(row['ci_high'], 3)}]"
    return [
        row["null"],
        row["method"],
        f"{row['n']:,}",
        str(row["k"]),
        f"{row['lambda']:g}",
        interval,
        _num(row["predicted"], 3),
        f"{_validation_z(row):+.2f}",
    ]


def _capacity_section(table: list[Row], validation: list[Row]) -> str:
    ordered = sorted(
        validation, key=lambda r: (r["null"], r["method"], r["n"], r["k"], r["lambda"])
    )
    worst = max(abs(_validation_z(r)) for r in _where(validation, null="exponential"))
    headers = ["null", "method", "n", "k", "λ", "simulated [95% CI]", "formula", "z"]
    return _section(
        "## 6. Proposition 4: capacity",
        f"$\\pi_{{k,\\alpha}}(\\lambda)$ at $\\alpha={PRIMARY_ALPHA}$ from the one-dimensional "
        f"formula (Monte Carlo standard error at most {max(r['pi_se'] for r in table):.1e}), "
        "with the large-$k$ limit and plain top-1 success.",
        _capacity_table(table),
        "Simulation against the formula. For exponential nulls the formula is the claimed "
        "limit; for Gaussian and cosine nulls it is only an upper reference.",
        _table(headers, [_validation_line(r) for r in ordered]),
        f"Exponential nulls: largest $|z|$ = {worst:.2f} (criterion $\\le {Z_LIMIT}$: "
        f"{_verdict(worst <= Z_LIMIT)}).",
    )


def _header(manifest: dict[str, Any]) -> str:
    git = manifest["git"]
    return _section(
        "# Step 1 results: synthetic study",
        "Generated by `research/abstention/experiments/step1_summary.py` from the tables in "
        "this directory. Do not edit by hand.",
        f"Run `{manifest['label']}` at commit `{git['commit'][:12]}` (uncommitted tracked "
        f"changes: {git['tracked_changes']}), base seed {manifest['base_seed']}, "
        f"{manifest['cells']} cells on {manifest['workers']} workers, "
        f"{manifest['wall_seconds'] / 60:.1f} min. Trials per cell: "
        f"`{json.dumps(manifest['plan'])}`.",
    )


def render_summary(out: Path) -> str:
    """The full ``SUMMARY.md`` text for the run stored in ``out``."""
    manifest = json.loads((out / "manifest.json").read_text())
    prop1 = load(out, "prop1")
    sections = [
        _header(manifest),
        _checkpoint_section(prop1),
        _prop1_extra_section(prop1),
        _families_section(load(out, "families")),
        _gapped_section(load(out, "gapped")),
        _mixtures_section(load(out, "mixtures")),
        _clusters_section(load(out, "clusters")),
        _drift_section(load(out, "drift")),
        _capacity_section(load(out, "capacity_table"), load(out, "capacity_validation")),
    ]
    return "\n\n".join(sections) + "\n"


if __name__ == "__main__":
    target = Path(sys.argv[1])
    (target / "SUMMARY.md").write_text(render_summary(target))
