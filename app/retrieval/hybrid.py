"""Yetkili kapsamda hibrit arama (BM25 + yoğun vektör, RRF birleştirme) ve yeniden sıralama."""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from ..auth import Scope
from ..config import Settings
from ..store import Store
from ..text import tokenize
from .bm25 import bm25_scores
from .embeddings import Embedder, from_blob


@dataclass
class Evidence:
    chunk_id: str
    doc_id: str
    version: int
    doc_name: str
    page: int
    section: str
    text: str
    tokens: set[str] = field(default_factory=set)
    bm25: float = 0.0
    dense: float = 0.0
    rrf: float = 0.0
    coverage: float = 0.0
    score: float = 0.0
    source_id: str = ""


class HybridRetriever:
    def __init__(self, store: Store, settings: Settings, embedder: Embedder | None):
        self.store, self.s, self.embedder = store, settings, embedder

    def search(self, query: str, scope: Scope) -> list[Evidence]:
        rows = self.store.active_chunks(scope.allowed_ids)  # yetki filtresi ARAMADAN ÖNCE
        if not rows:
            return []
        q_tokens = tokenize(query)
        doc_tokens = [r["tokens"].split() for r in rows]
        lex = bm25_scores(q_tokens, doc_tokens)

        dense = [0.0] * len(rows)
        if self.embedder is not None and any(r["vector"] for r in rows):
            qv = self.embedder.embed([query])[0]
            dense = [float(np.dot(qv, from_blob(r["vector"]))) if r["vector"] else 0.0 for r in rows]

        rrf = [0.0] * len(rows)
        for scores in (lex, dense):
            ranked = sorted((i for i, v in enumerate(scores) if v > 0), key=lambda i: -scores[i])
            for rank, i in enumerate(ranked):
                rrf[i] += 1.0 / (60 + rank)

        top = sorted((i for i in range(len(rows)) if rrf[i] > 0), key=lambda i: -rrf[i])
        out = []
        for i in top[: self.s.retrieval_top_k]:
            r = rows[i]
            out.append(Evidence(
                chunk_id=r["chunk_id"], doc_id=r["doc_id"], version=r["version"], doc_name=r["doc_name"],
                page=r["page"], section=r["section"], text=r["text"], tokens=set(doc_tokens[i]),
                bm25=lex[i], dense=dense[i], rrf=rrf[i]))
        return out


class LexicalReranker:
    """Sorgu kapsama oranı + tanımlayıcı/ifade eşleşmesi. Üretimde cross-encoder ile değiştirilebilir."""

    def rerank(self, query: str, evidence: list[Evidence]) -> list[Evidence]:
        q = tokenize(query, split_compound=False)
        if not q:
            return evidence
        weights = {t: 2.0 if any(ch.isdigit() for ch in t) else (1.0 if len(t) >= 4 else 0.5) for t in q}
        total = sum(weights.values())
        for ev in evidence:
            hit = sum(w for t, w in weights.items() if t in ev.tokens)
            ev.coverage = hit / total
            toks = tokenize(f"{ev.section} {ev.text}")
            bigrams = {(a, b) for a, b in zip(toks, toks[1:], strict=False)}
            phrase = sum(1 for a, b in zip(q, q[1:], strict=False) if (a, b) in bigrams)
            ev.score = ev.coverage + 0.1 * min(phrase, 3) + 0.5 * max(ev.dense, 0.0)
        return sorted(evidence, key=lambda e: (-e.score, -e.rrf))
