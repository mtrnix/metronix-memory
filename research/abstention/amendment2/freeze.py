"""The frozen config of Amendment 2 (``docs/research/PROPOSAL.md`` 8.2.10, Freeze).

8.2.10: "The JSON contains: scorer specs and revisions, and the stop-list hash; every
$\\hat\\tau_m$, the deployed margin thresholds and the O-dev thresholds; the freeze-time
predictions and the band limits; the seeds and $B$; *gate review of 2026-12-06:* per scorer,
$t_{\\mathrm{low}}$ and the stored depth $k$ (8.2.3)." and "Only numbers produced by the fixed
procedures may be set on development data, plus logged bug fixes."

- ``seal`` and ``verify_seal``: the config hash of the runner guards ("The config hash
  matches."), over canonical JSON.
- ``check_rerun``: the freeze goes on only after a passed gate rerun and a passed equality
  check (8.2.9, Rerun step 4).
- ``recheck_frozen``, ``recheck_gate``, ``recheck_depth``: every number copied from the rerun
  is recomputed from the hashed development files and must be equal, exactly.
- ``code_digest``, ``draw_digests``, ``heldout_scores_present``: what the runner compares
  with the config before any held-out read (the single held-out run of 8.2.10).
- ``scorer_entry``, ``build_freeze``: the sealed config.

Nothing here reads a file, runs git or scores a text.
"""

from __future__ import annotations

import copy
import hashlib
import json
import re
from collections.abc import Iterable, Mapping
from dataclasses import asdict, dataclass
from fractions import Fraction
from types import MappingProxyType
from typing import Any

import numpy as np
from numpy.typing import NDArray

from research.abstention.amendment2.bm25 import K1, N_REF, STOP_WORDS, B, stop_list_sha
from research.abstention.amendment2.dev_analysis import (
    GAP_J,
    GAP_K,
    SIZES,
    MemoryRows,
    frozen_values,
)
from research.abstention.amendment2.estimator import (
    DEPTH_ALPHA,
    GATE_BAND,
    GATE_SIZES,
    TOP_SCORES,
    Calibration,
    depth_floor,
    gate,
    stored_depth,
)
from research.abstention.amendment2.heldout_pairs import ALPHA_KEYS
from research.abstention.amendment2.heldout_stats import BOOTSTRAP_RESAMPLES, BOOTSTRAP_STREAM
from research.abstention.amendment2.memories import FACTOR
from research.abstention.amendment2.resamples import (
    PROCEDURE_RESAMPLES,
    development_draws,
    procedure_draws,
)
from research.abstention.amendment2.verdicts import (
    DECIDING_SCORER,
    F4_LEVEL,
    FRR_BAND,
    HOLM_FAMILY,
    HUB_SHARE_LIMIT,
    PRIMARY_ALPHA_KEY,
    REPLICATION_SCORERS,
    SCOPE_SCORERS,
    SECONDARY_ALPHA_KEY,
    SECONDARY_FRR_BAND,
)
from research.abstention.data.memories import FOREIGN_PAIRINGS
from research.abstention.embed import EncoderSpec
from research.abstention.experiments.amend2_dev import SCORERS
from research.abstention.experiments.common import BASE_SEED, cell_rng
from research.abstention.experiments.step2_analysis import bootstrap_draws

FREEZE_SCHEMA = "amendment2-frozen/2"
SEAL_KEY = "content_sha256"
SCORER_ORDER: tuple[str, ...] = tuple(SCORERS)
STREAM_KEYS: Mapping[str, str] = MappingProxyType({name: name for name in SCORER_ORDER})
ROLES: Mapping[str, str] = MappingProxyType(
    {
        DECIDING_SCORER: "decides",
        **dict.fromkeys(REPLICATION_SCORERS, "replication"),
        **dict.fromkeys(SCOPE_SCORERS, "scope"),
    }
)
PROCEDURE_STREAM = "amend2-procedure"  # resamples.procedure_draws (8.2.7)
IA_STREAM = "step2-ia"  # data.memories: the foreign haystacks of I-a
GROWTH_STREAM = "step2-tenfold"  # memories.grow: the order of pool sessions
DEVELOPMENT_QUESTIONS = 199  # 8.2.8, "Development: ... (199 ids)"
HELDOUT_QUESTIONS = 301  # 8.2.8, "Held-out: the other 301 ids"
HELDOUT_ANSWERABLE = 282  # 8.2.6, "the 282 held-out Category III memories"
HELDOUT_ABSTENTION = 19  # 8.2.8, held-out II-a
EXPECTED_COUNTS: Mapping[str, int] = MappingProxyType(
    {
        "heldout_questions": HELDOUT_QUESTIONS,
        "ia_rows_per_size": FOREIGN_PAIRINGS * HELDOUT_QUESTIONS,  # 8.2.6, "1,505 rows"
        "iii_memories": HELDOUT_ANSWERABLE,
        "ii_a_memories": HELDOUT_ABSTENTION,
    }
)
CODE_ROOTS = ("research/abstention/", "benchmarks/longmemeval/scripts/", "research/__init__.py")
CODE_EXCLUDED = ("research/abstention/results/", "research/abstention/config/")
HELDOUT_FOLDER_PREFIX = "research/abstention/results/amend2_heldout"
# The only files of an amend2_heldout* folder that are not held-out outputs: a first-step
# stop (both) or a crash during the first step (state.json only); every other file counts.
FIRST_STEP_FILES = ("state.json", "manifest.json")
FIRST_RUN_COMMIT_PREFIX = "122ab8a"  # 8.2.13: the first run, "commit `122ab8a`"
RERUN_FILES = ("readings", "manifest", "compare", "versions")
FILE_HASH_KEYS = (*RERUN_FILES, "first_run_readings")
COMMIT_KEYS = ("amendment", "proofs", "first_run")
DRAW_DIGEST_KEYS = ("bootstrap", "procedure_development", "procedure_heldout")
REGRESSION_KEYS = ("within_tolerance", "max_abs_score_difference", "matched_rows")
STREAM_KEY_SLOT = "<stream key>"
QUOTE_SOURCE = "PROPOSAL.md 8.2.5"
_COMMIT = re.compile(r"[0-9a-f]{40}")
_SHA256 = re.compile(r"[0-9a-f]{64}")
_DECIMAL_BASE = 10

Reading = dict[str, Any]


@dataclass(frozen=True)
class HashedFile:
    """A committed development file the config names: path, SHA-256, row and question count."""

    path: str
    sha256: str
    rows: int
    questions: int


@dataclass(frozen=True)
class QuotedPrediction:
    """A prediction of 8.2.5, copied character for character (line breaks as one space)."""

    rule: str
    size: str
    reading: str
    text: str


def _q(rule: str, size: str, reading: str, text: str) -> QuotedPrediction:
    return QuotedPrediction(rule, size, reading, text)


_STRICT, _PLAIN = "strict answer rate", "plain answer rate"
_ANSWER_RATES = (
    ("C (stand-in)", ("0.138 [0.091, 0.196]", "0.282 [0.221, 0.372]",
                      "0.036 [0.011, 0.073]", "0.131 [0.086, 0.190]")),
    ("Margin, matched", ("0.138 [0.085, 0.190]", "0.207 [0.147, 0.293]",
                         "0.060 [0.028, 0.098]", "0.134 [0.091, 0.185]")),
    ("Gap, matched", ("0.085 [0.047, 0.126]", "0.133 [0.085, 0.184]",
                      "0.050 [0.025, 0.082]", "0.097 [0.067, 0.138]")),
    ("Margin, deployed", ("0.138", "0.207", "0.067", "0.146")),
    ("Gap test, deployed", ("0.032", "0.059", "0.030", "0.050")),
)  # fmt: skip
_RATE_CELLS = (("10x", _STRICT), ("10x", _PLAIN), ("100x", _STRICT), ("100x", _PLAIN))
QUOTED_PREDICTIONS: tuple[QuotedPrediction, ...] = (
    _q("C", "10x", "FRR", "**0.05**; expected 0.051–0.057 [SIM, independent growth]"),
    _q("C", "100x", "FRR", "**0.05**; expected 0.052–0.062 [SIM, independent growth]"),
    _q("U", "10x", "FRR", "0.28–0.33 [SIM]; the homogeneous 0.401 [RSN] is not a bound"),
    _q("U", "100x", "FRR", "0.56–0.71 [SIM]; 0.994 [RSN] is not a bound"),
    _q("O-dev", "10x", "FRR", "about 0.05 [SIM]"),
    _q("O-dev", "100x", "FRR", "about 0.05 [SIM]"),
    _q("O-ho", "every size", "FRR", "at most $75/1505=0.0498$ by construction"),
    _q("Gap test", "N0", "FRR",
       "at most $\\alpha+\\Pr(s_{(k+1)}<u_q)$ under A2′ (Proposition 2); pilot 0.009 [READ]"),
    _q("Gap test", "10x", "FRR", "same bound; pilot 0.012 [READ]"),
    *(
        _q(rule, size, reading, text)
        for rule, texts in _ANSWER_RATES
        for (size, reading), text in zip(_RATE_CELLS, texts, strict=True)
    ),
    _q("Margin, deployed", "10x, 100x", "FRR", "(FRR 0.049; $100\\times$ 0.056 [0.035, 0.080])"),
    _q("Gap test, deployed", "10x, 100x", "FRR", "(FRR 0.012; $100\\times$ 0.017)"),
    _q("Delta_margin", "10x", "strict difference", "$+0.000$ $[-0.053,+0.063]$"),
    _q("Delta_margin", "100x", "strict difference", "$-0.024$ $[-0.056,+0.009]$"),
    _q("Delta_gap", "10x", "strict difference", "$+0.053$ $[+0.006,+0.109]$"),
    _q("Delta_gap", "100x", "strict difference", "$-0.014$ $[-0.046,+0.023]$"),
    _q("Claim B", "10x, 100x", "answer-rate component", "**Predicted: Claim B is not met.**"),
    _q("Margin, deployed", "10x, 100x", "FRR", "Predicted: 0.049 and 0.056"),
    _q("Deployed margin minus C", "10x", "strict difference", "$+0.000$ $[-0.066,+0.053]$"),
    _q("Deployed margin minus C", "100x", "strict difference", "$+0.031$ $[-0.008,+0.063]$"),
)  # fmt: skip


# ------------------------------------------------------------------ canonical JSON, seal


def canonical_json(payload: Mapping[str, Any]) -> bytes:
    """Sorted keys, no whitespace, ASCII, no NaN: the bytes behind the config hash (8.2.10)."""
    text = json.dumps(
        payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False
    )
    return text.encode("ascii")


def content_sha256(payload: Mapping[str, Any]) -> str:
    """SHA-256 of ``canonical_json(payload)``; key order and formatting do not enter it."""
    return hashlib.sha256(canonical_json(payload)).hexdigest()


def seal(payload: Mapping[str, Any]) -> dict[str, Any]:
    """A new config: ``payload`` plus ``content_sha256`` over every other key.

    A value JSON cannot hold exactly (NaN, infinity) raises ``ValueError``.
    """
    if SEAL_KEY in payload:
        raise ValueError(f"the payload is already sealed: it holds {SEAL_KEY}")
    body = copy.deepcopy(dict(payload))
    return {**body, SEAL_KEY: content_sha256(body)}


def verify_seal(config: Mapping[str, Any]) -> None:
    """Raise unless ``content_sha256`` matches every other key: "The config hash matches."."""
    if SEAL_KEY not in config:
        raise ValueError(f"the config holds no {SEAL_KEY}: it was never sealed")
    body = {key: value for key, value in config.items() if key != SEAL_KEY}
    recomputed = content_sha256(body)
    if recomputed != config[SEAL_KEY]:
        raise ValueError(
            f"the config hash does not match its seal: {SEAL_KEY} is {config[SEAL_KEY]!r}, "
            f"the content hashes to {recomputed!r}"
        )


# ------------------------------------------------------------------ small helpers


def required(tree: Mapping[str, Any], *path: str) -> Any:
    """The value at ``path`` of a JSON tree; a missing key raises ``ValueError`` naming it."""
    node: Any = tree
    for depth, key in enumerate(path):
        if not isinstance(node, Mapping) or key not in node:
            raise ValueError(f"missing {'/'.join(path[: depth + 1])}")
        node = node[key]
    return node


def check_commit(value: object, what: str) -> str:
    """``value`` as a full commit hash (40 lower-case hex digits); raises otherwise."""
    if not isinstance(value, str) or not _COMMIT.fullmatch(value):
        raise ValueError(f"{what} is not a full commit hash: {value!r}")
    return value


def _check_sha256(value: object, what: str) -> str:
    if not isinstance(value, str) or not _SHA256.fullmatch(value):
        raise ValueError(f"{what} is not a SHA-256 hex digest: {value!r}")
    return value


def first_difference(left: object, right: object, path: str = "") -> str | None:
    """The first path at which two JSON-like trees differ, or ``None`` when they are equal.

    Leaves must have the same type and compare equal (``1`` differs from ``1.0``, ``True``
    from ``1``); lists and tuples count as one kind. Used for exact recomputation checks.
    """
    if isinstance(left, Mapping) and isinstance(right, Mapping):
        only = sorted(str(key) for key in set(left) ^ set(right))
        if only:
            return f"{path}/{only[0]}: present on one side only"
        for key in sorted(left, key=str):
            found = first_difference(left[key], right[key], f"{path}/{key}")
            if found is not None:
                return found
        return None
    if isinstance(left, list | tuple) and isinstance(right, list | tuple):
        if len(left) != len(right):
            return f"{path or '/'}: {len(left)} entries against {len(right)}"
        for index, (a, b) in enumerate(zip(left, right, strict=True)):
            found = first_difference(a, b, f"{path}/{index}")
            if found is not None:
                return found
        return None
    if type(left) is type(right) and left == right:
        return None
    return f"{path or '/'}: {left!r} against {right!r}"


def exact_text(value: Fraction) -> str:
    """A decimal string when ``value`` terminates, else ``"p/q"``; ``Fraction`` reads it back.

    Band limits and levels are written this way so that they convert to exact fractions
    (8.2.6 compares exactly, as the gate does).
    """
    rest, twos, fives = value.denominator, 0, 0
    while rest % 2 == 0:
        rest, twos = rest // 2, twos + 1
    while rest % 5 == 0:
        rest, fives = rest // 5, fives + 1
    if rest != 1:
        return f"{value.numerator}/{value.denominator}"
    places = max(twos, fives)
    scaled = abs(value.numerator) * _DECIMAL_BASE**places // value.denominator
    whole, fraction = divmod(scaled, _DECIMAL_BASE**places)
    sign = "-" if value < 0 else ""
    return f"{sign}{whole}.{fraction:0{places}d}" if places else f"{sign}{whole}"


def _band_text(band: tuple[Fraction, Fraction]) -> list[str]:
    return [exact_text(band[0]), exact_text(band[1])]


# ------------------------------------------------------------------ recorded constants


def constants_record() -> dict[str, Any]:
    """The code constants the config records; the runner checks each against it (U32)."""
    return {
        "alphas": list(ALPHA_KEYS),
        "deciding_alpha": PRIMARY_ALPHA_KEY,
        "sizes": list(SIZES),
        "factors": {size: FACTOR[size] for size in SIZES},
        "gap_k": GAP_K,
        "gap_j": GAP_J,
        "expected_counts": dict(EXPECTED_COUNTS),
        "holm_family": HOLM_FAMILY,
        "f4_level": exact_text(F4_LEVEL),
        "hub_limit": exact_text(HUB_SHARE_LIMIT),
        "scorer_order": list(SCORER_ORDER),
        "stream_keys": dict(STREAM_KEYS),
        "roles": {name: ROLES[name] for name in SCORER_ORDER},
    }


def bands_record() -> dict[str, Any]:
    """Band limits as exact decimal strings (8.2.6, 8.2.5, 8.2.9)."""
    return {
        "frr_component": {
            PRIMARY_ALPHA_KEY: _band_text(FRR_BAND),
            SECONDARY_ALPHA_KEY: _band_text(SECONDARY_FRR_BAND),
        },
        "u_transfer_n0": _band_text(FRR_BAND),  # 8.2.6, "U at N0 ... against [0.025,0.075]"
        "deployed_margin_sentence": _band_text(FRR_BAND),  # 8.2.5
        "gate": _band_text(GATE_BAND),  # 8.2.9, "[0.020,0.100]"
    }


def seeds_record() -> dict[str, Any]:
    """The seeds and B (8.2.10): every stream is ``cell_rng(*key)`` under ``BASE_SEED``."""
    return {
        "base_seed": BASE_SEED,
        "bootstrap": [BOOTSTRAP_STREAM, STREAM_KEY_SLOT],
        "bootstrap_resamples": BOOTSTRAP_RESAMPLES,
        "procedure": [PROCEDURE_STREAM, STREAM_KEY_SLOT],
        "procedure_resamples": PROCEDURE_RESAMPLES,
        "ia": [IA_STREAM, "<question_id>"],
        "growth": [GROWTH_STREAM, "<category>", "<query_id>", "<haystack_id>"],
    }


# ------------------------------------------------------------------ code, draws, outputs


def _tree_path(line: str) -> str:
    head, tab, path = line.partition("\t")
    if not tab or len(head.split()) != 3 or not path:
        raise ValueError(f"not a git ls-tree line: {line!r}")
    return path


def _is_code(path: str) -> bool:
    return path.startswith(CODE_ROOTS) and not path.startswith(CODE_EXCLUDED)


def code_digest(ls_tree_lines: Iterable[str]) -> str:
    """SHA-256 of the sorted ``git ls-tree -r --full-tree`` entries of the code (U45).

    The code is the package less its results and config, the dataset loader, and
    ``research/__init__.py``, which runs on every ``research`` import: what decides which
    numbers are produced and what is read.
    """
    entries = sorted(
        (path, line)
        for line in ls_tree_lines
        if line.strip()
        for path in (_tree_path(line),)
        if _is_code(path)
    )
    if not entries:
        raise ValueError(f"no code file under {CODE_ROOTS} in the tree listing")
    return hashlib.sha256("\n".join(line for _, line in entries).encode()).hexdigest()


def _draws_sha256(draws: NDArray[np.intp]) -> str:
    return hashlib.sha256(np.ascontiguousarray(draws, dtype="<i8").tobytes()).hexdigest()


def draw_digests(
    stream_key: str, development: int = DEVELOPMENT_QUESTIONS, heldout: int = HELDOUT_QUESTIONS
) -> dict[str, str]:
    """SHA-256 of the little-endian int64 draws of 8.2.7 for one stream key (U44).

    The bootstrap's ``(10,000, heldout)`` draws and both arrays of the procedure draws; seeds
    and counts only, no data.
    """
    bootstrap = bootstrap_draws(
        heldout, BOOTSTRAP_RESAMPLES, cell_rng(BOOTSTRAP_STREAM, stream_key)
    )
    development_side, heldout_side = procedure_draws(stream_key, development, heldout)
    return {
        "bootstrap": _draws_sha256(bootstrap),
        "procedure_development": _draws_sha256(development_side),
        "procedure_heldout": _draws_sha256(heldout_side),
    }


def _is_heldout_output(path: str) -> bool:
    folder, _, name = path.rpartition("/")
    return folder.startswith(HELDOUT_FOLDER_PREFIX) and name not in FIRST_STEP_FILES


def heldout_scores_present(
    disk: Iterable[str], committed: Iterable[str], resumed: str | None = None
) -> list[str]:
    """Held-out outputs: every file in an ``amend2_heldout*`` folder but ``FIRST_STEP_FILES``.

    ``disk`` and ``committed`` are repository paths. Score files, ``memories.csv.gz``, the
    readings and every temporary ``.<name>.tmp`` count: a run that read held-out data past
    the first step leaves one. The files of ``resumed`` (the partial folder of a run being
    resumed) are left out on disk only: once committed, they count. A folder holding only a
    first-step stop (``state.json`` and ``manifest.json``) or a crash during the first step
    (``state.json``) has none (8.2.10: "this is not a read of held-out scores"). 7.2: "The
    run of Section 8.2.10 is the only read of held-out LongMemEval in this study" (U43).
    """
    skipped = None if resumed is None else resumed.rstrip("/") + "/"
    on_disk = {path for path in disk if skipped is None or not path.startswith(skipped)}
    return sorted(path for path in on_disk | set(committed) if _is_heldout_output(path))


# ------------------------------------------------------------------ the rerun


def _gate_problems(readings: Mapping[str, Any]) -> list[str]:
    problems = []
    if required(readings, "gate_passed") is not True:
        problems.append("the rerun's gate_passed is not true")
    if required(readings, "all_memories_built") is not True:
        problems.append("not every development memory was built")
    scorers = required(readings, "scorers")
    if set(scorers) != set(SCORER_ORDER):
        problems.append(f"the rerun read {sorted(scorers)}, not {list(SCORER_ORDER)}")
    for name in SCORER_ORDER:
        if name in scorers and required(scorers, name, "gate", "passed") is not True:
            problems.append(f"{name}: the gate is not passed")
    return problems


def check_rerun(
    readings: Mapping[str, Any], manifest: Mapping[str, Any], compare: Mapping[str, Any]
) -> None:
    """Raise unless the rerun passed its gate and its equality check (8.2.9, Rerun step 4).

    "The gate rule of step 4 above is applied to the rerun as written. The work goes on to
    the freeze only if the gate is passed and the equality check passes." The equality check
    is ``compare["stop"]``, which holds the second stop of step 3 with its precision (U41).
    """
    problems = _gate_problems(readings)
    if required(compare, "must_equal", "differences") != []:
        problems.append("must-equal values differ from the first run")
    if required(compare, "stop") is not False:
        problems.append("the equality check stopped the work")
    if required(manifest, "git", "tracked_changes") is not False:
        problems.append("the rerun ran with tracked changes")
    if problems:
        raise ValueError(
            "no freeze without a passed gate rerun and equality check (8.2.9, Rerun step 4): "
            + "; ".join(problems)
        )


def check_commits(commits: Mapping[str, str]) -> None:
    """The amendment, PROOFS.md and first-run commits; the first run unchanged since ``122ab8a``.

    8.2.9 Rerun step 5: "The first run and its outputs stay committed, unchanged" (U48).
    """
    for key in COMMIT_KEYS:
        check_commit(required(commits, key), f"the {key} commit")
    if not commits["first_run"].startswith(FIRST_RUN_COMMIT_PREFIX):
        raise ValueError(
            f"the first run's folder changed after {FIRST_RUN_COMMIT_PREFIX}: its last commit is "
            f"{commits['first_run']} (8.2.9 Rerun step 5: it stays committed, unchanged)"
        )


# ------------------------------------------------------------------ recomputation checks


def recheck_frozen(cal: Calibration, rows: MemoryRows, frozen: Mapping[str, Any]) -> None:
    """``dev_analysis.frozen_values(cal, rows)`` must equal ``frozen`` exactly (U47).

    C and U at both alphas and every m, the deployed margin, O-dev at every size, the side
    rules (or their ``not_computed`` reason), the F5 predictions and the own-haystack form.
    8.2.10: "Only numbers produced by the fixed procedures may be set on development data".
    """
    difference = first_difference(frozen_values(cal, rows), dict(frozen))
    if difference is not None:
        raise ValueError(
            f"a frozen value differs from its recomputation from the hashed files "
            f"(recomputed against recorded) at {difference}"
        )


def recheck_gate(cal: Calibration, rows: MemoryRows, reading: Mapping[str, Any]) -> None:
    """``estimator.gate`` on the I-a rows at 10x and 100x must reproduce the rerun's gate.

    Every value ``gate`` returns (each direction's fit, taus, rows, fires, FRR and guards; the
    pooled rates; the full fit) must equal the recorded one exactly, and the recomputed gate
    must pass its FRR band and guards. 8.2.5: "Added at the freeze by fixed procedures ...
    the gate's cross-fit values (8.2.9)" (U47).
    """
    recomputed = _passed_gate(cal, rows)
    recorded = {key: required(reading, key) for key in recomputed}
    _same_gate(recomputed, recorded)


def recheck_cross_fit(cal: Calibration, rows: MemoryRows, cross_fit: Mapping[str, Any]) -> None:
    """The config's ``gate_cross_fit`` must equal the gate recomputed from the hashed files.

    The runner's check before the dataset is opened (the author's freeze review of
    2026-12-06): the cross-fit directions and pooled rates, which the config copies.
    """
    _same_gate(_cross_fit(_passed_gate(cal, rows)), dict(cross_fit))


def _passed_gate(cal: Calibration, rows: MemoryRows) -> dict[str, Any]:
    cells = {size: rows.cell("I-a", size) for size in GATE_SIZES}
    recomputed = gate(cal, {size: (rows.query_id[i], rows.top[i, 0]) for size, i in cells.items()})
    if recomputed["frr_in_band"] is not True or recomputed["guards_ok"] is not True:
        raise ValueError("the recomputed gate does not pass (8.2.9, Rerun step 4)")
    return dict(recomputed)


def _same_gate(recomputed: Mapping[str, Any], recorded: Mapping[str, Any]) -> None:
    difference = first_difference(dict(recomputed), dict(recorded))
    if difference is not None:
        raise ValueError(
            "the gate differs from its recomputation (recomputed against recorded) "
            f"at {difference}"
        )


def depth_reading(cal: Calibration, stream_key: str) -> dict[str, Any]:
    """``t_low`` and the stored depth ``k`` of 8.2.3, recomputed from the stored scores.

    ``t_low = depth_floor`` over the full fit, the two folds and the development side of the
    procedure draws (``development_draws(stream_key, |Q|)``, 8.2.7); per pair the count of
    stored scores above it, exact when the last stored score is at or below it; ``k =
    stored_depth(counts)``. 8.2.3: "$k$ is the smallest depth, at least 21, at which every
    calibration row's $k$-th score is at or below $t_{\\mathrm{low}}$." Same keys as
    ``amend2_dev.deepen_pairs`` records.
    """
    t_low = depth_floor(cal, development_draws(stream_key, len(cal.questions)))
    above = np.count_nonzero(cal.top > t_low, axis=1).astype(np.int64)
    return {
        "t_low": t_low,
        "alpha": DEPTH_ALPHA,
        "resamples": PROCEDURE_RESAMPLES,
        "k": stored_depth(above),
        "pairs_needing_more_than_21": int(np.count_nonzero(above >= TOP_SCORES)),
        "largest_count_above_t_low": int(above.max()),
    }


def recheck_depth(cal: Calibration, depth: Mapping[str, Any], stream_key: str) -> None:
    """Raise unless the stored depth record holds for these calibration pairs (8.2.3, 8.2.10).

    The calibration stores ``k`` scores per pair; every pair's last stored score is at or
    below ``t_low``; and ``depth_reading`` equals the record exactly. 8.2.10 runner guards:
    "the smallest $\\hat\\tau_1$ at $\\alpha=0.10$ over the full fit, the two folds and the
    2,000 resamples equals the frozen $t_{\\mathrm{low}}$ exactly, and every calibration
    row's last stored score is at or below it." The runner calls this as guard 5.
    """
    k, t_low = required(depth, "k"), required(depth, "t_low")
    if cal.top.shape[1] != k:
        raise ValueError(f"the calibration stores {cal.top.shape[1]} scores per pair, not k = {k}")
    last = float(cal.top[:, -1].max())
    if not last <= t_low:
        raise ValueError(
            f"a pair's last stored score {last!r} is above t_low {t_low!r}: "
            "its count above t_low is not exact (8.2.3)"
        )
    difference = first_difference(depth_reading(cal, stream_key), dict(depth))
    if difference is not None:
        raise ValueError(
            f"the stored depth differs from its recomputation (recomputed against recorded) "
            f"at {difference}"
        )


# ------------------------------------------------------------------ the config


def _kind(name: str, spec: EncoderSpec | None, bm25: Mapping[str, Any] | None) -> Reading:
    if name not in SCORERS or spec != SCORERS[name]:
        raise ValueError(f"{name!r} with this spec is not a scorer of amend2_dev.SCORERS")
    if spec is not None:
        if bm25 is not None:
            raise ValueError(f"{name} is dense: BM25 statistics do not apply")
        return {"kind": "dense", "spec": asdict(spec), "cache_name": spec.cache_name}
    if bm25 is None:
        raise ValueError("BM25 needs the development statistics of the rerun manifest")
    if required(bm25, "stop_list_sha") != stop_list_sha():
        raise ValueError("the rerun's BM25 stop list differs from the code's stop list")
    return {
        "kind": "bm25",
        "stop_list_sha256": stop_list_sha(),
        "k1": K1,
        "b": B,
        "n_ref": N_REF,
        "stop_words": len(STOP_WORDS),
        "development_statistics": {key: required(bm25, key) for key in ("n", "avgdl")},
    }


def _cross_fit(reading: Mapping[str, Any]) -> Reading:
    directions = [
        {
            "fit_fold": required(d, "fit_fold"),
            "apply_fold": required(d, "apply_fold"),
            "fit_questions": required(d, "fit_questions"),
            "sizes": copy.deepcopy(dict(required(d, "sizes"))),
        }
        for d in required(reading, "directions")
    ]
    return {"directions": directions, "pooled": copy.deepcopy(dict(required(reading, "pooled")))}


def scorer_entry(
    name: str,
    spec: EncoderSpec | None,
    reading: Mapping[str, Any],
    pair_file: HashedFile,
    rows_file: HashedFile,
    bm25_stats: Mapping[str, Any] | None,
) -> dict[str, Any]:
    """One scorer's block: spec or BM25 rule, hashed files, stored depth, frozen values, gate.

    ``reading`` is the rerun's ``readings["scorers"][name]``; its values are copied only after
    the builder has recomputed them (``recheck_frozen``, ``recheck_gate``, ``recheck_depth``).
    """
    recorded = required(reading, "calibration_pairs")
    if (pair_file.rows, pair_file.questions) != (recorded["rows"], recorded["questions"]):
        raise ValueError(
            f"{name}: the pair file holds {pair_file.rows} rows of {pair_file.questions} "
            f"questions; the rerun read {recorded['rows']} of {recorded['questions']}"
        )
    gate_reading = required(reading, "gate")
    return {
        **_kind(name, spec, bm25_stats),
        "calibration_pairs": asdict(pair_file),
        "development_rows": asdict(rows_file),
        "stored_depth": copy.deepcopy(dict(required(reading, "stored_depth"))),
        "frozen": copy.deepcopy(dict(required(reading, "frozen"))),
        "gate_cross_fit": _cross_fit(gate_reading),
        "guards": {
            "full_fit_ok": required(gate_reading, "full_fit", "guards", "ok"),
            "folds_ok": all(required(d, "guards", "ok") for d in gate_reading["directions"]),
            "stored_depth": required(gate_reading, "full_fit", "guards", "stored_depth"),
        },
    }


def _cache_keys(scoring: Mapping[str, Any]) -> dict[str, list[int]]:
    return {
        name: [
            required(scoring, name, "cache_keys_before"),
            required(scoring, name, "cache_keys_after"),
        ]
        for name in SCORER_ORDER
        if SCORERS[name] is not None
    }


def _rerun_record(
    documents: Mapping[str, Mapping[str, Any]], hashes: Mapping[str, str], folder: str
) -> Reading:
    """What the freeze records of the rerun (8.2.9 steps 1-3; U26, U44, U48)."""
    readings, manifest = documents["readings"], documents["manifest"]
    cache_keys = _cache_keys(required(manifest, "scoring"))
    return {
        "folder": folder,
        "code_commit": check_commit(required(manifest, "git", "commit"), "the rerun's commit"),
        "tracked_changes": required(manifest, "git", "tracked_changes"),
        **{f"{name}_sha256": hashes[name] for name in RERUN_FILES},
        "gate_passed": required(readings, "gate_passed"),
        "equality_check_stop": required(documents["compare"], "stop"),
        "cache_keys": cache_keys,
        "embedded_nothing": all(before == after for before, after in cache_keys.values()),
        "regression": {key: required(readings, "regression", key) for key in REGRESSION_KEYS},
        "section3": copy.deepcopy(dict(required(readings, "section3"))),
        "environment": copy.deepcopy(dict(required(manifest, "environment"))),
        "libraries": copy.deepcopy(dict(required(documents["versions"], "libraries"))),
    }


def _predictions(entry: Mapping[str, Any]) -> Reading:
    """8.2.5, "Added at the freeze by fixed procedures": the F5 prediction and the cross-fit."""
    frozen, pooled = entry["frozen"], entry["gate_cross_fit"]["pooled"]
    return {
        "f5_u": copy.deepcopy(frozen["f5_prediction"]),
        "f5_own_haystack": copy.deepcopy(frozen["f5_own_haystack"]),
        "c_cross_fit": {size: required(pooled, size, "frr") for size in GATE_SIZES},
    }


def quoted_record() -> list[dict[str, str]]:
    """The predictions of 8.2.5 as quoted text, never computed with (8.2.13 review; U28)."""
    return [{"source": QUOTE_SOURCE, **asdict(quote)} for quote in QUOTED_PREDICTIONS]


def _checked_inputs(
    entries: Mapping[str, Any],
    digests: Mapping[str, Mapping[str, str]],
    file_hashes: Mapping[str, str],
    code: Mapping[str, str],
) -> None:
    for what, keyed in (("scorer entries", entries), ("draw digests", digests)):
        if set(keyed) != set(SCORER_ORDER):
            raise ValueError(f"{what} for {sorted(keyed)}, not {list(SCORER_ORDER)}")
    for name in SCORER_ORDER:
        if set(digests[name]) != set(DRAW_DIGEST_KEYS):
            raise ValueError(f"{name}: draw digests must be exactly {DRAW_DIGEST_KEYS}")
        for key in DRAW_DIGEST_KEYS:
            _check_sha256(digests[name][key], f"{name} {key} digest")
    for key in FILE_HASH_KEYS:
        _check_sha256(required(file_hashes, key), f"the hash of {key}")
    check_commit(required(code, "commit"), "the code commit")
    _check_sha256(required(code, "digest"), "the code digest")


def build_freeze(
    *,
    readings: Mapping[str, Any],
    manifest: Mapping[str, Any],
    versions: Mapping[str, Any],
    compare: Mapping[str, Any],
    entries: Mapping[str, Mapping[str, Any]],
    file_hashes: Mapping[str, str],
    dev_ids: HashedFile,
    commits: Mapping[str, str],
    code: Mapping[str, str],
    digests: Mapping[str, Mapping[str, str]],
    rerun_folder: str,
    first_run_folder: str,
) -> dict[str, Any]:
    """The sealed config of 8.2.10 (design section 2). Pure: no git and no file reads."""
    check_rerun(readings, manifest, compare)
    check_commits(commits)
    _checked_inputs(entries, digests, file_hashes, code)
    documents = {"readings": readings, "manifest": manifest, "compare": compare,
                 "versions": versions}  # fmt: skip
    first_run = {"folder": first_run_folder, "commit": commits["first_run"],
                 "readings_sha256": file_hashes["first_run_readings"]}  # fmt: skip
    return seal(
        {
            "schema": FREEZE_SCHEMA,
            "amendment_commit": commits["amendment"],
            "proofs_commit": commits["proofs"],
            "code": {"commit": code["commit"], "digest": code["digest"]},
            "rerun": _rerun_record(documents, file_hashes, rerun_folder),
            "first_run": first_run,
            "dataset": copy.deepcopy(dict(required(versions, "dataset"))),
            "development_ids": {
                "path": dev_ids.path,
                "count": dev_ids.questions,
                "file_sha256": _check_sha256(dev_ids.sha256, "dev ids"),
            },  # fmt: skip
            "constants": constants_record(),
            "bands": bands_record(),
            "seeds": seeds_record(),
            "draw_digests": {name: dict(digests[name]) for name in SCORER_ORDER},
            "scorers": {name: copy.deepcopy(dict(entries[name])) for name in SCORER_ORDER},
            "predictions": {name: _predictions(entries[name]) for name in SCORER_ORDER},
            "quoted_predictions": quoted_record(),
        }
    )
