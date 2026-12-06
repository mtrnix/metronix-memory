"""VALIDATION: predict the 10x readings from the N0 rows alone and compare with the pilot.

The identical method used for 100x (ar_common.grow) with source N0 and target 10x:
- tails fitted on the N0 I-a rows of each question (cutoff c_q = largest N0 s21 of the
  question's five I-a rows; K_q exceedances; n_q = items in those rows);
- each N0 memory (995 I-a, 188 III) gains n_added = items_10x - items_N0 null items
  (about 9 N0; the actual pilot count);
- the readings of ar_common.readings are computed on the grown rows of every Monte Carlo
  draw and averaged.

Tail models (argument): gpd (pooled shape by profile likelihood on XI_GRID, per-question
scale), exp (per-question scale), emp (the question's own exceedances, resampled), and
gpd-0.15 (shape fixed at -0.15, the grid point nearest -1/6.68 from the 8.2.12 run;
a sensitivity added after a prototype run of gpd/exp/emp showed that the margin
readings depend on the shape (explore_shape.py reruns both prototypes with a log); it
takes no part in the model choice).

Pre-stated reading of the validation (written before this script was run):
- a quantity validates if the 95% paired cluster-bootstrap interval of
  (predicted - observed) contains 0;
- among gpd, exp and emp the model with the most validated quantities in
  VALIDATION_KEYS is used for 100x, ties broken by the smaller sum of squared z, where
  z = (predicted - observed) / SD of the paired difference; it is "clearly better" if it
  validates at least two more quantities than the next model; if no model is clearly
  better, gpd (the task's default) is used and all models are reported.

Seeds: cluster draws ar_common.CLUSTER_SEED (the same 2,000 resamples as read_10x.py);
Monte Carlo point draws SeedSequence([CLUSTER_SEED, 10, model id]); Monte Carlo draws in
the bootstrap SeedSequence([CLUSTER_SEED, 11, model id]).

Run from the repository root:
  .venv/bin/python -I docs/research/amendment2/review1/answer_rates/validate_10x.py gpd
"""

from __future__ import annotations

import dataclasses
import json
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ar_common as A  # noqa: E402

HERE = Path(__file__).resolve().parent
MODEL_IDS = {"gpd": 1, "exp": 2, "emp": 3, "gpd-0.15": 4}
POINT_DRAWS = 1000
BOOT_DRAWS = 10
FIXED_XI = -0.15
VALIDATION_KEYS = (
    "C@49_tau", "C@49_strict", "C@49_plain", "mm@49_strict", "mm@49_plain",
    "mg@49_strict", "mg@49_plain", "dm_frr", "dm_strict", "dm_plain",
    "dg_frr", "dg_strict", "dg_plain", "U_frr", "drift9_frr", "iii_top_is_evidence",
)


def model_for(name: str, tail: A.TailData, profile: A.GpdProfile,
              weights: np.ndarray | None = None) -> A.TailModel:
    if name == "gpd-0.15":
        j = int(np.argmin(np.abs(profile.xi - FIXED_XI)))
        base = A.fit_model("gpd", tail, profile, weights)
        return dataclasses.replace(base, xi=float(profile.xi[j]), sigma=profile.sigma[:, j])
    return A.fit_model(name, tail, profile, weights)


def simulate(mem: A.Memories, rows_ia: np.ndarray, rows_iii: np.ndarray, model: A.TailModel,
             fixed: A.Fixed, draws: int, rng: np.random.Generator) -> tuple[list[dict[str, float]], float]:
    rows = np.concatenate([rows_ia, rows_iii])
    n_ia = rows_ia.size
    n_added = mem.items_10x[rows] - mem.items_n0[rows]
    out, incomplete = [], 0.0
    for _ in range(draws):
        grown = A.grow(mem.top_n0[rows], mem.ev_n0[rows], mem.question[rows], n_added, model, rng)
        incomplete += float(grown.incomplete.mean())
        out.append(A.readings(grown.top[:n_ia], grown.top[n_ia:], grown.evidence[n_ia:], fixed))
    return out, incomplete / draws


def main(name: str) -> None:
    start = time.time()
    mid = MODEL_IDS[name]
    mem = A.load_memories()
    ia, iii = mem.ia, mem.iii
    tail = A.tail_data(mem, mem.top_n0, mem.items_n0)
    profile = A.gpd_profile(tail)
    model = model_for(name, tail, profile)
    fixed = A.fixed_from_n0(mem.top_n0[ia])
    observed = A.readings(mem.top_10x[ia], mem.top_10x[iii], mem.ev_10x[iii], fixed)
    point_rng = np.random.default_rng(np.random.SeedSequence([A.CLUSTER_SEED, 10, mid]))
    point_samples, incomplete = simulate(mem, ia, iii, model, fixed, POINT_DRAWS, point_rng)
    predicted = A.mean_of(point_samples)

    ia_groups, iii_groups = mem.groups(ia=True), mem.groups(ia=False)
    draws = A.cluster_draws(len(mem.questions), A.RESAMPLES, A.CLUSTER_SEED)
    boot_rng = np.random.default_rng(np.random.SeedSequence([A.CLUSTER_SEED, 11, mid]))
    diffs, preds, xis = [], [], []
    for draw in draws:
        weights = np.bincount(draw, minlength=len(mem.questions)).astype(float)
        bmodel = model_for(name, tail, profile, weights)
        xis.append(bmodel.xi)
        bia, biii = A.expand(draw, ia_groups), A.expand(draw, iii_groups)
        bfixed = A.fixed_from_n0(mem.top_n0[bia])
        bobs = A.readings(mem.top_10x[bia], mem.top_10x[biii], mem.ev_10x[biii], bfixed)
        bpred = A.mean_of(simulate(mem, bia, biii, bmodel, bfixed, BOOT_DRAWS, boot_rng)[0])
        preds.append(bpred)
        diffs.append({k: bpred[k] - bobs[k] for k in bpred})

    result = {}
    for key in observed:
        diff = A.column(diffs, key)
        sd = float(np.nanstd(diff))
        point_diff = predicted[key] - observed[key]
        low, high = A.interval(diff)
        result[key] = {
            "observed": observed[key],
            "predicted": predicted[key],
            "mc_se": float(np.std(A.column(point_samples, key)) / np.sqrt(POINT_DRAWS)),
            "diff": point_diff,
            "diff_ci95": [low, high],
            "diff_sd": sd,
            "z": point_diff / sd if sd > 0 else float("nan"),
            "validates": bool(low <= 0.0 <= high),
            "pred_ci95": list(A.interval(A.column(preds, key))),
        }
    passes = sum(result[k]["validates"] for k in VALIDATION_KEYS)
    sum_z2 = float(sum(result[k]["z"] ** 2 for k in VALIDATION_KEYS))
    meta = {
        "model": name,
        "xi": model.xi,
        "xi_boot_quartiles": [float(q) for q in np.nanpercentile(xis, [25, 50, 75])] if name == "gpd" else None,
        "point_draws": POINT_DRAWS,
        "boot_draws_per_resample": BOOT_DRAWS,
        "resamples": A.RESAMPLES,
        "cluster_seed": A.CLUSTER_SEED,
        "point_seed": [A.CLUSTER_SEED, 10, mid],
        "boot_seed": [A.CLUSTER_SEED, 11, mid],
        "incomplete_row_fraction": incomplete,
        "K_q_quartiles": [float(q) for q in np.percentile(tail.count, [0, 25, 50, 75, 100])],
        "rate_median": float(np.median(tail.count / tail.items)),
        "n_added_median": float(np.median(mem.items_10x - mem.items_n0)),
        "validated": passes,
        "of": len(VALIDATION_KEYS),
        "sum_z2": sum_z2,
        "runtime_s": time.time() - start,
    }
    out = HERE / f"validate_10x_{name}.json"
    out.write_text(json.dumps({"meta": meta, "readings": result}, indent=1, sort_keys=True) + "\n")
    print(json.dumps(meta, indent=1))
    header = f"{'reading':22s} {'obs 10x':>8s} {'pred':>8s} {'mc se':>7s} {'pred-obs':>9s} {'95% CI of diff':>20s} {'z':>6s} ok"
    print(header)
    for key in A.MAIN_KEYS + A.sens_keys(A.ALLOW_SENS_10X):
        r = result[key]
        mark = "*" if key in VALIDATION_KEYS else " "
        print(f"{key:22s} {r['observed']:8.4f} {r['predicted']:8.4f} {r['mc_se']:7.4f} {r['diff']:+9.4f} "
              f"[{r['diff_ci95'][0]:+8.4f},{r['diff_ci95'][1]:+8.4f}] {r['z']:+6.2f} "
              f"{'yes' if r['validates'] else 'NO '}{mark}")
    print(f"validated {passes} of {len(VALIDATION_KEYS)} (*); sum z^2 {sum_z2:.1f}; runtime {time.time() - start:.1f} s")


if __name__ == "__main__":
    main(sys.argv[1])
