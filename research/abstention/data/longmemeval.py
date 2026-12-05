"""LongMemEval-S for the Step 2 pilot: the pinned file, the split and the turn texts.

Every rule here is fixed in ``docs/research/PROPOSAL.md``, Section 8.1:

- one memory item per turn, ``f"{role.capitalize()}: {content}"``, whitespace-normalised;
  turns with empty content are dropped;
- development split: within each (question type, abstention flag) stratum, ids ordered by
  the SHA-256 hex digest of ``question_id``, the first ``floor(0.4 n + 0.5)`` taken;
- evidence: turns flagged ``has_answer`` inside an answer session, or every turn of the
  answer sessions when none is flagged.
"""

from __future__ import annotations

import hashlib
import math
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any

RawQuestion = Mapping[str, Any]

DEVELOPMENT_FRACTION = 0.4
ABSTENTION_SUFFIX = "_abs"
VARIANT = "s"
_WHITESPACE = re.compile(r"\s+")


def normalise(text: str) -> str:
    """Strip, then collapse every run of whitespace to one space."""
    return _WHITESPACE.sub(" ", text).strip()


def turn_text(turn: Mapping[str, Any]) -> str | None:
    """The memory-item text of one turn, or ``None`` when its content is empty."""
    content = normalise(str(turn["content"]))
    if not content:
        return None
    return f"{str(turn['role']).capitalize()}: {content}"


def session_texts(session: Iterable[Mapping[str, Any]]) -> tuple[str, ...]:
    return tuple(text for text in map(turn_text, session) if text is not None)


def is_abstention(question_id: str) -> bool:
    return question_id.endswith(ABSTENTION_SUFFIX)


def _answer_sessions(entry: RawQuestion) -> list[Sequence[Mapping[str, Any]]]:
    haystack = dict(zip(entry["haystack_session_ids"], entry["haystack_sessions"], strict=True))
    missing = [sid for sid in entry["answer_session_ids"] if sid not in haystack]
    if missing:
        raise ValueError(f"{entry['question_id']}: answer sessions not in the haystack: {missing}")
    return [haystack[sid] for sid in entry["answer_session_ids"]]


def evidence_texts(entry: RawQuestion) -> frozenset[str]:
    """Texts of the flagged evidence turns, or of whole answer sessions when none is flagged."""
    sessions = _answer_sessions(entry)
    flagged = {
        text
        for session in sessions
        for turn in session
        if turn.get("has_answer") and (text := turn_text(turn)) is not None
    }
    if flagged:
        return frozenset(flagged)
    return frozenset(text for session in sessions for text in session_texts(session))


def _digest(question_id: str) -> str:
    return hashlib.sha256(question_id.encode("utf-8")).hexdigest()


def development_ids(
    raw: Sequence[RawQuestion], fraction: float = DEVELOPMENT_FRACTION
) -> tuple[str, ...]:
    """The development question ids, sorted."""
    strata: dict[tuple[str, bool], list[str]] = {}
    for entry in raw:
        question_id = str(entry["question_id"])
        key = (str(entry["question_type"]), is_abstention(question_id))
        strata[key] = [*strata.get(key, []), question_id]
    chosen = (
        question_id
        for ids in strata.values()
        for question_id in sorted(ids, key=_digest)[: math.floor(fraction * len(ids) + 0.5)]
    )
    return tuple(sorted(chosen))


@dataclass(frozen=True)
class Question:
    question_id: str
    question_type: str
    text: str
    haystack_session_ids: tuple[str, ...]
    answer_session_ids: frozenset[str]
    evidence_texts: frozenset[str]

    @property
    def is_abstention(self) -> bool:
        return is_abstention(self.question_id)


@dataclass(frozen=True)
class Corpus:
    """Questions and the sessions of their haystacks, each session as its item texts."""

    questions: Mapping[str, Question]
    sessions: Mapping[str, tuple[str, ...]]


def _question(entry: RawQuestion) -> Question:
    return Question(
        question_id=str(entry["question_id"]),
        question_type=str(entry["question_type"]),
        text=str(entry["question"]),
        haystack_session_ids=tuple(entry["haystack_session_ids"]),
        answer_session_ids=frozenset(entry["answer_session_ids"]),
        evidence_texts=evidence_texts(entry),
    )


def build_corpus(raw: Sequence[RawQuestion], keep: frozenset[str]) -> Corpus:
    """The questions in ``keep`` and every session of their haystacks."""
    entries = [entry for entry in raw if entry["question_id"] in keep]
    missing = keep - {str(entry["question_id"]) for entry in entries}
    if missing:
        raise ValueError(f"question ids not in the dataset: {sorted(missing)}")
    sessions: dict[str, tuple[str, ...]] = {}
    for entry in entries:
        for session_id, session in zip(
            entry["haystack_session_ids"], entry["haystack_sessions"], strict=True
        ):
            texts = session_texts(session)
            if sessions.setdefault(session_id, texts) != texts:
                raise ValueError(f"session {session_id} has two different contents")
    questions = {str(entry["question_id"]): _question(entry) for entry in entries}
    return Corpus(MappingProxyType(questions), MappingProxyType(sessions))


def load_development() -> tuple[Corpus, tuple[str, ...], dict[str, object]]:
    """Verify and load the pinned file; return the development corpus, ids and identity."""
    from benchmarks.longmemeval.scripts import dataset

    raw = dataset.load_dataset(VARIANT)
    dev = development_ids(raw)
    identity = dataset.dataset_identity(VARIANT, question_count=len(raw))
    return build_corpus(raw, frozenset(dev)), dev, identity
