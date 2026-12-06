"""Record of the two prototype runs made before validate_10x.py was written (rerun here).

Prototype 1 (seed 0, 100 draws): N0 -> 10x growth with the gpd, exp and emp tail models.
Prototype 2 (seed 2, 100 draws): gpd with the shape fixed at -0.10, -0.15 and -0.20.
These runs showed that the margin readings depend strongly on the shape, which is why
validate_10x.py carries the gpd-0.15 sensitivity (8.2.12's gamma 6.68 gives -0.15). They
choose nothing.

Run from the repository root:
  .venv/bin/python -I docs/research/amendment2/review1/answer_rates/explore_shape.py
"""

from __future__ import annotations

import dataclasses
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ar_common as A  # noqa: E402

KEYS = ("C@49_tau", "C@49_strict", "C@49_plain", "mm@49_tau", "mm@49_strict", "mm@49_plain",
        "mg@49_strict", "mg@49_plain", "dm_frr", "dm_strict", "dm_plain", "dg_frr", "U_frr",
        "drift9_frr", "iii_top_is_evidence")


def run(mem: A.Memories, model: A.TailModel, fixed: A.Fixed, rng: np.random.Generator) -> dict[str, float]:
    n_added = mem.items_10x - mem.items_n0
    samples = []
    for _ in range(100):
        g = A.grow(mem.top_n0, mem.ev_n0, mem.question, n_added, model, rng)
        samples.append(A.readings(g.top[mem.ia], g.top[mem.iii], g.evidence[mem.iii], fixed))
    return A.mean_of(samples)


def main() -> None:
    mem = A.load_memories()
    fixed = A.fixed_from_n0(mem.top_n0[mem.ia])
    tail = A.tail_data(mem, mem.top_n0, mem.items_n0)
    profile = A.gpd_profile(tail)
    observed = A.readings(mem.top_10x[mem.ia], mem.top_10x[mem.iii], mem.ev_10x[mem.iii], fixed)
    print("observed 10x:", {k: round(observed[k], 4) for k in KEYS})
    rng = np.random.default_rng(0)
    for kind in A.MODELS:
        model = A.fit_model(kind, tail, profile)
        print(f"prototype 1 {kind} (xi {model.xi}):", {k: round(v, 4) for k, v in run(mem, model, fixed, rng).items() if k in KEYS})
    rng = np.random.default_rng(2)
    for xi in (-0.10, -0.15, -0.20):
        j = int(np.argmin(np.abs(profile.xi - xi)))
        model = dataclasses.replace(A.fit_model("gpd", tail, profile), xi=float(profile.xi[j]), sigma=profile.sigma[:, j])
        print(f"prototype 2 xi {xi:+.2f}:", {k: round(v, 4) for k, v in run(mem, model, fixed, rng).items() if k in KEYS})


if __name__ == "__main__":
    main()
