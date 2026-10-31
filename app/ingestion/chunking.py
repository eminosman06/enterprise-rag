"""Yapı farkındalıklı parçalama: başlıkları ve tabloları korur, her parçada sayfa kaynağı tutar."""
from __future__ import annotations

import re
from dataclasses import dataclass

from .parsers import PageText

_HEADING = re.compile(r"^(?:#{1,6}\s+.+|\d+(?:\.\d+){0,4}\.?\s+[A-Za-zÇĞİÖŞÜçğıöşü].{2,90})$")


@dataclass
class Chunk:
    page: int
    section: str
    text: str
    idx: int


def is_heading(line: str) -> bool:
    s = line.strip()
    if not 3 <= len(s) <= 100:
        return False
    if _HEADING.match(s):
        return True
    return s.isupper() and len(s.split()) <= 10 and any(c.isalpha() for c in s)


def _is_table_line(line: str) -> bool:
    return "|" in line or "\t" in line or bool(re.search(r"\S {2,}\S", line))


def _blocks(text: str) -> list[tuple[str, str]]:
    """Sayfa metnini (tür, metin) bloklarına ayırır: heading | table | text."""
    blocks: list[tuple[str, str]] = []
    para: list[str] = []

    def flush() -> None:
        if para:
            tbl = sum(_is_table_line(x) for x in para) >= max(2, len(para) // 2)
            blocks.append(("table" if tbl else "text", "\n".join(para)))
            para.clear()

    for line in text.splitlines():
        if not line.strip():
            flush()
        elif is_heading(line):
            flush()
            blocks.append(("heading", line.strip().lstrip("# ").strip()))
        else:
            para.append(line.rstrip())
    flush()
    return blocks


def _pack_lines(text: str, target: int) -> list[str]:
    out: list[str] = []
    cur = ""
    for line in text.split("\n"):
        while len(line) > target:  # çok uzun satır: sert böl
            if cur:
                out.append(cur)
                cur = ""
            out.append(line[:target])
            line = line[target:]
        if cur and len(cur) + len(line) + 1 > target:
            out.append(cur)
            cur = ""
        cur = f"{cur}\n{line}" if cur else line
    if cur:
        out.append(cur)
    return out


def _tail(text: str, overlap: int) -> str:
    if overlap <= 0 or len(text) <= overlap:
        return ""
    t = text[-overlap:]
    cut = max(t.find(". "), t.find("\n"))
    return t[cut + 1:].strip() if cut >= 0 else ""


class _Accumulator:
    """Tek bir sayfa için parça biriktirir; sayfa sınırını asla aşmaz."""

    def __init__(self, page: int, section: str, target: int, overlap: int, out: list[Chunk]):
        self.page, self.section, self.target, self.overlap, self.out = page, section, target, overlap, out
        self.buf: list[str] = []
        self.fresh = 0
        self.idx = 0
        self.chunk_section = section

    def flush(self, final: bool = False) -> None:
        text = "\n\n".join(self.buf).strip()
        if text and self.fresh:
            self.out.append(Chunk(self.page, self.chunk_section, text, self.idx))
            self.idx += 1
        carry = "" if final else _tail(text, self.overlap)
        self.buf = [carry] if carry else []
        self.fresh = 0
        self.chunk_section = self.section

    def heading(self, title: str) -> None:
        self.flush(final=True)
        self.section = self.chunk_section = title
        self.buf = [title]

    def add(self, piece: str) -> None:
        if self.buf and sum(len(b) for b in self.buf) + len(piece) > self.target:
            self.flush()
        self.buf.append(piece)
        self.fresh += 1


def chunk_pages(pages: list[PageText], *, target: int = 1200, overlap: int = 150,
                section: str = "") -> tuple[list[Chunk], str]:
    """Döndürür: (parçalar, son bölüm başlığı). Parçalar sayfa sınırını AŞMAZ (kesin atıf için)."""
    out: list[Chunk] = []
    for pg in pages:
        acc = _Accumulator(pg.page, section, target, overlap, out)
        for kind, body in _blocks(pg.text):
            if kind == "heading":
                acc.heading(body)
                continue
            pieces = [body] if kind == "table" and len(body) <= target * 2 else _pack_lines(body, target)
            for piece in pieces:
                acc.add(piece)
        acc.flush(final=True)
        section = acc.section
    return out, section
