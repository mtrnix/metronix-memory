"""PREDICTION: the 100x readings by simulated growth of the pilot 10x rows (no 100x data).

The method validated in validate_10x.py, with source 10x and target 100x:
- tails fitted on the 10x I-a rows of each question (cutoff c_q = largest 10x s21 of the
  question's five I-a rows; K_q exceedances; n_q = items in those rows);
- each 10x memory (995 I-a, 188 III) gains n_added = 100 * N0 + overshoot - items_10x
  null items (about 90 N0), N0 being the memory's own N0 item count from the pilot rows
  and the overshoot the median of (items_10x - 10 * N0) over the 1,183 memories;
- a III memory keeps its evidence status: strict at 100x needs the 10x top item to be
  evidence and to stay above every added item;
- thresholds refitted on the simulated 100x I-a rows in every draw (C stand-in, matched
  rules); the deployed margin, U and the drift threshold stay at their N0 values.

Intervals: 95% cluster bootstrap over the 199 development questions (the 2,000 resamples
of read_10x.py), refitting the tail model (pooled shape from the per-question profile
likelihoods with the resample's multiplicities; per-question scale at that shape) and
every threshold in each resample, 10 growth draws per resample.

Held-out sampling SD (approximate): the first growth draw of each resample, with the C
stand-in frozen at the point prediction of its 100x threshold and the deployed margin
frozen at its full-development N0 value, SD times sqrt(199/301). Memories of one question
are grown independently here; at 100x they share a median 0.58 of their items, so this
SD is too small for rates driven by question-level pool items.

Seeds: cluster draws ar_common.CLUSTER_SEED; Monte Carlo point draws
SeedSequence([CLUSTER_SEED, 20, model id]); bootstrap draws SeedSequence([CLUSTER_SEED,
21, model id]).

Run from the repository root:
  .venv/bin/python -I docs/research/amendment2/review1/answer_rates/predict_100x.py gpd
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ar_common as A  # noqa: E402
from validate_10x import MODEL_IDS, model_for  # noqa: E402

HERE = Path(__file__).resolve().parent
POINT_DRAWS = 1000
BOOT_DRAWS = 10
BOUND_INVERSION_TAU_100 = 0.8398  # 8.2.11: the maximum N0 top score of the 995 I-a rows


def added_items(mem: A.Memories) -> tuple[np.ndarray, float]:
    overshoot = float(np.median(mem.items_10x - 10 * mem.items_n0))
    return np.rint(100 * mem.items_n0 + overshoot - mem.items_10x).astype(np.int64), overshoot


def simulate(mem: A.Memories, rows_ia: np.ndarray, rows_iii: np.ndarray, n_added: np.ndarray,
             model: A.TailModel, fixed_list: list[A.Fixed], draws: int,
             rng: np.random.Generator) -> tuple[list[list[dict[str, float]]], float, list[float]]:
    """Readings per draw for each Fixed in fixed_list; incomplete fraction; added-above counts."""
    rows = np.concatenate([rows_ia, rows_iii])
    n_ia = rows_ia.size
    out: list[list[dict[str, float]]] = [[] for _ in fixed_list]
    incomplete, above = 0.0, []
    for _ in range(draws):
        grown = A.grow(mem.top_10x[rows], mem.ev_10x[rows], mem.question[rows], n_added[rows], model, rng)
        incomplete += float(grown.incomplete.mean())
        above.append(float(np.median(grown.added_above)))
        ia_top, iii_top, iii_ev = grown.top[:n_ia], grown.top[n_ia:], grown.evidence[n_ia:]
        for i, fixed in enumerate(fixed_list):
            out[i].append(A.readings(ia_top, iii_top, iii_ev, fixed))
    return out, incomplete / draws, above


def main(name: str) -> None:
    start = time.time()
    mid = MODEL_IDS[name]
    mem = A.load_memories()
    ia, iii = mem.ia, mem.iii
    n_added, overshoot = added_items(mem)
    tail = A.tail_data(mem, mem.top_10x, mem.items_10x)
    profile = A.gpd_profile(tail)
    model = model_for(name, tail, profile)
    fixed = A.fixed_from_n0(mem.top_n0[ia])
    point_rng = np.random.default_rng(np.random.SeedSequence([A.CLUSTER_SEED, 20, mid]))
    (samples,), incomplete, above = simulate(mem, ia, iii, n_added, model, [fixed], POINT_DRAWS, point_rng)
    predicted = A.mean_of(samples)
    frozen = A.Fixed(fixed.deployed_margin, fixed.u_tau, fixed.drift_tau,
                     {a: predicted[f"C@{a}_tau"] for a in A.ALLOWANCES})

    ia_groups, iii_groups = mem.groups(ia=True), mem.groups(ia=False)
    draws = A.cluster_draws(len(mem.questions), A.RESAMPLES, A.CLUSTER_SEED)
    boot_rng = np.random.default_rng(np.random.SeedSequence([A.CLUSTER_SEED, 21, mid]))
    boots, held, xis = [], [], []
    for draw in draws:
        weights = np.bincount(draw, minlength=len(mem.questions)).astype(float)
        bmodel = model_for(name, tail, profile, weights)
        xis.append(bmodel.xi)
        bia, biii = A.expand(draw, ia_groups), A.expand(draw, iii_groups)
        bfixed = A.fixed_from_n0(mem.top_n0[bia])
        (refit, frz), _, _ = simulate(mem, bia, biii, n_added, bmodel, [bfixed, frozen], BOOT_DRAWS, boot_rng)
        boots.append(A.mean_of(refit))
        held.append(frz[0])

    result = {}
    for key in predicted:
        values = A.column(boots, key)
        low, high = A.interval(values)
        result[key] = {
            "predicted": predicted[key],
            "mc_se": float(np.std(A.column(samples, key)) / np.sqrt(POINT_DRAWS)),
            "ci95": [low, high],
            "sd_boot": float(np.nanstd(values)),
            "heldout_sd_approx": float(np.nanstd(A.column(held, key)) * A.HELDOUT_SCALE),
        }
    meta = {
        "model": name,
        "xi": model.xi,
        "xi_boot_quartiles": [float(q) for q in np.nanpercentile(xis, [25, 50, 75])],
        "point_draws": POINT_DRAWS,
        "boot_draws_per_resample": BOOT_DRAWS,
        "resamples": A.RESAMPLES,
        "cluster_seed": A.CLUSTER_SEED,
        "point_seed": [A.CLUSTER_SEED, 20, mid],
        "boot_seed": [A.CLUSTER_SEED, 21, mid],
        "overshoot_items": overshoot,
        "n_added_quartiles": [float(q) for q in np.percentile(n_added, [0, 25, 50, 75, 100])],
        "K_q_quartiles": [float(q) for q in np.percentile(tail.count, [0, 25, 50, 75, 100])],
        "rate_median": float(np.median(tail.count / tail.items)),
        "median_added_above_cutoff": float(np.median(above)),
        "incomplete_row_fraction": incomplete,
        "bound_inversion_tau_100": BOUND_INVERSION_TAU_100,
        "deployed_margin_tau_n0": fixed.deployed_margin,
        "runtime_s": time.time() - start,
    }
    out = HERE / f"predict_100x_{name}.json"
    out.write_text(json.dumps({"meta": meta, "readings": result}, indent=1, sort_keys=True) + "\n")
    print(json.dumps(meta, indent=1))
    print(f"{'reading':22s} {'pred 100x':>9s} {'mc se':>7s} {'95% CI (cluster bootstrap)':>27s} {'sd':>7s} {'held-out sd':>11s}")
    for key in A.MAIN_KEYS + A.sens_keys(A.ALLOW_SENS_100X):
        r = result[key]
        print(f"{key:22s} {r['predicted']:9.4f} {r['mc_se']:7.4f}   [{r['ci95'][0]:8.4f},{r['ci95'][1]:8.4f}]        "
              f"{r['sd_boot']:7.4f} {r['heldout_sd_approx']:11.4f}")
    print(f"runtime {time.time() - start:.1f} s")


if __name__ == "__main__":
    main(sys.argv[1])
