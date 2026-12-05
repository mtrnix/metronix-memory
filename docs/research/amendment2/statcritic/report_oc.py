import json, glob
for fn in sorted(glob.glob("oc_*.json")):
    d = json.load(open(fn))
    print(f"\n===== world {d['world']} (sb {d['sb']:.3f}, sw {d['sw']:.3f}), held-out pool P={d['P_eval']}, reps {d['reps']}")
    print(" Part 1: population FRR p* at both sizes -> observed FRR on 301x5 (SD, query-cluster SE) and pass rates")
    print("   p*    | sd10   se10   sd100  se100 | th10  th100 th-both | pre10 pre100 pre-both | corr10 corr100 corr-both corr-fail | LB>a any")
    for p, s in d["conditional"].items():
        print(f"   {float(p):.3f} | {s['sd10']:.4f} {s['mean_clusterSE10']:.4f} {s['sd100']:.4f} {s['mean_clusterSE100']:.4f} | "
              f"{s['th10']:.3f} {s['th100']:.3f} {s['th_pass']:.3f}   | {s['pre10']:.3f} {s['pre100']:.3f}  {s['pre_pass']:.3f}    | "
              f"{s['corr10']:.3f}  {s['corr100']:.3f}   {s['corr_confirmed']:.3f}     {s['corr_failed']:.3f}    | {s['lb_gt_alpha_any']:.3f}")
    print(" Part 2: with calibration noise")
    for k, s in d["calibrated"].items():
        pop = f" pop10 {s['pop10'][0]:.4f}±{s['pop10'][1]:.4f} pop100 {s['pop100'][0]:.4f}±{s['pop100'][1]:.4f}" if "pop10" in s else ""
        print(f"   {k:12s} obs10 {s['mean10']:.4f} sd {s['sd10']:.4f} 95% {s['q10']} | obs100 {s['mean100']:.4f} sd {s['sd100']:.4f} 95% {s['q100']} | corr {s['corr']:.2f}{pop}")
        print(f"   {'':12s} theory pass {s['th_pass']:.3f} (10x {s['th10']:.3f}, 100x {s['th100']:.3f}) | prereg pass {s['pre_pass']:.3f} (10x {s['pre10']:.3f}, 100x {s['pre100']:.3f}; of which 'conservative' {s['pre_pass_conservative']:.3f}) | "
              f"correction confirmed {s['corr_confirmed']:.3f} failed {s['corr_failed']:.3f}")
