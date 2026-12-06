"""Timing dry run of the held-out analysis path on development rows at real sizes.

Development data only. The 199 development questions are widened to 301 (the held-out count)
by renaming copies of the first 102; held-out pair rows are built from the calibration pairs
to 301 x 300 rows, with each count taken from the stored scores. The numbers are not
readings; only wall-clock time and peak memory are reported. Everything is written under
the output folder given, outside the repository.
"""

import json
import resource
import sys
import time
from pathlib import Path

from research.abstention.amendment2.freeze import SCORER_ORDER
from research.abstention.amendment2.heldout_pairs import pair_thresholds
from research.abstention.amendment2.heldout_stats import guard_resample_uses
from research.abstention.experiments import amend2_freeze
from research.abstention.experiments import amend2_heldout_guards as guards
from research.abstention.experiments.amend2_heldout_analysis import (
    Resamples,
    analyse_folder,
    json_ready,
)
from research.abstention.experiments.common import read_csv_gz, write_csv_gz

HELDOUT, EXTRA = 301, 102
config_path, out = Path(sys.argv[1]), Path(sys.argv[2]).resolve()
if out.is_relative_to(amend2_freeze.REPO_ROOT):
    raise SystemExit("write outside the repository")
out.mkdir(parents=True, exist_ok=True)
config = json.loads(config_path.read_text())
layout = guards.REPOSITORY
marks: dict[str, float] = {}


def mark(what: str, start: float) -> None:
    marks[what] = round(time.time() - start, 1)
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 2**20  # bytes on macOS
    print(f"{what}: {marks[what]} s; peak RSS so far {peak:.0f} MiB", flush=True)


t0 = time.time()
dev = amend2_freeze.read_dev_ids(layout.path(amend2_freeze.DEV_IDS_PATH), 199)
copies = {q: f"{q}_copy" for q in dev[:EXTRA]}
clusters = tuple(sorted([*dev, *copies.values()]))
for name in SCORER_ORDER:
    rows = read_csv_gz(layout.path(f"{amend2_freeze.RERUN_PATH}/rows_{name}.csv.gz"))
    widened = [*rows, *({**r, "query_id": copies[r["query_id"]]} for r in rows if r["query_id"] in copies)]
    write_csv_gz(out / f"rows_{name}.csv.gz", widened)
    taus = pair_thresholds(config["scorers"][name]["frozen"])
    cal = read_csv_gz(layout.path(f"{amend2_freeze.RERUN_PATH}/calibration_pairs_{name}.csv.gz"))
    stored = [c for c in cal[0] if c.startswith("s") and c[1:].isdigit()]
    pairs = []
    for i in range(HELDOUT * (HELDOUT - 1)):
        r = cal[i % len(cal)]
        scores = [float(r[c]) for c in stored]
        pairs.append({
            "query_id": clusters[i % HELDOUT], "s01": r["s01"], "s02": r["s02"],
            "items": r["items"], "memory_sha": r["memory_sha"],
            **{col: str(sum(s > tau for s in scores)) for col, tau in taus.items()},
        })
    write_csv_gz(out / f"heldout_pairs_{name}.csv.gz", pairs)
mark("inputs written (not part of the run)", t0)

t1 = time.time()
calibrations = guards.load_calibrations(config, dev, layout)
guards.guard_depth(config, calibrations)
guards.guard_frozen(config, calibrations, layout)
mark("guard 5 and frozen-number recheck", t1)
t2 = time.time()
keys = {n: str(k) for n, k in config["constants"]["stream_keys"].items()}
sides = guards.development_sides(calibrations, keys, layout)
guard_resample_uses(sides)
mark("development sides (2,000 procedure resamples)", t2)
t3 = time.time()
readings = analyse_folder(out, config, calibrations, sides, clusters, Resamples(10_000, 2_000))
mark("analysis of four scorers (10,000 bootstrap resamples)", t3)
t4 = time.time()
(out / "readings.json").write_text(json.dumps(json_ready(readings)))
mark("readings.json", t4)
mark("total from the guards to readings.json", t1)
