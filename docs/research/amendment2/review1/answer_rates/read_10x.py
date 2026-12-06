"""[READ-d] 10x readings on the pilot rows (bge-small, development, alpha 0.05).

Readings (ar_common.readings): C stand-in (top score, at most 49 of the 995 I-a 10x rows
above), matched margin and matched gap (at most C's fires, same rows), deployed margin
(matched at N0 at 49, carried), deployed gap (p_k <= 0.05); strict and plain rates on the
188 Category III 10x memories; the same at the sensitivity allowances 57 (FRR 0.0573) and
62 (FRR 0.0623).

Intervals: 95% cluster bootstrap over the 199 development question ids, 2,000 resamples,
cluster seed ar_common.CLUSTER_SEED; every threshold refitted in each resample (C stand-in
and matched rules on the resampled 10x I-a rows; deployed margin, U and the drift
threshold on the resampled N0 I-a rows).

Held-out sampling SD (1,505 I-a / 282 III rows): the same resamples with the held-out
design (C stand-in, deployed margin and U frozen at their full-development values; the
matched rules refitted to the resampled C fires), SD times sqrt(199/301).

Run from the repository root:
  .venv/bin/python -I docs/research/amendment2/review1/answer_rates/read_10x.py
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ar_common as A  # noqa: E402

OUT = Path(__file__).resolve().parent / "read_10x.json"


def main() -> None:
    start = time.time()
    mem = A.load_memories()
    ia, iii = mem.ia, mem.iii
    fixed = A.fixed_from_n0(mem.top_n0[ia])
    point = A.readings(mem.top_10x[ia], mem.top_10x[iii], mem.ev_10x[iii], fixed)
    frozen = A.Fixed(fixed.deployed_margin, fixed.u_tau, fixed.drift_tau,
                     {a: point[f"C@{a}_tau"] for a in A.ALLOWANCES})
    ia_groups, iii_groups = mem.groups(ia=True), mem.groups(ia=False)
    draws = A.cluster_draws(len(mem.questions), A.RESAMPLES, A.CLUSTER_SEED)
    refit, held = [], []
    for draw in draws:
        bia, biii = A.expand(draw, ia_groups), A.expand(draw, iii_groups)
        bfixed = A.fixed_from_n0(mem.top_n0[bia])
        refit.append(A.readings(mem.top_10x[bia], mem.top_10x[biii], mem.ev_10x[biii], bfixed))
        held.append(A.readings(mem.top_10x[bia], mem.top_10x[biii], mem.ev_10x[biii], frozen))
    result = {}
    for key in point:
        low, high = A.interval(A.column(refit, key))
        result[key] = {
            "read": point[key],
            "ci95_refit": [low, high],
            "sd_refit": float(np.nanstd(A.column(refit, key))),
            "heldout_sd": float(np.nanstd(A.column(held, key)) * A.HELDOUT_SCALE),
        }
    meta = {
        "rows": str(A.ROWS_PATH.relative_to(A.REPO_ROOT)),
        "cluster_seed": A.CLUSTER_SEED,
        "resamples": A.RESAMPLES,
        "allowances": A.ALLOWANCES,
        "deployed_margin_tau_n0": fixed.deployed_margin,
        "u_tau_n0": fixed.u_tau,
        "drift_tau_n0": fixed.drift_tau,
        "heldout_scale": A.HELDOUT_SCALE,
        "runtime_s": time.time() - start,
        "numpy": np.__version__,
    }
    OUT.write_text(json.dumps({"meta": meta, "readings": result}, indent=1, sort_keys=True) + "\n")
    print(json.dumps(meta, indent=1))
    print(f"{'reading':22s} {'read':>8s}  {'95% CI (refit)':>20s} {'sd':>7s} {'held-out sd':>11s}")
    for key in A.MAIN_KEYS + A.sens_keys(A.ALLOW_SENS_10X):
        r = result[key]
        print(f"{key:22s} {r['read']:8.4f}  [{r['ci95_refit'][0]:8.4f},{r['ci95_refit'][1]:8.4f}] "
              f"{r['sd_refit']:7.4f} {r['heldout_sd']:11.4f}")
    print(f"runtime {time.time() - start:.1f} s")


if __name__ == "__main__":
    main()
