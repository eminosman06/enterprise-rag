"""LLM yokken çalışan güvenli yedek: kanıttan en iyi cümleleri AYNEN alıntılar (uydurma imkânsız)."""
from __future__ import annotations

from ..ingestion.chunking import is_heading
from ..retrieval.hybrid import Evidence
from ..text import split_units, tokenize


def extractive_answer(question: str, evidence: list[Evidence], max_units: int = 2) -> str:
    q = set(tokenize(question, split_compound=False))
    if not q:
        return ""
    scored: list[tuple[float, int, str, str]] = []
    for rank, ev in enumerate(evidence):
        for unit in split_units(ev.text):
            toks = set(tokenize(unit))
            cov = len(q & toks) / len(q)
            if cov > 0 and len(unit) >= 8 and not is_heading(unit):
                scored.append((cov, -rank, unit[:400], ev.source_id))
    scored.sort(reverse=True)
    if not scored:
        return ""
    best = scored[0][0]
    scored = [x for x in scored if x[0] >= max(0.5, best * 0.7)]  # yalnızca en alakalı cümleler
    seen, picked = set(), []
    for _cov, _rank, unit, sid in scored:
        if unit not in seen:
            seen.add(unit)
            picked.append((unit, sid))
        if len(picked) >= max_units:
            break
    return " ".join(f"{u.rstrip('.')}. [{sid}]" for u, sid in picked)
