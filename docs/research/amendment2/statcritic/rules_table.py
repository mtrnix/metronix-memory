"""Pass rates of candidate FRR rules from raw SIMULATED arrays (raw_*.npz)."""
import numpy as np, glob
RULES = {
 "theory  (both <=0.075)":            lambda a, b: (a <= 0.075) & (b <= 0.075),
 "prereg  (<=0.075 / <=0.090)":       lambda a, b: (a <= 0.075) & (b <= 0.090),
 "correct.[0.025,0.080] both":        lambda a, b: (a >= 0.025) & (a <= 0.080) & (b >= 0.025) & (b <= 0.080),
 "F1/F2 window [0.030,0.075] both":   lambda a, b: (a >= 0.030) & (a <= 0.075) & (b >= 0.030) & (b <= 0.075),
 "[0.025,0.075] both":                lambda a, b: (a >= 0.025) & (a <= 0.075) & (b >= 0.025) & (b <= 0.075),
}
for fn in sorted(glob.glob("raw_*.npz")):
    z = np.load(fn); print(f"\n=== {fn}")
    cases = [("cond p*=0.050", "cond|0.05"), ("cond p*=0.075", "cond|0.075"), ("cond p*=0.090", "cond|0.09"),
             ("cond p*=0.020", "cond|0.02"), ("cond p*=0.025", "cond|0.025"),
             ("cal sidak", "cal|sidak"), ("cal oracle_dev", "cal|oracle_dev"), ("cal bias_0.09", "cal|bias_0.09"), ("cal bias_0.02", "cal|bias_0.02")]
    print(f"  {'case':16s} " + " | ".join(f"{r[:32]:32s}" for r in RULES))
    for lab, key in cases:
        a, b = z[key + "|10"], z[key + "|100"]
        cells = []
        for r, f in RULES.items():
            p = f(a, b).mean(); cells.append(f"{p:.3f} (3 scorers {p**3:.2f}-{p:.2f})")
        print(f"  {lab:16s} " + " | ".join(f"{c:32s}" for c in cells))
    # bias only at 100x: 10x from p*=0.05, 100x from p*=0.09 (same split replications)
    a, b = z["cond|0.05|10"], z["cond|0.09|100"]
    print("  bias only at 100x (10x at 0.05, 100x at 0.09): " + ", ".join(f"{r.split('(')[0].strip()} {f(a, b).mean():.3f}" for r, f in RULES.items()))
