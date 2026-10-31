"""Dosya doğrulama ve sayfa-sayfa ayrıştırma.

PDF için pypdf kullanılır (metin katmanı). Taranmış/çizim ağırlıklı sayfalar 'düşük kalite' olarak
işaretlenir; üretimde Docling/OCR hattı bu arayüzün arkasına takılabilir (iter_pages imzası aynı kalır).
"""
from __future__ import annotations

import zipfile
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from pypdf import PdfReader


class ParseError(Exception):
    pass


@dataclass
class PageText:
    page: int
    text: str


def validate_upload(path: Path, ext: str, max_pdf_pages: int) -> None:
    """Uzantı ≠ içerik: sihirli bayt, arşiv şişirme ve sayfa sayısı kontrolü."""
    head = path.read_bytes()[:8] if path.stat().st_size else b""
    if ext == ".pdf":
        if not head.startswith(b"%PDF-"):
            raise ParseError("Dosya PDF imzası taşımıyor")
        try:
            reader = PdfReader(str(path))
            if reader.is_encrypted:
                raise ParseError("Şifreli PDF desteklenmiyor")
            if len(reader.pages) > max_pdf_pages:
                raise ParseError(f"Sayfa sınırı aşıldı (>{max_pdf_pages})")
        except ParseError:
            raise
        except Exception as exc:
            raise ParseError(f"PDF okunamadı: {type(exc).__name__}") from exc
    elif ext == ".docx":
        if not zipfile.is_zipfile(path):
            raise ParseError("Dosya DOCX (zip) değil")
        with zipfile.ZipFile(path) as z:
            total = sum(i.file_size for i in z.infolist())
            if total > 1_000_000_000 or total > 200 * max(path.stat().st_size, 1):
                raise ParseError("Şüpheli arşiv sıkıştırma oranı")
    else:
        if b"\x00" in path.read_bytes()[:4096]:
            raise ParseError("Metin dosyası ikili içerik barındırıyor")


def count_pages(path: Path, ext: str) -> int:
    if ext == ".pdf":
        return len(PdfReader(str(path)).pages)
    return len(_pseudo_pages(path, ext))


def iter_pages(path: Path, ext: str, start_page: int = 1) -> Iterator[PageText]:
    if ext == ".pdf":
        reader = PdfReader(str(path))
        for i in range(start_page - 1, len(reader.pages)):
            try:
                text = reader.pages[i].extract_text() or ""
            except Exception:  # tek sayfa hatası işi öldürmesin; sayfa 'düşük kalite' sayılır
                text = ""
            yield PageText(i + 1, text)
        return
    yield from _pseudo_pages(path, ext)[start_page - 1:]


def _pseudo_pages(path: Path, ext: str, size: int = 3000) -> list[PageText]:
    """Sayfa kavramı olmayan biçimlerde 'sayfa' = form-feed ya da ~3000 karakterlik bölüm."""
    raw = _docx_text(path) if ext == ".docx" else path.read_text("utf-8", errors="replace")
    parts = raw.split("\f") if "\f" in raw else _pack_paragraphs(raw, size)
    return [PageText(i + 1, t) for i, t in enumerate(parts) if t.strip()] or [PageText(1, "")]


def _pack_paragraphs(raw: str, size: int) -> list[str]:
    out, buf = [], ""
    for para in raw.split("\n\n"):
        if buf and len(buf) + len(para) > size:
            out.append(buf)
            buf = ""
        buf += para + "\n\n"
    if buf.strip():
        out.append(buf)
    return out


def _docx_text(path: Path) -> str:
    from docx import Document
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    doc = Document(str(path))
    lines: list[str] = []
    for block in doc.iter_inner_content():
        if isinstance(block, Paragraph):
            t = block.text.strip()
            if not t:
                lines.append("")
            elif (block.style.name or "").lower().startswith("heading"):
                lines.append(f"# {t}")
            else:
                lines.append(t)
        elif isinstance(block, Table):
            for row in block.rows:
                lines.append(" | ".join(c.text.strip() for c in row.cells))
            lines.append("")
    return "\n".join(lines)
