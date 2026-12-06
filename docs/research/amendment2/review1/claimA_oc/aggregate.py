"""SIMULATED: aggregate raw_<W>_*.npz into the Claim A operating characteristics, with Monte Carlo SEs.
Compares C's rates with the committed table (synth/est_oc_<W>_120000.json, POOL_U).
Usage (repo root): .venv/bin/python -I docs/research/amendment2/review1/claimA_oc/aggregate.py TAG FILE_GLOB_SUFFIX
  e.g. TAG=main SUFFIX=0_400 reads raw_A_0_400.npz, raw_B_0_400.npz, raw_S_0_400.npz.
"""
import glob
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import claimA_core as K  # noqa: E402

TAG, SUFFIXES = sys.argv[1], sys.argv[2].split(",")


def load(world):
    parts = [np.load(os.path.join(HERE, f"raw_{world}_{s}.npz")) for s in SUFFIXES]
    keys = [k for k in parts[0].files if k != "meta"]
    data = {k: np.concatenate([p[k] for p in parts]) for k in keys}
    assert np.unique(data["draw"]).size == data["draw"].size, "duplicate draws"
    return data, [p["meta"].tolist() for p in parts]


def prop(x):
    x = np.asarray(x, bool); p = float(x.mean()); return [p, float(np.sqrt(p * (1 - p) / x.size))]


def mean_sd(x):
    x = np.asarray(x, float); return [float(x.mean()), float(x.std(ddof=1)), float(x.std(ddof=1) / np.sqrt(x.size))]


summary = {"tag": TAG, "files": SUFFIXES, "alpha": K.ALPHA, "band": [K.BAND_LO, K.BAND_HI], "worlds": {}}
for world in ("A", "B", "S"):
    d, meta = load(world)
    n = d["draw"].size
    o10, o100 = d["C_obs10"], d["C_obs100"]
    inband = (o10 >= K.BAND_LO) & (o10 <= K.BAND_HI) & (o100 >= K.BAND_LO) & (o100 <= K.BAND_HI)
    failed = (o10 > K.BAND_HI) | (o100 > K.BAND_HI)
    notmet = ((o10 < K.BAND_LO) | (o100 < K.BAND_LO)) & ~failed
    fails = np.stack([d[f"F5_fail{m}"] for m in K.SIZES_U], axis=1)
    f5 = fails.sum(axis=1) >= 2
    guard_any = np.stack([d[f"guard_rows_{t}"] > 0 for t in ("tau1", "tau10", "tau100", "tau1_a10")], axis=1)
    ref = json.load(open(os.path.join(K.AM2, "synth", f"est_oc_{world}_120000.json")))["methods"]["POOL_U"]
    w = {
        "n_draws": int(n), "meta": meta,
        "C_met": prop(inband), "C_failed": prop(failed), "C_not_met": prop(notmet),
        "C_obs10": mean_sd(o10), "C_obs100": mean_sd(o100),
        "C_pop10": mean_sd(d["C_pop10"]), "C_pop100": mean_sd(d["C_pop100"]),
        "U_law_fails": {str(m): prop(d[f"F5_fail{m}"]) for m in K.SIZES_U},
        "U_law_fails_low_side": {str(m): prop(d[f"F5_hi{m}"] < 0) for m in K.SIZES_U},
        "U_law_fails_high_side": {str(m): prop(d[f"F5_lo{m}"] > 0) for m in K.SIZES_U},
        "U_fail_count_dist": {str(k): float(np.mean(fails.sum(1) == k)) for k in range(5)},
        "F5_holds": prop(f5), "F5_not_holds": prop(~f5),
        "ClaimA_met": prop(inband & ~f5),
        "ClaimA_C_met_and_F5": prop(inband & f5),
        "U_pred": {str(m): mean_sd(d[f"U_pred{m}"]) for m in K.SIZES_U},
        "U_obs": {str(m): mean_sd(d[f"U_obs{m}"]) for m in (1,) + K.SIZES_U},
        "U_pop": {str(m): mean_sd(d[f"U_pop{m}"]) for m in (1,) + K.SIZES_U},
        "U_pred_minus_pop": {str(m): mean_sd(d[f"U_pred{m}"] - d[f"U_pop{m}"]) for m in K.SIZES_U},
        "U_obs_minus_pred": {str(m): mean_sd(d[f"U_obs{m}"] - d[f"U_pred{m}"]) for m in K.SIZES_U},
        "U_ci_width": {str(m): mean_sd(d[f"F5_hi{m}"] - d[f"F5_lo{m}"]) for m in K.SIZES_U},
        "guard_fail_any_threshold": prop(guard_any.any(1)),
        "guard_fail": {t: prop(guard_any[:, i]) for i, t in enumerate(("tau1", "tau10", "tau100", "tau1_a10"))},
        "guard_rows_mean": {t: float(d[f"guard_rows_{t}"].mean()) for t in ("tau1", "tau10", "tau100", "tau1_a10")},
        "ClaimA_met_and_guard_holds": prop(inband & ~f5 & ~guard_any.any(1)),
        "heldout_memories_past_L": int(d["trunc"].sum()),
        "committed_POOL_U": {"met": ref["band_025_075"], "failed": ref["fail_gt_075"], "below_any": ref["below_025_any"],
                              "obs10": ref["obs10"][0], "obs100": ref["obs100"][0],
                              "pop10": ref["pop10"][0], "pop100": ref["pop100"][0], "reps": 400},
    }
    for key, rkey in (("C_met", "band_025_075"), ("C_failed", "fail_gt_075")):
        p0 = ref[rkey]; se = np.sqrt(w[key][1] ** 2 + p0 * (1 - p0) / 400)
        w[f"z_vs_committed_{key}"] = float((w[key][0] - p0) / se)
    summary["worlds"][world] = w

out = os.path.join(HERE, f"claimA_oc_{TAG}.json")
json.dump(summary, open(out, "w"), indent=1)


def f(x, k=4):
    return f"{x[0]:.{k}f} ({x[1] if len(x) == 2 else x[2]:.{k}f})"


print(f"Claim A operating characteristics [SIM], tag {TAG}, files {SUFFIXES}; entries: estimate (Monte Carlo SE)")
for world, w in summary["worlds"].items():
    c = w["committed_POOL_U"]
    print(f"\n=== world {world}: {w['n_draws']} draws; B {w['meta'][0][3]}; base seed {w['meta'][0][4]}")
    print(f" C FRR component: met {f(w['C_met'])}  failed {f(w['C_failed'])}  not met {f(w['C_not_met'])}")
    print(f"   committed (est_oc POOL_U, 400 draws): met {c['met']:.4f} failed {c['failed']:.4f}; "
          f"z = {w['z_vs_committed_C_met']:+.2f} / {w['z_vs_committed_C_failed']:+.2f}")
    print(f" C observed FRR 10x mean {w['C_obs10'][0]:.4f} SD {w['C_obs10'][1]:.4f}; 100x mean {w['C_obs100'][0]:.4f} "
          f"SD {w['C_obs100'][1]:.4f}")
    print(f" C population FRR 10x mean {w['C_pop10'][0]:.4f} SD {w['C_pop10'][1]:.4f}; 100x mean {w['C_pop100'][0]:.4f} "
          f"SD {w['C_pop100'][1]:.4f}   (committed {c['pop10']:.4f} / {c['pop100']:.4f})")
    print(" U by size:   pred mean | obs mean | pop mean | pred-pop | obs-pred (SD) | CI width | P(law fails) "
          "[low side, high side]")
    for m in K.SIZES_U:
        s = str(m)
        print(f"   {m:3d}x      {w['U_pred'][s][0]:.4f} | {w['U_obs'][s][0]:.4f} | {w['U_pop'][s][0]:.4f} | "
              f"{w['U_pred_minus_pop'][s][0]:+.4f} | {w['U_obs_minus_pred'][s][0]:+.4f} ({w['U_obs_minus_pred'][s][1]:.4f}) | "
              f"{w['U_ci_width'][s][0]:.4f} | {f(w['U_law_fails'][s], 4)} [{w['U_law_fails_low_side'][s][0]:.4f}, "
              f"{w['U_law_fails_high_side'][s][0]:.4f}]")
    print(f"   U at N0: obs {w['U_obs']['1'][0]:.4f}, pop {w['U_pop']['1'][0]:.4f}")
    print(f" sizes failed (0..4): {w['U_fail_count_dist']}")
    print(f" F5 holds {f(w['F5_holds'])}; F5 does not hold {f(w['F5_not_holds'])}")
    print(f" CLAIM A met (C met AND F5 not holding) {f(w['ClaimA_met'])}; C met AND F5 holds {f(w['ClaimA_C_met_and_F5'])}")
    print(f" 8.2.3 guard (some row has z21 > t): any threshold {f(w['guard_fail_any_threshold'])}; per threshold "
          + ", ".join(f"{t} {v[0]:.4f}" for t, v in w["guard_fail"].items())
          + "; mean rows " + ", ".join(f"{t} {v:.1f}" for t, v in w["guard_rows_mean"].items()))
    print(f" Claim A met and guard holds {f(w['ClaimA_met_and_guard_holds'])}; held-out memories past L {w['heldout_memories_past_L']}")
print(f"\nwrote {os.path.relpath(out)}")
