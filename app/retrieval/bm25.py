from __future__ import annotations

import math
from collections import Counter


def bm25_scores(query_tokens: list[str], docs_tokens: list[list[str]], k1: float = 1.4,
                b: float = 0.75) -> list[float]:
    """Yalnızca verilen (yetkili) belge kümesi üzerinde hesaplanır; IDF yetkisiz içerikten etkilenmez."""
    n = len(docs_tokens)
    if n == 0:
        return []
    avgdl = sum(len(d) for d in docs_tokens) / n or 1.0
    q = set(query_tokens)
    counters = [Counter(d) for d in docs_tokens]
    df = {t: sum(1 for c in counters if t in c) for t in q}
    scores = []
    for c, d in zip(counters, docs_tokens, strict=True):
        s = 0.0
        dl = len(d)
        for t in q:
            f = c.get(t, 0)
            if not f:
                continue
            idf = math.log(1 + (n - df[t] + 0.5) / (df[t] + 0.5))
            s += idf * f * (k1 + 1) / (f + k1 * (1 - b + b * dl / avgdl))
        scores.append(s)
    return scores
