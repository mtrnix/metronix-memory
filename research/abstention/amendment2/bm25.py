"""BM25 with frozen statistics, the fourth scorer of the Section 8.2 line.

Fixed in ``docs/research/PROPOSAL.md``, 8.2.8 "Scorers", item 4:

- tokens: NFKC, casefold, ``re.findall(r"\\w+")``, the 33 stop words removed, no stemming;
  document lengths and term frequencies use these tokens;
- score: the sum over the SET of query tokens of
  ``IDF_t * tf (k1 + 1) / (tf + k1 (1 - b + b dl / avgdl))``, ``k1 = 1.2``, ``b = 0.75``;
- frozen statistics [DECISION 6]: df, n and avgdl come once per split from that split's growth
  pool (its distinct texts) and serve every memory and size;
- ``IDF_t = ln(1 + (n_ref - d_t + 0.5) / (d_t + 0.5))`` with ``d_t = df_t n_ref / n`` and
  ``n_ref = 87,631``, so the score scale does not depend on the pool size;
- items with no query term score exactly 0.

With frozen statistics an item's score does not depend on the rest of the memory, so one
index over a pool's texts serves every memory drawn from it.
"""

from __future__ import annotations

import hashlib
import math
import re
import unicodedata
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any

import numpy as np
from numpy.typing import NDArray
from scipy import sparse

from research.abstention.data.memories import dedup

STOP_WORDS: frozenset[str] = frozenset(
    {
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "but",
        "by",
        "for",
        "if",
        "in",
        "into",
        "is",
        "it",
        "no",
        "not",
        "of",
        "on",
        "or",
        "such",
        "that",
        "the",
        "their",
        "then",
        "there",
        "these",
        "they",
        "this",
        "to",
        "was",
        "will",
        "with",
    }
)
N_REF = 87_631
K1 = 1.2
B = 0.75
_WORD = re.compile(r"\w+")


def tokens(text: str) -> tuple[str, ...]:
    """NFKC, casefold, ``\\w+`` words, stop words removed (8.2.8)."""
    folded = unicodedata.normalize("NFKC", text).casefold()
    return tuple(word for word in _WORD.findall(folded) if word not in STOP_WORDS)


def stop_list_sha() -> str:
    """SHA-256 of the sorted stop words joined by newlines, for the manifest."""
    return hashlib.sha256("\n".join(sorted(STOP_WORDS)).encode()).hexdigest()


@dataclass(frozen=True)
class Bm25Stats:
    """Frozen BM25 statistics of one pool: text count, mean token length, document counts."""

    n: int
    avgdl: float
    df: Mapping[str, int]

    def __post_init__(self) -> None:
        if self.n < 1:
            raise ValueError(f"BM25 statistics need at least one text, got n={self.n}")
        if not self.avgdl > 0:
            raise ValueError(f"average document length must be positive, got {self.avgdl}")
        outside = sorted(term for term, count in self.df.items() if not 0 <= count <= self.n)
        if outside:
            raise ValueError(f"document frequency outside [0, {self.n}] for {outside[:5]}")

    @classmethod
    def from_texts(cls, texts: Iterable[str]) -> Bm25Stats:
        """Statistics of the distinct ``texts`` (the split's growth pool, 8.2.8)."""
        documents = [tokens(text) for text in dedup(texts)]
        if not documents:
            raise ValueError("no texts to compute BM25 statistics from")
        df = Counter(term for terms in documents for term in set(terms))
        return cls(
            n=len(documents),
            avgdl=sum(len(terms) for terms in documents) / len(documents),
            df=MappingProxyType(dict(df)),
        )

    def idf(self, term: str) -> float:
        """``ln(1 + (n_ref - d + 0.5) / (d + 0.5))`` with ``d = df * n_ref / n``."""
        d = self.df.get(term, 0) * N_REF / self.n
        return math.log1p((N_REF - d + 0.5) / (d + 0.5))


@dataclass(frozen=True)
class Bm25Index:
    """BM25 weight of every (item, term) of a list of texts, as a CSR matrix.

    ``weights`` has one row per text (in the given order) and one column per vocabulary term
    (sorted), with sorted column indices in every row.
    """

    vocabulary: Mapping[str, int]
    weights: Any

    @classmethod
    def build(cls, texts: Sequence[str], stats: Bm25Stats) -> Bm25Index:
        """Index ``texts`` under the frozen ``stats``."""
        rows = [sorted(Counter(tokens(text)).items()) for text in texts]
        terms = sorted({term for row in rows for term, _ in row})
        vocabulary = {term: column for column, term in enumerate(terms)}
        idf = np.array([stats.idf(term) for term in terms], dtype=np.float64)
        return cls(
            vocabulary=MappingProxyType(vocabulary),
            weights=_weight_matrix(rows, vocabulary, idf, stats.avgdl),
        )

    def score(self, query: str) -> NDArray[np.float64]:
        """Score of every indexed text: the sum over the set of query tokens.

        The sum runs in vocabulary order, so it is the same in every process.
        """
        columns = sorted({self.vocabulary[t] for t in tokens(query) if t in self.vocabulary})
        indicator = np.zeros(len(self.vocabulary), dtype=np.float64)
        indicator[columns] = 1.0
        return np.asarray(self.weights @ indicator, dtype=np.float64)


def _weight_matrix(
    rows: Sequence[Sequence[tuple[str, int]]],
    vocabulary: Mapping[str, int],
    idf: NDArray[np.float64],
    avgdl: float,
) -> Any:
    """CSR matrix of ``IDF_t * tf (k1 + 1) / (tf + k1 (1 - b + b dl / avgdl))``."""
    sizes = np.array([len(row) for row in rows], dtype=np.int64)
    lengths = np.array([sum(count for _, count in row) for row in rows], dtype=np.float64)
    indices = np.array([vocabulary[term] for row in rows for term, _ in row], dtype=np.int64)
    tf = np.array([count for row in rows for _, count in row], dtype=np.float64)
    dl = np.repeat(lengths, sizes)
    data = idf[indices] * tf * (K1 + 1) / (tf + K1 * (1 - B + B * dl / avgdl))
    indptr = np.concatenate([np.zeros(1, dtype=np.int64), np.cumsum(sizes)])
    return sparse.csr_array((data, indices, indptr), shape=(len(rows), len(vocabulary)))
