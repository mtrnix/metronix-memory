"""The memories of the Step 2 pilot (``docs/research/PROPOSAL.md``, Section 8.1).

- I-a: each development question against 5 foreign development haystacks that hold none
  of its answer sessions and no turn equal to one of its evidence texts.
- I-b: each answerable question against its own haystack, answer sessions and any turn
  equal to an evidence text removed. ``N0`` only.
- III: each answerable question against its own haystack.
- ``10x``: whole sessions added in seeded random order from the development pool until the
  deduplicated memory holds at least ten times its ``N0`` item count.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType

from research.abstention.data.longmemeval import Corpus, Question
from research.abstention.experiments.common import cell_rng

FOREIGN_PAIRINGS = 5
GROWTH = 10
EMPTY: frozenset[str] = frozenset()


def dedup(texts: Iterable[str]) -> tuple[str, ...]:
    """Unique texts in order of first occurrence."""
    return tuple(dict.fromkeys(texts))


@dataclass(frozen=True)
class CorpusIndex:
    """Lookups computed once per corpus."""

    corpus: Corpus
    session_ids: tuple[str, ...]
    haystack_sessions: Mapping[str, frozenset[str]]
    haystack_texts: Mapping[str, frozenset[str]]
    sessions_with_text: Mapping[str, frozenset[str]]

    @classmethod
    def build(cls, corpus: Corpus) -> CorpusIndex:
        owners: dict[str, set[str]] = {}
        for session_id, session in corpus.sessions.items():
            for text in session:
                owners.setdefault(text, set()).add(session_id)
        haystacks = {qid: frozenset(q.haystack_session_ids) for qid, q in corpus.questions.items()}
        texts = {
            qid: frozenset(t for sid in sessions for t in corpus.sessions[sid])
            for qid, sessions in haystacks.items()
        }
        return cls(
            corpus=corpus,
            session_ids=tuple(sorted(corpus.sessions)),
            haystack_sessions=MappingProxyType(haystacks),
            haystack_texts=MappingProxyType(texts),
            sessions_with_text=MappingProxyType({t: frozenset(s) for t, s in owners.items()}),
        )

    def evidence_sessions(self, question: Question) -> frozenset[str]:
        """Every session holding one of the question's evidence texts."""
        empty: frozenset[str] = frozenset()
        return empty.union(
            *(self.sessions_with_text.get(t, empty) for t in question.evidence_texts)
        )


def haystack(
    corpus: Corpus,
    question_id: str,
    drop_sessions: frozenset[str] = EMPTY,
    drop_texts: frozenset[str] = EMPTY,
) -> tuple[str, ...]:
    """The deduplicated items of a question's haystack, less what is dropped."""
    question = corpus.questions[question_id]
    return dedup(
        text
        for session_id in question.haystack_session_ids
        if session_id not in drop_sessions
        for text in corpus.sessions[session_id]
        if text not in drop_texts
    )


def _is_foreign(index: CorpusIndex, query: Question, target_id: str) -> bool:
    return (
        target_id != query.question_id
        and not query.answer_session_ids & index.haystack_sessions[target_id]
        and not query.evidence_texts & index.haystack_texts[target_id]
    )


def foreign_haystacks(
    index: CorpusIndex, query_id: str, candidates: Sequence[str], count: int = FOREIGN_PAIRINGS
) -> tuple[str, ...]:
    """``count`` eligible foreign haystacks, drawn with ``cell_rng("step2-ia", query_id)``."""
    query = index.corpus.questions[query_id]
    eligible = sorted(c for c in candidates if _is_foreign(index, query, c))
    if len(eligible) < count:
        raise ValueError(f"{query_id}: only {len(eligible)} eligible foreign haystacks")
    picks = cell_rng("step2-ia", query_id).choice(len(eligible), size=count, replace=False)
    return tuple(eligible[int(i)] for i in picks)


def tenfold(
    index: CorpusIndex, base: tuple[str, ...], query_id: str, target_id: str, category: str
) -> tuple[str, ...]:
    """``base`` grown with whole pool sessions to at least ``GROWTH * len(base)`` items."""
    corpus = index.corpus
    query = corpus.questions[query_id]
    forbidden = (
        index.haystack_sessions[query_id]
        | index.haystack_sessions[target_id]
        | query.answer_session_ids
        | index.evidence_sessions(query)
    )
    pool = [sid for sid in index.session_ids if sid not in forbidden]
    order = cell_rng("step2-tenfold", category, query_id, target_id).permutation(len(pool))
    target = GROWTH * len(base)
    grown = dict.fromkeys(base)
    for position in order:
        if len(grown) >= target:
            break
        grown.update(dict.fromkeys(corpus.sessions[pool[int(position)]]))
    if len(grown) < target:
        raise ValueError(f"{query_id}/{target_id}: pool too small for {target} items")
    return tuple(grown)


@dataclass(frozen=True)
class MemorySpec:
    category: str
    size: str
    query_id: str
    haystack_id: str
    texts: tuple[str, ...]


def _foreign_memories(
    index: CorpusIndex, query_id: str, dev_ids: Sequence[str], count: int
) -> Iterator[MemorySpec]:
    for target_id in foreign_haystacks(index, query_id, dev_ids, count):
        base = haystack(index.corpus, target_id)
        yield MemorySpec("I-a", "N0", query_id, target_id, base)
        grown = tenfold(index, base, query_id, target_id, "I-a")
        yield MemorySpec("I-a", "10x", query_id, target_id, grown)


def _own_memories(index: CorpusIndex, question: Question) -> Iterator[MemorySpec]:
    qid = question.question_id
    removed = haystack(index.corpus, qid, question.answer_session_ids, question.evidence_texts)
    yield MemorySpec("I-b", "N0", qid, qid, removed)
    own = haystack(index.corpus, qid)
    yield MemorySpec("III", "N0", qid, qid, own)
    yield MemorySpec("III", "10x", qid, qid, tenfold(index, own, qid, qid, "III"))


def iter_memories(
    corpus: Corpus, dev_ids: Sequence[str], count: int = FOREIGN_PAIRINGS
) -> Iterator[MemorySpec]:
    """Every pilot memory, query by query, in the order of ``dev_ids``."""
    index = CorpusIndex.build(corpus)
    for query_id in dev_ids:
        yield from _foreign_memories(index, query_id, dev_ids, count)
        question = corpus.questions[query_id]
        if not question.is_abstention:
            yield from _own_memories(index, question)
