"""A toy held-out run for the runner tests of Amendment 2 (``docs/research/PROPOSAL.md`` 8.2.10).

The development side is the freeze builder's toy rerun (``amend2_freeze_toy``): four
development questions ``d0..d3``, their calibration pairs and the sealed config the builder
writes from them, resealed with the draw digests and resample counts of the toy run. The toy
dataset adds held-out questions; ``development_ids`` recomputes ``d0..d3`` from it, because
each development id shares a question type only with one held-out id of larger digest.

- ``buildable_raw``: 102 answerable and 2 abstention questions, so every memory reaches 100x;
  one filler turn (``HUBITEM``) outscores every frozen threshold, a planted hub item; one
  session is shared with the development question ``d0``.
- ``unbuildable_raw``: 5 answerable and 1 abstention question, a pool far too small for 100x;
  the first question has only 4 eligible foreign haystacks.

Every question and turn carries ``TOYTEXT``, so a test can scan the outputs for text. The
fake encoder gives each item a score drawn from its text's hash (evidence turns high) and
every query nearly one direction. Nothing real is read, loaded or embedded.
"""

from __future__ import annotations

import hashlib
import json
import math
import subprocess
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray

from research.abstention.amendment2 import freeze
from research.abstention.embed import EncoderSpec
from research.abstention.experiments.amend2_freeze import CONFIG_PATH, file_sha256
from research.abstention.experiments.amend2_heldout_analysis import Resamples
from research.abstention.experiments.amend2_heldout_guards import (
    IMPORTED_OUTSIDE_THE_PACKAGE,
    Layout,
)
from research.abstention.experiments.common import write_json
from tests.unit.research.abstention_toy_data import entry, turn
from tests.unit.research.amend2_freeze_toy import (
    HEAD,
    HELDOUT_LOG_KEY,
    LS_TREE,
    QUESTIONS,
    Answer,
    FakeGit,
    ToyScorer,
    write_tree,
)

MARK = "TOYTEXT"
HUB = "HUBITEM"
DEV = QUESTIONS
FREEZE = "e" * 40
DIM = 16
QUERY_TILT = 0.05
ITEM_MEAN, ITEM_SD = 0.55, 0.12
EVIDENCE_MEAN, EVIDENCE_SD = 0.9, 0.03
HUB_SCORE = 0.995
SCORE_LIMIT = 0.999
FILLERS = 11  # 24 items per haystack, 22 for I-b
BUILDABLE_ANSWERABLE, BUILDABLE_ABSTENTION = 102, 2
HUB_INDEX = 50
SMALL_ANSWERABLE = ("u25", "u31", "u67", "u89", "u94")  # digests above every d0..d3 digest
SMALL_ABSTENTION = "u0_abs"
TOY_RESAMPLES = Resamples(bootstrap=40, procedure=6)
OPEN_KEYS = frozenset({"question_id", "question_type"})

Entry = dict[str, Any]


def _digest(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


# ------------------------------------------------------------------ the fake encoder


def _item_score(text: str, rng: np.random.Generator) -> float:
    if HUB in text:
        return HUB_SCORE
    mean, sd = (EVIDENCE_MEAN, EVIDENCE_SD) if "evidence" in text else (ITEM_MEAN, ITEM_SD)
    return float(np.clip(rng.normal(mean, sd), -SCORE_LIMIT, SCORE_LIMIT))


def _vector(text: str) -> NDArray[np.float64]:
    rng = np.random.default_rng(int.from_bytes(hashlib.sha256(text.encode()).digest()[:8]))
    noise = rng.standard_normal(DIM)
    noise = noise / np.linalg.norm(noise)
    if text.endswith("?"):  # a question: nearly the first axis
        return np.concatenate([[math.sqrt(1.0 - QUERY_TILT**2)], QUERY_TILT * noise])
    score = _item_score(text, rng)
    return np.concatenate([[score], math.sqrt(1.0 - score * score) * noise])


def fake_encode(texts: Sequence[str]) -> NDArray[np.float32]:
    """Unit vectors; an item's cosine with any query is about its hash-drawn score."""
    return np.array([_vector(text) for text in texts], dtype=np.float32)


@dataclass
class CountingEncoder:
    """``encode_for`` that records each spec asked for, and fails for ``fail_on``."""

    fail_on: EncoderSpec | None = None
    specs: list[EncoderSpec] = field(default_factory=list)

    def __call__(self, spec: EncoderSpec) -> Any:
        self.specs.append(spec)
        if spec == self.fail_on:
            raise RuntimeError(f"toy crash while embedding with {spec.model}")
        return fake_encode


# ------------------------------------------------------------------ the toy dataset


def _filler(index: int, k: int, hub: bool) -> list[dict[str, Any]]:
    words = f"{MARK} filler x{index} {k}"
    first = f"{words} a" + (f" {HUB}" if hub else "")
    return [turn("user", first), turn("assistant", f"{words} b")]


def _answer(question_id: str, index: int) -> list[dict[str, Any]]:
    if question_id.endswith("_abs"):
        return [turn("user", f"{MARK} abs {question_id} a"), turn("assistant", f"{MARK} abs b")]
    return [
        turn("user", f"{MARK} evidence {question_id}", has_answer=True),
        turn("assistant", f"{MARK} reply y{index}"),
    ]


def _question(
    question_id: str, index: int, question_type: str, extra: Mapping[str, Any] | None = None
) -> Entry:
    sessions = {
        f"a-{question_id}": _answer(question_id, index),
        **{f"f-{question_id}-{k}": _filler(index, k, index == HUB_INDEX and k == 0)
           for k in range(FILLERS)},
        **(extra or {}),
    }  # fmt: skip
    found = entry(question_id, sessions, [f"a-{question_id}"], question_type)
    return {**found, "question": f"What about {question_id} {MARK}?"}


def _development(question_id: str, question_type: str, shared: Mapping[str, Any]) -> Entry:
    sessions = {f"s-{question_id}": [turn("user", f"{MARK} development {question_id}")], **shared}
    found = entry(question_id, sessions, [f"s-{question_id}"], question_type)
    return {**found, "question": f"What about {question_id} {MARK}?"}


def _strata(answerable: Sequence[str]) -> dict[str, str]:
    """A question type per id: each development id shares one with a held-out id of larger
    digest, so ``development_ids`` (first ``floor(0.4 n + 0.5)`` per stratum) picks it."""
    types: dict[str, str] = {}
    free = list(answerable)
    for dev in sorted(DEV, key=_digest, reverse=True):
        partner = next((q for q in free if _digest(q) > _digest(dev)), None)
        if partner is None:
            raise ValueError(f"no held-out id with a digest above {dev}'s")
        free.remove(partner)
        types[dev] = types[partner] = f"stratum-{dev}"
    return types


def _dataset(heldout: Sequence[Entry], types: Mapping[str, str], shared: Entry) -> list[Entry]:
    dev = [_development(d, types[d], shared if d == DEV[0] else {}) for d in DEV]
    return [*dev, *heldout]


def buildable_raw() -> list[Entry]:
    """Development ``d0..d3`` and 104 held-out questions whose memories all reach 100x."""
    answerable = [f"h{n:03d}" for n in range(BUILDABLE_ANSWERABLE)]
    total = BUILDABLE_ANSWERABLE + BUILDABLE_ABSTENTION
    ids = [*answerable, *(f"h{n:03d}_abs" for n in range(BUILDABLE_ANSWERABLE, total))]
    types = _strata(answerable)
    heldout = [_question(q, n, types.get(q, f"solo-{q}")) for n, q in enumerate(ids)]
    shared = {f"f-{ids[0]}-0": _filler(0, 0, False)}  # also in h000's haystack
    return _dataset(heldout, types, shared)


def unbuildable_raw() -> list[Entry]:
    """Development ``d0..d3`` and 6 held-out questions; no memory reaches 100x.

    The second question's haystack holds the first one's answer session, so the first has
    only 4 eligible foreign haystacks.
    """
    ids = [*SMALL_ANSWERABLE, SMALL_ABSTENTION]
    first, second = ids[0], ids[1]
    types = _strata(SMALL_ANSWERABLE)
    extra = {f"a-{first}": _answer(first, 0)}
    heldout = [
        _question(q, n, types.get(q, f"solo-{q}"), extra if q == second else None)
        for n, q in enumerate(ids)
    ]
    return _dataset(heldout, types, {})


def heldout_of(raw: Sequence[Mapping[str, Any]]) -> tuple[str, ...]:
    return tuple(sorted(str(e["question_id"]) for e in raw if e["question_id"] not in DEV))


# ------------------------------------------------------------------ loader, git, repository


@dataclass
class FakeLoader:
    """The dataset loader's two functions; records every ``load_dataset`` call."""

    raw: Sequence[Mapping[str, Any]]
    identity: Mapping[str, object]
    calls: list[str] = field(default_factory=list)

    def load_dataset(self, variant: str) -> list[Mapping[str, Any]]:
        self.calls.append(variant)
        return list(self.raw)

    def dataset_identity(self, variant: str, *, question_count: int) -> dict[str, object]:
        return dict(self.identity)


@dataclass
class FakeBlob:
    """``git cat-file blob <freeze>:<config>``: the given bytes, for that one object only."""

    content: bytes
    calls: list[tuple[str, str]] = field(default_factory=list)

    def __call__(self, commit: str, path: str) -> bytes:
        self.calls.append((commit, path))
        if (commit, path) != (FREEZE, CONFIG_PATH):
            raise subprocess.CalledProcessError(128, ["git", "cat-file", "blob"])
        return self.content


def runner_git(overrides: Mapping[tuple[str, ...], Answer] | None = None) -> FakeGit:
    """A clean repository whose config was last changed by ``FREEZE``, code as frozen."""
    answers: dict[tuple[str, ...], Answer] = {
        ("status", "--porcelain"): "",
        ("status", "--porcelain", "--", *IMPORTED_OUTSIDE_THE_PACKAGE): "",
        ("log", "-1", "--format=%H", "--", CONFIG_PATH): FREEZE,
        ("cat-file", "-e"): "",
        ("merge-base", "--is-ancestor"): "",
        ("ls-tree", "-r", "--full-tree", "HEAD"): LS_TREE,
        HELDOUT_LOG_KEY: "",
        ("rev-parse", "HEAD"): HEAD,
    }
    return FakeGit(answers={**answers, **(overrides or {})})


def failure(*argv: str) -> subprocess.CalledProcessError:
    return subprocess.CalledProcessError(1, ["git", *argv])


def runner_config(
    base: Mapping[str, Any], heldout: int, resamples: Resamples = TOY_RESAMPLES
) -> dict[str, Any]:
    """The builder's toy config with the draw digests and B of a toy run, sealed again."""
    body = {key: value for key, value in base.items() if key != freeze.SEAL_KEY}
    digests = {
        name: freeze.draw_digests(freeze.STREAM_KEYS[name], len(DEV), heldout)
        for name in freeze.SCORER_ORDER
    }
    seeds = {**body["seeds"], "bootstrap_resamples": resamples.bootstrap,
             "procedure_resamples": resamples.procedure}  # fmt: skip
    return freeze.seal({**body, "draw_digests": digests, "seeds": seeds})


def resealed(config: Mapping[str, Any], path: Sequence[str], value: object) -> dict[str, Any]:
    """``config`` with one leaf replaced, sealed again (so only the change is tested)."""
    body = json_copy({key: v for key, v in config.items() if key != freeze.SEAL_KEY})
    node = body
    for key in path[:-1]:
        node = node[key]
    node[path[-1]] = value
    return freeze.seal(body)


def json_copy(tree: Mapping[str, Any]) -> dict[str, Any]:
    copied: dict[str, Any] = json.loads(json.dumps(tree))
    return copied


@dataclass(frozen=True)
class ToyRepo:
    layout: Layout
    config: dict[str, Any]
    config_bytes: bytes


def _rehashed(root: Path, config: Mapping[str, Any]) -> dict[str, Any]:
    """``config`` with this tree's file hashes, sealed again.

    ``write_csv_gz`` stamps the time into each gzip header, so a tree written again holds
    other bytes than the one the builder hashed.
    """
    body = json_copy({key: v for key, v in config.items() if key != freeze.SEAL_KEY})
    for name in freeze.SCORER_ORDER:
        pairs = body["scorers"][name]["calibration_pairs"]
        pairs["sha256"] = file_sha256(root / pairs["path"])
        rows = body["scorers"][name]["development_rows"]
        rows["sha256"] = file_sha256(root / rows["path"])
    body["development_ids"]["file_sha256"] = file_sha256(root / body["development_ids"]["path"])
    return freeze.seal(body)


def write_repo(
    root: Path, toy: Mapping[str, ToyScorer], config: Mapping[str, Any], heldout: int
) -> ToyRepo:
    """The builder's toy tree plus the config, with this tree's file hashes, at its path."""
    write_tree(root, toy)
    path = root / CONFIG_PATH
    write_json(path, _rehashed(root, config))
    layout = Layout(
        root, development_questions=len(DEV), heldout_questions=heldout, resamples=TOY_RESAMPLES
    )
    raw = path.read_bytes()
    return ToyRepo(layout, json.loads(raw), raw)


# ------------------------------------------------------------------ guarded entries


class ReadBeforeCheckError(AssertionError):
    """A held-out entry was read beyond its id and type before the complement check."""


@dataclass
class Gate:
    open: bool = False
    early: list[str] = field(default_factory=list)


class Guarded(Mapping[str, Any]):
    """An entry that refuses every key but ``question_id``/``question_type`` until opened."""

    def __init__(self, found: Mapping[str, Any], gate: Gate) -> None:
        self._entry, self._gate = dict(found), gate

    def __getitem__(self, key: str) -> Any:
        if key not in OPEN_KEYS and not self._gate.open:
            self._gate.early.append(key)
            raise ReadBeforeCheckError(f"{key!r} read before the complement check")
        return self._entry[key]

    def __iter__(self) -> Iterator[str]:
        return iter(self._entry)

    def __len__(self) -> int:
        return len(self._entry)
