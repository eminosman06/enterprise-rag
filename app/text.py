"""Türkçe'ye duyarlı normalizasyon ve tokenizasyon."""
from __future__ import annotations

import re

_TR_CASE = str.maketrans({"İ": "i", "I": "ı"})
_FOLD = str.maketrans("çğıöşüâîû", "cgiosuaiu")
_ALNUM = "0-9A-Za-zÇĞİıÖŞÜçğöşüÂÎÛâîû"
_TOKEN = re.compile(rf"[{_ALNUM}]+(?:[-./,][{_ALNUM}]+)*")
_SPLIT = re.compile(r"[-./,]")
NUMBER = re.compile(r"\d+(?:[.,]\d+)?")
STEM_LEN = 5  # kaba Türkçe kök bulma: ilk 5 harf ("toleransı" -> "toler")

STOPWORDS = frozenset(
    """ve ile bir bu su o icin nedir midir mi mu da de ne nasil hangi kac olan olarak gibi
    veya ya daha cok en ise ama fakat kadar sonra once the a an of is are was what and or for
    to in on at by with from how which when""".split()
)


def normalize(text: str) -> str:
    return text.translate(_TR_CASE).lower().translate(_FOLD)


def _stem(tok: str) -> str:
    return tok[:STEM_LEN] if tok.isalpha() else tok


def tokenize(text: str, split_compound: bool = True) -> list[str]:
    """'ABC-42' -> ['abc-42', 'abc', '42'] (split_compound=True); tam tanımlayıcı her zaman korunur."""
    out: list[str] = []
    for m in _TOKEN.finditer(normalize(text)):
        tok = m.group(0)
        parts = [p for p in _SPLIT.split(tok) if p]
        if len(parts) == 1:
            if tok not in STOPWORDS:
                out.append(_stem(tok))
            continue
        out.append(tok)
        if split_compound:
            out.extend(_stem(p) for p in parts if p not in STOPWORDS and len(p) > 1)
    return out


def numbers(text: str) -> set[str]:
    return {n.replace(",", ".") for n in NUMBER.findall(text)}


_SENT = re.compile(r"(?<=[.!?])\s+|\n+")


def split_units(text: str) -> list[str]:
    return [s.strip() for s in _SENT.split(text) if s and s.strip()]
