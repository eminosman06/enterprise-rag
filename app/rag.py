"""Kontrollü RAG akışı. Sıra uygulama koduyla sabittir; LLM yalnızca cevap metnini yazar."""
from __future__ import annotations

import hashlib
import logging
import time

from . import auth
from .config import Settings
from .generation import extractive, llm, verifier
from .retrieval.hybrid import Evidence, HybridRetriever, LexicalReranker
from .schemas import AnswerResponse, Citation, Principal
from .store import Store

log = logging.getLogger("rag")

INSUFFICIENT = ("Yüklenen ve erişim izni bulunan belgelerde bu bilgiyi doğrulayamadım. "
                "Soruyu daha belirgin yazabilir veya ilgili belgenin yüklendiğinden emin olabilirsiniz.")
DENIED = "Erişim izniniz olan ve aktif durumda bir belge bulunamadı."


class RagService:
    def __init__(self, store: Store, settings: Settings, retriever: HybridRetriever,
                 llm_client: llm.LLMClient):
        self.store, self.s, self.retriever, self.llm = store, settings, retriever, llm_client
        self.reranker = LexicalReranker()

    # -- yardımcılar ------------------------------------------------------
    def _sufficient(self, evidence: list[Evidence]) -> bool:
        if not evidence:
            return False
        top = evidence[0]
        return top.coverage >= self.s.min_coverage or top.dense >= self.s.min_dense_sim

    def _select(self, evidence: list[Evidence]) -> list[Evidence]:
        keep = [e for e in evidence if e.coverage >= 0.25 or e.dense >= self.s.min_dense_sim * 0.9]
        keep = keep[: self.s.rerank_top_n]
        for i, e in enumerate(keep, 1):
            e.source_id = f"S{i}"
        return keep

    def _audit(self, p: Principal, question: str, status: str, **extra: object) -> None:
        # Soru metni değil özeti loglanır (gizli içerik loga sızmasın).
        self.store.audit(p.username, "ask", {
            "q_sha256": hashlib.sha256(question.encode()).hexdigest()[:16], "q_len": len(question),
            "status": status, **extra})

    def _respond(self, p: Principal, q: str, t0: float, status: str, answer: str, **kw) -> AnswerResponse:
        ms = int((time.time() - t0) * 1000)
        self._audit(p, q, status, ms=ms)
        return AnswerResponse(status=status, answer=answer, latency_ms=ms, **kw)  # type: ignore[arg-type]

    # -- ana akış ---------------------------------------------------------
    def ask(self, p: Principal, question: str, document_ids: list[str] | None = None) -> AnswerResponse:
        t0 = time.time()
        scope = auth.authorize_documents(self.store, p, document_ids)       # 1) yetki
        if not scope.allowed:
            return self._respond(p, question, t0, "denied", DENIED)

        evidence = self.retriever.search(question, scope)                    # 2) hibrit arama
        evidence = self.reranker.rerank(question, evidence)                  # 3) yeniden sıralama
        if not self._sufficient(evidence):                                   # 4) yeterlilik
            return self._respond(p, question, t0, "insufficient_evidence", INSUFFICIENT)
        evidence = self._select(evidence)

        def still_ok(doc_id: str) -> bool:                                   # atıf anı yetki denetimi
            d = self.store.get_document(doc_id)
            return bool(d) and auth.can_access(p, d)  # type: ignore[arg-type]

        mode, draft, warnings = "extractive", "", []
        if self.llm.enabled:
            try:
                draft = self.llm.generate(question, evidence)
                mode = "llm"
            except Exception as exc:  # LLM erişilemezse güvenli yedeğe düş
                log.warning("LLM hatası (%s); extractive moda geçildi", type(exc).__name__)
                warnings.append("LLM erişilemedi; kanıttan doğrudan alıntı gösteriliyor.")
        if mode == "llm" and llm.NO_EVIDENCE in draft:
            return self._respond(p, question, t0, "insufficient_evidence", INSUFFICIENT)
        if mode == "extractive":
            draft = extractive.extractive_answer(question, evidence)
        if not draft:
            return self._respond(p, question, t0, "insufficient_evidence", INSUFFICIENT)

        verdict = verifier.verify(draft, evidence, still_ok)                 # 5) doğrulama
        if not verdict.ok:
            log.info("doğrulama reddetti: %s", verdict.reasons)
            return self._respond(p, question, t0, "insufficient_evidence", INSUFFICIENT,
                                 warnings=[f"Doğrulama: {r}" for r in verdict.reasons][:3])

        if len({e.doc_id for e in verdict.cited}) > 1:
            warnings.append("Cevap birden fazla belgeye dayanıyor; revizyon ve değerleri kaynaklardan teyit edin.")
        citations = [Citation(source_id=e.source_id, doc_id=e.doc_id, document=e.doc_name, version=e.version,
                              page=e.page, section=e.section, snippet=e.text[:300]) for e in verdict.cited]
        return self._respond(p, question, t0, "answered", draft, citations=citations,
                             warnings=warnings, mode=mode)
