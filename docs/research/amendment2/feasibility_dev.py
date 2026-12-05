"""Development-only feasibility of N0 / 10x / 100x memories. No embedding, no model, no BM25.

Uses only load_development() and research/abstention/data/memories.py. Builds every
pilot I-a and III memory, extends the pilot's tenfold permutation to 100x, checks that
the 10x prefix is bit-identical to the pilot's tenfold(), and reports pool usage,
overlap, eligibility counts, session multiplicity and word-length statistics.
"""

from __future__ import annotations

import json
import statistics
import sys
import time
from collections import Counter
from itertools import combinations
from pathlib import Path

import numpy as np

from research.abstention.data.longmemeval import load_development
from research.abstention.data.memories import (
    CorpusIndex,
    _is_foreign,
    foreign_haystacks,
    haystack,
    tenfold,
)
from research.abstention.experiments.common import cell_rng

OUT = Path(sys.argv[1])
FACTORS = (10, 100)


def chain(index, base, query_id, target_id, category, keep=False):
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
    grown = dict.fromkeys(base)
    out = {}
    pos = 0
    for factor in FACTORS:
        target = factor * len(base)
        while len(grown) < target and pos < len(order):
            grown.update(dict.fromkeys(corpus.sessions[pool[int(order[pos])]]))
            pos += 1
        out[factor] = {
            "reached": len(grown) >= target,
            "items": len(grown),
            "sessions_added": pos,
            "snapshot": tuple(grown) if factor == 10 else None,
            "set": frozenset(grown) if factor == 100 and keep else None,
        }
    pool_texts = set(base)
    for sid in pool:
        pool_texts.update(corpus.sessions[sid])
    return out, len(pool), len(pool_texts)


def main() -> None:
    t0 = time.perf_counter()
    corpus, dev, _identity = load_development()
    index = CorpusIndex.build(corpus)
    load_s = time.perf_counter() - t0
    all_texts = {t for s in corpus.sessions.values() for t in s}
    turn_sum = sum(len(s) for s in corpus.sessions.values())

    # Eligible foreign pairs (all-pairs calibration set size)
    eligible_counts = []
    for qid in dev:
        q = corpus.questions[qid]
        eligible_counts.append(sum(_is_foreign(index, q, c) for c in dev))

    # Session multiplicity across dev haystacks
    slots = Counter(sid for qid in dev for sid in corpus.questions[qid].haystack_session_ids)
    mult = Counter(slots.values())
    slot_total = sum(slots.values())
    shared_slots = sum(c for c in slots.values() if c > 1)
    shared_sessions = sum(1 for c in slots.values() if c > 1)
    len_native = [len(corpus.sessions[sid]) for qid in dev for sid in corpus.questions[qid].haystack_session_ids]
    len_pool = [len(s) for s in corpus.sessions.values()]

    # Memories
    rows = []
    per_query_sets: dict[str, list[frozenset[str]]] = {}
    mismatches = 0
    t1 = time.perf_counter()
    for qid in dev:
        q = corpus.questions[qid]
        targets = [(t, "I-a") for t in foreign_haystacks(index, qid, dev)]
        if not q.is_abstention:
            targets.append((qid, "III"))
        for target, category in targets:
            base = haystack(corpus, target)
            keep = category == "I-a" and (len(per_query_sets) < 40 or qid in per_query_sets)
            out, pool_sessions, pool_texts = chain(index, base, qid, target, category, keep)
            pilot10 = tenfold(index, base, qid, target, category)
            if pilot10 != out[10]["snapshot"]:
                mismatches += 1
            rows.append(
                {
                    "category": category,
                    "query_id": qid,
                    "target": target,
                    "n0": len(base),
                    "n10": out[10]["items"],
                    "n100": out[100]["items"],
                    "reached100": out[100]["reached"],
                    "sessions10": out[10]["sessions_added"],
                    "sessions100": out[100]["sessions_added"],
                    "pool_sessions": pool_sessions,
                    "max_reachable": pool_texts,
                }
            )
            if keep:
                per_query_sets.setdefault(qid, []).append(out[100]["set"])
    build_s = time.perf_counter() - t1

    # Overlap of 100x memories: within query (5 pairings) and across queries
    rng = np.random.default_rng(0)
    within = []
    for sets in per_query_sets.values():
        for a, b in combinations(sets, 2):
            within.append(len(a & b) / min(len(a), len(b)))
    qids = list(per_query_sets)
    across = []
    for _ in range(300):
        i, j = rng.choice(len(qids), 2, replace=False)
        a, b = per_query_sets[qids[i]][0], per_query_sets[qids[j]][0]
        across.append(len(a & b) / min(len(a), len(b)))

    # Word lengths of distinct dev texts (whitespace words; role prefix counts as one)
    words = np.array([len(t.split()) for t in all_texts])

    def q(values, p):
        return float(np.percentile(values, p))

    n0 = np.array([r["n0"] for r in rows])
    n100 = np.array([r["n100"] for r in rows])
    frac = n100 / np.array([r["max_reachable"] for r in rows])
    headroom = np.array([r["max_reachable"] / (100 * r["n0"]) for r in rows])
    summary = {
        "dev_questions": len(dev),
        "dev_sessions": len(corpus.sessions),
        "dev_distinct_texts": len(all_texts),
        "dev_turns_in_distinct_sessions": turn_sum,
        "texts_per_session": len(all_texts) / len(corpus.sessions),
        "load_seconds": round(load_s, 1),
        "eligible_foreign": {
            "total_pairs": int(sum(eligible_counts)),
            "min": min(eligible_counts),
            "median": statistics.median(eligible_counts),
            "max": max(eligible_counts),
        },
        "session_multiplicity": {
            "slots": slot_total,
            "distinct": len(slots),
            "hist": dict(sorted(mult.items())),
            "shared_sessions": shared_sessions,
            "shared_slot_fraction": shared_slots / slot_total,
            "shared_session_fraction": shared_sessions / len(slots),
            "mean_len_native_slot": statistics.mean(len_native),
            "mean_len_pool_session": statistics.mean(len_pool),
        },
        "memories": {
            "count": len(rows),
            "ia": sum(r["category"] == "I-a" for r in rows),
            "iii": sum(r["category"] == "III" for r in rows),
            "all_reached_100x": all(r["reached100"] for r in rows),
            "pilot_10x_mismatches": mismatches,
            "n0_min_med_max": [int(n0.min()), float(np.median(n0)), int(n0.max())],
            "n100_min_med_max": [int(n100.min()), float(np.median(n100)), int(n100.max())],
            "overshoot_100x_max_items": int((n100 - 100 * n0).max()),
            "sessions100_min_med_max": [
                min(r["sessions100"] for r in rows),
                statistics.median(r["sessions100"] for r in rows),
                max(r["sessions100"] for r in rows),
            ],
            "pool_sessions_min_max": [
                min(r["pool_sessions"] for r in rows),
                max(r["pool_sessions"] for r in rows),
            ],
            "max_reachable_min": min(r["max_reachable"] for r in rows),
            "fraction_of_reachable_used_100x_min_med_max": [
                float(frac.min()),
                float(np.median(frac)),
                float(frac.max()),
            ],
            "headroom_min": float(headroom.min()),
            "build_seconds_all": round(build_s, 1),
        },
        "overlap_100x": {
            "within_query_pairs_median": q(within, 50),
            "within_query_pairs_p5_p95": [q(within, 5), q(within, 95)],
            "across_query_pairs_median": q(across, 50),
        },
        "words": {
            "mean": float(words.mean()),
            "p50": q(words, 50),
            "p90": q(words, 90),
            "p99": q(words, 99),
            "frac_gt_197_words(~256 tok)": float((words > 197).mean()),
            "frac_gt_394_words(~512 tok)": float((words > 394).mean()),
            "sum_min_words_394": int(np.minimum(words, 394).sum()),
            "sum_min_words_197": int(np.minimum(words, 197).sum()),
        },
    }
    OUT.write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
