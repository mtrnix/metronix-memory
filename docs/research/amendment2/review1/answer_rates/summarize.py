"""Tables for the review from the JSON outputs of read_10x.py, validate_10x.py, predict_100x.py.

Computes nothing new: it applies the model-choice rule stated in validate_10x.py and
lays out the numbers. Run from the repository root:
  .venv/bin/python -I docs/research/amendment2/review1/answer_rates/summarize.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from validate_10x import VALIDATION_KEYS  # noqa: E402

CHOICE_SET = ("gpd", "exp", "emp")
ALL_MODELS = ("gpd", "gpd-0.15", "emp", "exp")
RULES = (("C", "C"), ("mm", "matched margin"), ("mg", "matched gap"), ("dm", "deployed margin"),
         ("dg", "deployed gap"))


def load(name: str) -> dict:
    return json.loads((HERE / name).read_text())


def key_for(rule: str, kind: str, allowance: int) -> str:
    return f"{rule}@{allowance}_{kind}" if rule in ("C", "mm", "mg") else f"{rule}_{kind}"


def choose(valid: dict[str, dict]) -> str:
    ranked = sorted(CHOICE_SET, key=lambda m: (-valid[m]["meta"]["validated"], valid[m]["meta"]["sum_z2"]))
    best, second = ranked[0], ranked[1]
    margin = valid[best]["meta"]["validated"] - valid[second]["meta"]["validated"]
    print("Model choice (rule stated in validate_10x.py, among gpd, exp, emp):")
    for m in ALL_MODELS:
        meta = valid[m]["meta"]
        tag = "" if m in CHOICE_SET else "  (post hoc sensitivity, not in the choice)"
        print(f"  {m:9s} xi {meta['xi']!s:6s} validated {meta['validated']:2d} of {meta['of']}, sum z^2 {meta['sum_z2']:7.1f}{tag}")
    clearly = margin >= 2
    chosen = best if clearly else "gpd"
    print(f"  best by the rule: {best}; lead over {second}: {margin} quantities -> clearly better: {clearly}; "
          f"model used for 100x: {chosen}\n")
    return chosen


def prediction_table(read: dict, pred: dict, model: str) -> None:
    r10, r100 = read["readings"], pred["readings"]
    print(f"Prediction table, bge-small, alpha 0.05. 10x = [READ-d] pilot rows; 100x = simulated growth, model {model}.")
    print("  cell: point [95% cluster-bootstrap interval] (held-out SD at 10x; MC error at 100x)")
    for kind in ("strict", "plain", "frr"):
        print(f"  -- {kind}")
        for rule, label in RULES:
            if kind == "frr" and rule == "C":
                label = "C stand-in (by construction)"
            k10, k100 = key_for(rule, kind, 49), key_for(rule, kind, 49)
            a, b = r10[k10], r100[k100]
            print(f"  {label:28s} 10x {a['read']:.3f} [{a['ci95_refit'][0]:.3f}, {a['ci95_refit'][1]:.3f}] (sd {a['heldout_sd']:.3f})"
                  f"   100x {b['predicted']:.3f} [{b['ci95'][0]:.3f}, {b['ci95'][1]:.3f}] (mc {b['mc_se']:.4f}; ho sd~{b['heldout_sd_approx']:.3f})")
    for k in ("C@49_tau", "mm@49_tau", "mg@49_r", "U_frr", "drift9_frr", "iii_top_is_evidence"):
        a, b = r10[k], r100[k]
        print(f"  {k:28s} 10x {a['read']:.4f} [{a['ci95_refit'][0]:.4f}, {a['ci95_refit'][1]:.4f}]   100x {b['predicted']:.4f} [{b['ci95'][0]:.4f}, {b['ci95'][1]:.4f}]")
    print()


def sensitivity(read: dict, pred: dict) -> None:
    print("Sensitivity: C's realised FRR 0.057 at 10x (57 of 995 fires) and 0.062 at 100x (62 of 995)")
    for rule, label in RULES[:3]:
        for kind in ("strict", "plain"):
            a, b = read["readings"][f"{rule}@57_{kind}"], pred["readings"][f"{rule}@62_{kind}"]
            print(f"  {label:15s} {kind:6s} 10x {a['read']:.3f} [{a['ci95_refit'][0]:.3f}, {a['ci95_refit'][1]:.3f}]"
                  f"   100x {b['predicted']:.3f} [{b['ci95'][0]:.3f}, {b['ci95'][1]:.3f}]")
    for d in ("dC-mm", "dC-mg"):
        for kind in ("strict", "plain"):
            a, b = read["readings"][f"{d}@57_{kind}"], pred["readings"][f"{d}@62_{kind}"]
            print(f"  {d:15s} {kind:6s} 10x {a['read']:+.3f} [{a['ci95_refit'][0]:+.3f}, {a['ci95_refit'][1]:+.3f}]"
                  f"   100x {b['predicted']:+.3f} [{b['ci95'][0]:+.3f}, {b['ci95'][1]:+.3f}]")
    print()


def comparisons(read: dict, preds: dict[str, dict]) -> None:
    print("C minus matched baseline (strict decides; plain beside it), and deployed margin minus C:")
    for key in ("dC-mm@49_strict", "dC-mg@49_strict", "dC-mm@49_plain", "dC-mg@49_plain",
                "dm-C@49_strict", "dm-C@49_plain"):
        a = read["readings"][key]
        line = f"  {key:16s} 10x {a['read']:+.3f} [{a['ci95_refit'][0]:+.3f}, {a['ci95_refit'][1]:+.3f}] (ho sd {a['heldout_sd']:.3f}) | 100x"
        for m in ALL_MODELS:
            b = preds[m]["readings"][key]
            line += f"  {m} {b['predicted']:+.3f} [{b['ci95'][0]:+.3f}, {b['ci95'][1]:+.3f}]"
        print(line)
    print()


def model_dependence(preds: dict[str, dict]) -> None:
    print("100x point predictions by tail model (gpd chosen; gpd-0.15 post hoc; emp has tie artefacts; exp failed validation):")
    keys = ("C@49_tau", "C@49_strict", "C@49_plain", "mm@49_strict", "mm@49_plain", "mg@49_strict", "mg@49_plain",
            "dm_frr", "dm_strict", "dm_plain", "dg_frr", "dg_strict", "dg_plain", "U_frr", "iii_top_is_evidence")
    print("  " + f"{'reading':20s}" + "".join(f"{m:>10s}" for m in ALL_MODELS))
    for k in keys:
        print("  " + f"{k:20s}" + "".join(f"{preds[m]['readings'][k]['predicted']:10.4f}" for m in ALL_MODELS))
    print()


def validation_table(valid: dict[str, dict]) -> None:
    print("VALIDATION: N0 rows -> predicted 10x, against the observed 10x pilot rows.")
    print("  cell: predicted (pred - obs) [95% paired cluster-bootstrap interval of pred - obs]; '!' = interval excludes 0")
    print("  " + f"{'reading':20s} {'obs 10x':>8s}" + "".join(f"   {m:>34s}" for m in ALL_MODELS))
    keys = VALIDATION_KEYS + ("dC-mm@49_strict", "dC-mg@49_strict", "dC-mm@49_plain", "dC-mg@49_plain",
                              "dm-C@49_strict", "C@57_strict", "mm@57_strict", "mg@57_strict")
    for k in keys:
        obs = valid["gpd"]["readings"][k]["observed"]
        line = "  " + f"{k:20s} {obs:8.4f}"
        for m in ALL_MODELS:
            r = valid[m]["readings"][k]
            flag = " " if r["validates"] else "!"
            line += f"   {r['predicted']:.4f} ({r['diff']:+.4f}) [{r['diff_ci95'][0]:+.3f},{r['diff_ci95'][1]:+.3f}]{flag}"
        print(line)
    print()


def main() -> None:
    read = load("read_10x.json")
    valid = {m: load(f"validate_10x_{m}.json") for m in ALL_MODELS}
    preds = {m: load(f"predict_100x_{m}.json") for m in ALL_MODELS}
    chosen = choose(valid)
    prediction_table(read, preds[chosen], chosen)
    prediction_table(read, preds["gpd-0.15"], "gpd-0.15 (post hoc sensitivity)")
    sensitivity(read, preds[chosen])
    comparisons(read, preds)
    model_dependence(preds)
    validation_table(valid)
    for m in ALL_MODELS:
        meta = preds[m]["meta"]
        print(f"100x run {m}: xi {meta['xi']} (bootstrap quartiles {meta['xi_boot_quartiles']}), point seed {meta['point_seed']}, "
              f"boot seed {meta['boot_seed']}, runtime {meta['runtime_s']:.0f} s, incomplete rows {meta['incomplete_row_fraction']:.2e}")
    for m in ALL_MODELS:
        meta = valid[m]["meta"]
        print(f"validation run {m}: xi {meta['xi']} (bootstrap quartiles {meta['xi_boot_quartiles']}), point seed {meta['point_seed']}, "
              f"boot seed {meta['boot_seed']}, runtime {meta['runtime_s']:.0f} s, incomplete rows {meta['incomplete_row_fraction']:.2e}")


if __name__ == "__main__":
    main()
