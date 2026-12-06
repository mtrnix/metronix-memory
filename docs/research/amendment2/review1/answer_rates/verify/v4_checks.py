"""V4: side-by-side of the reviewed JSON outputs (read-only) and the independent runs v1-v3.

Run from the repository root: .venv/bin/python -I .../verify/v4_checks.py
No random numbers.
"""
import json
import math
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
UP = HERE.parent


def mine(name):
    out = {}
    for line in (HERE / name).read_text().splitlines():
        m = re.match(r"\s+(\S+)\s+(-?\d+\.\d+)\s+\(mc se", line)
        if m:
            out[m.group(1)] = float(m.group(2))
    return out


def main():
    val = json.loads((UP / "validate_10x_gpd.json").read_text())["readings"]
    p = {m: json.loads((UP / f"predict_100x_{m}.json").read_text())["readings"] for m in ("gpd", "gpd-0.15", "emp", "exp")}
    r = p["gpd"]["C@49_strict"]
    per_res = r["mc_se"] * math.sqrt(1000) / math.sqrt(10)
    print(f"100x gpd C strict: MC SD per resample {per_res:.4f}, bootstrap SD {r['sd_boot']:.4f}, MC share of variance {(per_res / r['sd_boot'])**2:.3f}")
    iii = ("C@49_strict", "C@49_plain", "mm@49_strict", "mm@49_plain", "mg@49_strict", "mg@49_plain",
           "dm_strict", "dm_plain", "dg_strict", "dg_plain", "iii_top_is_evidence")
    neg = sum(val[k]["diff"] < 0 for k in iii)
    print(f"gpd validation: Category III quantities predicted below observed: {neg} of {len(iii)}")
    for k in iii:
        print(f"  {k:20s} pred-obs {val[k]['diff']:+.4f}  95% [{val[k]['diff_ci95'][0]:+.4f}, {val[k]['diff_ci95'][1]:+.4f}]  validates {val[k]['validates']}")
    print("deployed margin FRR at 100x by tail model:", {m: round(p[m]["dm_frr"]["predicted"], 4) for m in p},
          "gpd 95%:", [round(x, 3) for x in p["gpd"]["dm_frr"]["ci95"]])
    runs = {"v2 val gpd": "v2_val_gpd.log", "v2 val gpd loo": "v2_val_gpd_loo.log", "v3 val eb": "v3_val_eb.log",
            "v3 val common": "v3_val_common.log", "v2 100x gpd": "v2_p100_gpd.log", "v2 100x gpd-0.15": "v2_p100_gpd-0.15.log",
            "v2 100x gpd loo": "v2_p100_gpd_loo.log", "v3 100x eb": "v3_p100_eb.log", "v3 100x common": "v3_p100_common.log"}
    m = {k: mine(v) for k, v in runs.items()}
    keys = (("C_tau", "C@49_tau"), ("C_strict", "C@49_strict"), ("mm_strict", "mm@49_strict"), ("mg_strict", "mg@49_strict"),
            ("dC-mm_strict", "dC-mm@49_strict"), ("dC-mg_strict", "dC-mg@49_strict"), ("dm_frr", "dm_frr"),
            ("dm-C_strict", "dm-C@49_strict"), ("U_frr", "U_frr"))
    print("\nvalidation (N0 -> 10x): observed | reviewed gpd | mine gpd | mine gpd loo | mine EB scale | mine common scale")
    for a, b in keys:
        print(f"  {a:13s} {val[b]['observed']:+.4f} | {val[b]['predicted']:+.4f} | {m['v2 val gpd'][a]:+.4f} | {m['v2 val gpd loo'][a]:+.4f} | "
              f"{m['v3 val eb'][a]:+.4f} | {m['v3 val common'][a]:+.4f}")
    print("\n100x: reviewed gpd | mine gpd | reviewed gpd-0.15 | mine gpd-0.15 | mine gpd loo | mine EB scale | mine common scale")
    for a, b in keys:
        print(f"  {a:13s} {p['gpd'][b]['predicted']:+.4f} | {m['v2 100x gpd'][a]:+.4f} | {p['gpd-0.15'][b]['predicted']:+.4f} | "
              f"{m['v2 100x gpd-0.15'][a]:+.4f} | {m['v2 100x gpd loo'][a]:+.4f} | {m['v3 100x eb'][a]:+.4f} | {m['v3 100x common'][a]:+.4f}")


if __name__ == "__main__":
    main()
