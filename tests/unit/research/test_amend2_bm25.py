"""Tests for the BM25 scorer with frozen statistics (``docs/research/PROPOSAL.md``, 8.2.8)."""

from __future__ import annotations

import hashlib
import math
from collections import Counter
from collections.abc import Sequence

import numpy as np
import pytest

from research.abstention.amendment2.bm25 import (
    K1,
    N_REF,
    STOP_WORDS,
    B,
    Bm25Index,
    Bm25Stats,
    stop_list_sha,
    tokens,
)

PROPOSAL_STOP_WORDS = (
    "a an and are as at be but by for if in into is it no not of on or such that the their "
    "then there these they this to was will with"
)
# The 8.2.8 values, written out rather than imported, so the references below cannot share
# a wrong constant with the module under test.
SPEC_K1 = 1.2
SPEC_B = 0.75
SPEC_N_REF = 87_631

POOL = (
    "I adopted a cat named Luna last spring.",
    "My dog Rex loves the park; the park loves Rex.",
    "We talked about the weather and the cat.",
    "Luna the cat sleeps on the sofa, the cat sleeps a lot.",
    "Is it raining in Paris?",
    "The meeting moved to Tuesday at 10 am.",
    "Paris trip: cat sitter booked, cat food bought, cat toys packed.",
    "",
    "the and of",
)
MEMORY = (
    "Luna the cat sleeps on the sofa, the cat sleeps a lot.",
    "We talked about the weather and the cat.",
    "Nothing relevant here at all.",
    "Paris trip: cat sitter booked, cat food bought, cat toys packed.",
    "The meeting moved to Tuesday at 10 am.",
)


def brute_force_scores(texts: Sequence[str], query: str, stats: Bm25Stats) -> list[float]:
    """The 8.2.8 formula written out per document, one term at a time."""
    scores = []
    for text in texts:
        counts = Counter(tokens(text))
        dl = sum(counts.values())
        total = 0.0
        for term in set(tokens(query)):
            tf = counts[term]
            if tf == 0:
                continue
            d = stats.df.get(term, 0) * SPEC_N_REF / stats.n
            idf = math.log(1 + (SPEC_N_REF - d + 0.5) / (d + 0.5))
            norm = SPEC_K1 * (1 - SPEC_B + SPEC_B * dl / stats.avgdl)
            total += idf * tf * (SPEC_K1 + 1) / (tf + norm)
        scores.append(total)
    return scores


def test_constants_are_the_values_fixed_in_section_8_2_8() -> None:
    assert (K1, B, N_REF) == (1.2, 0.75, 87_631)


def test_a_score_computed_by_hand_with_the_section_8_2_8_constants() -> None:
    # Arrange: n = 3 distinct texts, avgdl = (2 + 4 + 1) / 3, df(cat) = 2, df(dog) = 1.
    pool = ("cat dog", "cat cat bird mouse", "fish")
    stats = Bm25Stats.from_texts(pool)
    avgdl = 7 / 3
    idf_cat = math.log(1 + (87_631 - 2 * 87_631 / 3 + 0.5) / (2 * 87_631 / 3 + 0.5))
    idf_dog = math.log(1 + (87_631 - 87_631 / 3 + 0.5) / (87_631 / 3 + 0.5))
    expected = [
        idf_cat * 1 * 2.2 / (1 + 1.2 * (0.25 + 0.75 * 2 / avgdl))
        + idf_dog * 1 * 2.2 / (1 + 1.2 * (0.25 + 0.75 * 2 / avgdl)),
        idf_cat * 2 * 2.2 / (2 + 1.2 * (0.25 + 0.75 * 4 / avgdl)),
        0.0,
    ]

    # Act
    scores = Bm25Index.build(pool, stats).score("Is the dog a cat?")

    # Assert
    np.testing.assert_allclose(scores, expected, rtol=1e-13, atol=0)


def test_stop_words_are_exactly_the_33_of_section_8_2_8() -> None:
    assert len(STOP_WORDS) == 33
    assert set(STOP_WORDS) == set(PROPOSAL_STOP_WORDS.split())


def test_stop_list_sha_hashes_the_sorted_words_joined_by_newlines() -> None:
    joined = "\n".join(sorted(PROPOSAL_STOP_WORDS.split()))

    assert stop_list_sha() == hashlib.sha256(joined.encode()).hexdigest()


def test_tokens_apply_nfkc_casefold_word_regex_and_stop_words() -> None:
    text = "The CAFÉ's ﬁle, Straße: it is ２nd-rate_ok!"

    assert tokens(text) == ("café", "s", "file", "strasse", "2nd", "rate_ok")


def test_tokens_of_stop_words_only_is_empty() -> None:
    assert tokens("The and OF, it.") == ()


def test_stats_from_texts_count_distinct_texts_and_token_lengths() -> None:
    stats = Bm25Stats.from_texts(["the cat sat", "cat cat dog", "", "the cat sat"])

    assert stats.n == 3
    assert stats.avgdl == pytest.approx((2 + 3 + 0) / 3, abs=1e-15)
    assert dict(stats.df) == {"cat": 2, "sat": 1, "dog": 1}


def test_stats_reject_an_empty_pool_or_a_pool_without_tokens() -> None:
    with pytest.raises(ValueError, match="no texts"):
        Bm25Stats.from_texts([])
    with pytest.raises(ValueError, match="average document length"):
        Bm25Stats.from_texts(["the", "and of"])
    with pytest.raises(ValueError, match="at least one text"):
        Bm25Stats(n=0, avgdl=1.0, df={})


def test_stats_reject_a_document_frequency_outside_zero_to_n() -> None:
    with pytest.raises(ValueError, match="document frequency"):
        Bm25Stats(n=2, avgdl=1.0, df={"cat": 3})


def test_idf_is_the_usual_formula_when_the_pool_has_n_ref_texts() -> None:
    stats = Bm25Stats(n=SPEC_N_REF, avgdl=5.0, df={"cat": 10})

    assert stats.idf("cat") == pytest.approx(
        math.log(1 + (SPEC_N_REF - 10 + 0.5) / 10.5), rel=1e-15
    )


def test_idf_depends_only_on_the_document_share() -> None:
    small = Bm25Stats(n=10, avgdl=5.0, df={"cat": 1})
    large = Bm25Stats(n=1000, avgdl=5.0, df={"cat": 100})

    assert small.idf("cat") == pytest.approx(large.idf("cat"), rel=1e-15)
    assert small.idf("unseen") == pytest.approx(math.log(1 + (SPEC_N_REF + 0.5) / 0.5), rel=1e-15)


@pytest.mark.parametrize(
    "query",
    [
        "Where does the cat Luna sleep?",
        "cat cat cat",
        "What happened in Paris on Tuesday?",
        "Did Rex go to the park?",
        "the and of",
        "",
    ],
)
def test_index_scores_equal_the_brute_force_formula(query: str) -> None:
    stats = Bm25Stats.from_texts(POOL)

    scores = Bm25Index.build(MEMORY, stats).score(query)

    assert scores.dtype == np.float64
    assert scores.shape == (len(MEMORY),)
    np.testing.assert_allclose(
        scores, brute_force_scores(MEMORY, query, stats), rtol=0, atol=1e-12
    )


def test_items_without_a_query_term_score_exactly_zero() -> None:
    stats = Bm25Stats.from_texts(POOL)

    scores = Bm25Index.build(MEMORY, stats).score("Luna cat")

    assert scores[2] == 0.0
    assert scores[4] == 0.0
    assert np.all(scores[[0, 1, 3]] > 0)


def test_repeated_query_tokens_count_once() -> None:
    index = Bm25Index.build(MEMORY, Bm25Stats.from_texts(POOL))

    np.testing.assert_array_equal(index.score("cat cat Luna"), index.score("Luna cat"))


def test_frozen_scores_of_an_item_do_not_depend_on_the_rest_of_the_memory() -> None:
    stats = Bm25Stats.from_texts(POOL)
    query = "Where does the cat Luna sleep?"

    whole = Bm25Index.build(MEMORY, stats).score(query)
    prefix = Bm25Index.build(MEMORY[:2], stats).score(query)

    np.testing.assert_array_equal(whole[:2], prefix)


def test_index_of_an_empty_memory_scores_nothing() -> None:
    scores = Bm25Index.build((), Bm25Stats.from_texts(POOL)).score("cat")

    assert scores.shape == (0,)


def test_memory_of_stop_words_only_scores_exactly_zero() -> None:
    scores = Bm25Index.build(("the and of", "it is"), Bm25Stats.from_texts(POOL)).score("cat")

    np.testing.assert_array_equal(scores, [0.0, 0.0])
