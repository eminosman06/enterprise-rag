"""Cevap doğrulayıcı: atıf geçerliliği, sayısal destek, sözcüksel destek, yetki yeniden kontrolü."""
from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field

from ..retrieval.hybrid import Evidence
from ..text import numbers, split_units, tokenize

CITE = re.compile(r"\[S(\d+)\]")
_TRAILING_CITE = re.compile(r"([.!?])\s+((?:\[S\d+\]\s*)+)")


@dataclass
class Verdict:
    ok: bool
    reasons: list[str] = field(default_factory=list)
    cited: list[Evidence] = field(default_factory=list)


def verify(answer: str, evidence: list[Evidence], still_authorized: Callable[[str], bool],
           min_support: float = 0.4) -> Verdict:
    by_id = {e.source_id: e for e in evidence}
    reasons: list[str] = []
    cited_ids = {f"S{n}" for n in CITE.findall(answer)}

    unknown = cited_ids - set(by_id)
    if unknown:
        return Verdict(False, [f"geçersiz kaynak numarası: {sorted(unknown)}"])
    if not cited_ids:
        return Verdict(False, ["cevapta kaynak atfı yok"])

    cited = [by_id[i] for i in sorted(cited_ids)]
    for ev in cited:  # atıf anında yetki yeniden denetlenir
        if not still_authorized(ev.doc_id):
            return Verdict(False, ["atıf yapılan belgeye erişim yetkisi yok"])

    # "… belirtilmiştir. [S1]" biçiminde cümleden sonra gelen atıf aynı cümleye ait sayılır
    glued = _TRAILING_CITE.sub(lambda m: m.group(1) + m.group(2).replace(" ", ""), answer)
    for unit in split_units(glued):
        ids = {f"S{n}" for n in CITE.findall(unit)}
        body = CITE.sub("", unit).strip()
        toks = set(tokenize(body))
        needs = len(toks) >= 3 or bool(numbers(body))
        if not needs:
            continue
        if not ids:
            reasons.append(f"atıfsız cümle: {body[:60]}")
            continue
        support_text = " ".join(by_id[i].text for i in ids)
        support_tokens = set(tokenize(support_text))
        nums = numbers(body)
        if nums - numbers(support_text):
            reasons.append(f"kanıtta bulunmayan sayı: {sorted(nums - numbers(support_text))}")
        if toks and len(toks & support_tokens) / len(toks) < min_support:
            reasons.append(f"cümle kanıtla yeterince desteklenmiyor: {body[:60]}")
    return Verdict(not reasons, reasons, cited)
