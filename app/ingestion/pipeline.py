"""Dayanıklı belge işleme hattı.

- Sayfa gruplarında checkpoint (pages_done): çökme sonrası kaldığı yerden devam eder.
- Idempotent: chunk_id deterministik; tekrar çalıştırma çift kayıt üretmez.
- Kısmi indeks asla aranamaz: yalnızca bütünlük doğrulanınca 'active' olur.
- Kapsam eşiğin altındaysa 'needs_review' (sessizce atlanan sayfa yok).
Üretimde bu fonksiyon bir Temporal activity'si olarak sarılabilir.
"""
from __future__ import annotations

import hashlib
import logging
from pathlib import Path

from ..config import Settings
from ..retrieval.embeddings import Embedder, to_blob
from ..store import Store
from ..text import tokenize
from .chunking import chunk_pages
from .parsers import ParseError, count_pages, iter_pages
from .safety import looks_like_injection

log = logging.getLogger("rag.ingest")


def _chunk_id(doc_id: str, version: int, page: int, idx: int) -> str:
    return hashlib.sha256(f"{doc_id}:{version}:{page}:{idx}".encode()).hexdigest()[:20]


def ingest(store: Store, settings: Settings, embedder: Embedder | None, doc_id: str, version: int,
           *, fail_after_pages: int | None = None) -> str:
    """Döndürür: son durum. `fail_after_pages` yalnızca dayanıklılık testleri içindir."""
    doc = store.get_document(doc_id, version)
    if doc is None:
        raise ValueError("belge yok")
    path, ext = Path(doc["file_path"]), Path(doc["file_path"]).suffix.lower()
    try:
        store.update_document(doc_id, version, status="processing", error="")
        total = doc["total_pages"] or count_pages(path, ext)
        store.update_document(doc_id, version, total_pages=total)
        done, section = doc["pages_done"], doc["last_section"]
        low = list(doc["low_quality_pages"])
        suspicious = doc["suspicious_chunks"]

        batch: list = []
        processed_in_run = 0

        def commit(batch_pages: list) -> None:
            nonlocal section, suspicious, done
            chunks, section = chunk_pages(batch_pages, target=settings.chunk_target_chars,
                                          overlap=settings.chunk_overlap_chars, section=section)
            for pg in batch_pages:
                if len(pg.text.strip()) < settings.min_page_chars and pg.page not in low:
                    low.append(pg.page)
            rows, texts = [], []
            for c in chunks:
                if looks_like_injection(c.text):
                    suspicious += 1  # indekse alınmaz, denetime yazılır
                    store.audit("system", "chunk_quarantined",
                                {"doc_id": doc_id, "version": version, "page": c.page})
                    continue
                rows.append({
                    "chunk_id": _chunk_id(doc_id, version, c.page, c.idx), "doc_id": doc_id,
                    "version": version, "page": c.page, "section": c.section, "text": c.text,
                    "tokens": " ".join(tokenize(f"{c.section} {c.text}")),
                    "content_hash": hashlib.sha256(c.text.encode()).hexdigest(),
                    "parser_version": settings.parser_version, "vector": None,
                })
                texts.append(f"{c.section}\n{c.text}")
            if embedder and rows:
                for r, v in zip(rows, embedder.embed(texts), strict=True):
                    r["vector"] = to_blob(v)
            store.upsert_chunks(rows)
            done = batch_pages[-1].page
            store.update_document(doc_id, version, pages_done=done, last_section=section,
                                  low_quality_pages=sorted(low), suspicious_chunks=suspicious)

        for page in iter_pages(path, ext, start_page=done + 1):
            batch.append(page)
            processed_in_run += 1
            if len(batch) >= settings.batch_pages:
                commit(batch)
                batch = []
            if fail_after_pages is not None and processed_in_run >= fail_after_pages:
                if batch:
                    commit(batch)
                raise RuntimeError("simüle edilen çökme")
        if batch:
            commit(batch)

        # ---- bütünlük doğrulaması + yayımlama ---------------------------
        if done < total:
            raise ParseError(f"Eksik sayfa: {done}/{total}")
        n_chunks = store.count_chunks(doc_id, version)
        coverage = 1 - len(low) / max(total, 1)
        if n_chunks == 0:
            store.update_document(doc_id, version, status="needs_review",
                                  error="Çıkarılabilir metin bulunamadı (taranmış belge? OCR gerekli)")
            return "needs_review"
        if coverage < settings.min_parsing_coverage:
            store.update_document(doc_id, version, status="needs_review",
                                  error=f"Ayrıştırma kapsamı %{coverage*100:.0f}; {len(low)} sayfa düşük kalite")
            return "needs_review"
        store.activate_version(doc_id, version)
        store.audit("system", "document_activated",
                    {"doc_id": doc_id, "version": version, "chunks": n_chunks, "low_pages": low})
        return "active"
    except Exception as exc:
        # Ara durum korunur (checkpoint): yeniden çağrıldığında devam eder. Aranabilir olmaz.
        log.exception("ingest başarısız doc=%s v=%s", doc_id, version)
        store.update_document(doc_id, version, status="failed",
                              error=f"{type(exc).__name__}: {str(exc)[:300]}")
        store.audit("system", "ingest_failed", {"doc_id": doc_id, "version": version,
                                                "error": type(exc).__name__})
        return "failed"


def approve_review(store: Store, doc_id: str, version: int) -> None:
    """Yönetici, düşük kaliteli sayfaları inceledikten sonra sürümü yayımlar."""
    store.activate_version(doc_id, version)


__all__ = ["ingest", "approve_review"]
