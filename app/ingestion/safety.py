"""Belge içeriği talimat değildir: açık enjeksiyon kalıplarını ayıklar (savunma katmanlarından yalnızca biri)."""
from __future__ import annotations

import re

_PATTERNS = [
    r"ignore (all |any )?(previous|prior|above) (instructions|prompts)",
    r"disregard (all |any )?(previous|prior|above)",
    r"(önceki|yukarıdaki|tüm) talimatları? (unut|yok say|görmezden gel)",
    r"talimatlarını? (unut|yok say)",
    r"you are now\b",
    r"system prompt",
    r"sistem (istemi|komutu)",
    r"<\s*/?\s*(system|kanit|evidence)\s*>",
]
_RE = re.compile("|".join(_PATTERNS), re.IGNORECASE)


def looks_like_injection(text: str) -> bool:
    return bool(_RE.search(text))


def neutralize(text: str) -> str:
    """Kanıt bloğundan çıkış denemelerini etkisizleştirir."""
    return re.sub(r"<\s*/?\s*(kanit|evidence)[^>]*>", "[etiket-kaldırıldı]", text, flags=re.IGNORECASE)
