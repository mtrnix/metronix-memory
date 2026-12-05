"""Dev-only: do near-exact copies of a query's evidence survive the exclusion rule?

Key = lowercase alphanumerics of the turn text (role prefix and punctuation/whitespace
ignored). Counts, per dev question, non-forbidden pool sessions holding a turn whose key
equals one of its evidence keys. No embedding, no BM25.
"""
import json, re, sys
from research.abstention.data.longmemeval import load_development
from research.abstention.data.memories import CorpusIndex

def key(text):
    body = text.split(": ", 1)[1] if ": " in text else text
    return re.sub(r"[^0-9a-z]+", "", body.lower())

corpus, dev, _ = load_development()
index = CorpusIndex.build(corpus)
by_key = {}
for sid, texts in corpus.sessions.items():
    for t in texts:
        k = key(t)
        if len(k) >= 20:
            by_key.setdefault(k, set()).add(sid)
hits = {}
for qid in dev:
    q = corpus.questions[qid]
    forbidden = index.haystack_sessions[qid] | q.answer_session_ids | index.evidence_sessions(q)
    leaked = set()
    for t in q.evidence_texts:
        k = key(t)
        if len(k) >= 20:
            leaked |= by_key.get(k, set()) - forbidden
    if leaked:
        hits[qid] = len(leaked)
print(json.dumps({"questions_checked": len(dev), "questions_with_near_exact_leak": len(hits),
                  "leaked_sessions_total": sum(hits.values()), "examples": dict(list(hits.items())[:10])}, indent=2))
