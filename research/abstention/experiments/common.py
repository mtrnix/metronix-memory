"""Shared helpers for the research experiments: seeding, rate summaries, result files."""

from __future__ import annotations

import csv
import gzip
import hashlib
import json
import platform
import subprocess
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray
from scipy import stats

BASE_SEED = 20261205
REPO_ROOT = Path(__file__).resolve().parents[3]

Row = Mapping[str, Any]


def cell_rng(*key: object) -> np.random.Generator:
    """A generator whose stream depends only on ``BASE_SEED`` and the cell key."""
    digest = hashlib.sha256(repr(key).encode("utf-8")).digest()
    words = [int.from_bytes(digest[i : i + 4], "little") for i in range(0, 16, 4)]
    return np.random.default_rng(np.random.SeedSequence(BASE_SEED, spawn_key=words))


def clopper_pearson(successes: int, trials: int, level: float = 0.95) -> tuple[float, float]:
    """Exact two-sided binomial confidence interval."""
    tail = (1.0 - level) / 2.0
    lower = (
        0.0 if successes == 0 else float(stats.beta.ppf(tail, successes, trials - successes + 1))
    )
    upper = (
        1.0
        if successes == trials
        else float(stats.beta.ppf(1 - tail, successes + 1, trials - successes))
    )
    return lower, upper


def rate_summary(rejected: NDArray[np.bool_], alpha: float) -> dict[str, float | int]:
    """Rejection rate against a nominal level, with its exact interval and z-score."""
    trials = int(rejected.size)
    successes = int(np.count_nonzero(rejected))
    rate = successes / trials
    standard_error = float(np.sqrt(alpha * (1.0 - alpha) / trials))
    low, high = clopper_pearson(successes, trials)
    return {
        "trials": trials,
        "rejections": successes,
        "rate": rate,
        "ci_low": low,
        "ci_high": high,
        "z": (rate - alpha) / standard_error,
        "ratio": rate / alpha,
    }


def write_csv_gz(path: Path, rows: Sequence[Row]) -> None:
    """Write rows with identical keys as a gzip-compressed CSV."""
    if not rows:
        raise ValueError("no rows to write")
    columns = list(rows[0].keys())
    if any(list(row.keys()) != columns for row in rows):
        raise ValueError("all rows must have the same columns in the same order")
    path.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(path, "wt", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)


def read_csv_gz(path: Path) -> list[dict[str, str]]:
    """Read a gzip-compressed CSV into a list of string dictionaries."""
    with gzip.open(path, "rt", newline="") as handle:
        return list(csv.DictReader(handle))


def write_json(path: Path, payload: Mapping[str, Any]) -> None:
    """Write JSON with sorted keys and a trailing newline."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")


def git_revision() -> dict[str, str | bool]:
    """Current commit and whether tracked files differ from it."""

    def run(*args: str) -> str:
        completed = subprocess.run(
            ["git", *args], cwd=REPO_ROOT, capture_output=True, text=True, check=True
        )
        return completed.stdout.strip()

    return {
        "commit": run("rev-parse", "HEAD"),
        "tracked_changes": bool(run("status", "--porcelain", "--untracked-files=no")),
    }


def environment() -> dict[str, str]:
    """Library and platform versions for a results manifest."""
    import scipy

    return {
        "python": platform.python_version(),
        "numpy": np.__version__,
        "scipy": scipy.__version__,
        "platform": platform.platform(),
        "machine": platform.machine(),
    }
