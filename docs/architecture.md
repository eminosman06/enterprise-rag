# Mimari

Bu proje, "Savunma Sanayii İçin Kurumsal RAG Sistemi" rehberindeki ilkelerin çalışan, küçük bir çekirdeğidir.
Her bileşen, rehberdeki üretim bileşeninin yerine geçebilecek dar bir arayüzün arkasındadır.

| Rehberdeki bileşen | Bu projede (pilot) | Üretime geçiş |
|---|---|---|
| Next.js arayüz | `app/static/index.html` (tek dosya) | Next.js + SSO |
| FastAPI + RBAC/ABAC | `app/main.py`, `app/auth.py` | Keycloak / kurum IAM, MFA |
| Temporal | `app/ingestion/pipeline.py` (sayfa checkpoint'li, idempotent) | Fonksiyonu Temporal activity olarak sar |
| Docling + OCR | `app/ingestion/parsers.py` (pypdf, düşük kalite işaretleme) | `iter_pages` arkasına Docling/OCR |
| OpenSearch hybrid | `app/retrieval/hybrid.py` (BM25 + vektör, RRF) | `HybridRetriever` yerine OpenSearch istemcisi |
| Reranker | `LexicalReranker` | Cross-encoder (Qwen3-Reranker / BGE) |
| vLLM | `app/generation/llm.py` (OpenAI uyumlu uç nokta) | vLLM |
| Verifier | `app/generation/verifier.py` | + NLI/entailment modeli |
| PostgreSQL / MinIO | SQLite / yerel disk (`app/store.py`) | PostgreSQL + MinIO (şifreli) |
| Denetim | Hash zincirli `audit` tablosu | WORM / SIEM |

## Soru-cevap akışı (`app/rag.py`, sıra kod ile sabit)
1. **Yetki** — `authorize_documents`: kapsam arama ÖNCESİ belirlenir. Erişilemeyen belge sonuca/BM25 istatistiğine girmez.
2. **Hibrit arama** — yalnızca yetkili ve *aktif* sürümler; BM25 (Türkçe kök + tanımlayıcı korumalı tokenizer) ve isteğe bağlı vektör, RRF ile birleşir.
3. **Yeniden sıralama** — sorgu kapsama oranı, tanımlayıcı ve ifade eşleşmesi.
4. **Yeterlilik** — eşik altındaysa cevap verilmez (abstention).
5. **Üretim** — yerel LLM (kanıt blokları veri olarak, `<kanit>` etiketinden kaçış engelli) ya da LLM yoksa **doğrudan alıntı** modu.
6. **Doğrulama** — atıf geçerliliği, cümle başına atıf, **cevaptaki her sayının kanıtta bulunması** (0,05 ↔ 0,5), sözcüksel destek, atıf anında yetki yeniden kontrolü.
7. Başarısızsa kanıt yetersiz cevabı; başarılıysa doğrulanmış atıflı cevap.

## Belge işleme (`app/ingestion/pipeline.py`)
Karantina → doğrulama (sihirli bayt, boyut, arşiv oranı, SHA-256) → sayfa grupları halinde ayrıştır/parçala/embed et/kaydet
(her grupta `pages_done` checkpoint) → bütünlük ve kapsam denetimi → `active` (atomik sürüm geçişi).
Kapsam < `min_parsing_coverage` ise `needs_review`: yönetici onaylayana kadar aranamaz.

## Bilinçli sınırlar
- BM25 her sorguda yetkili parçalar üzerinde bellekte hesaplanır: pilot ölçeği (on binlerce parça) içindir.
- OCR yok: taranmış sayfalar `low_quality_pages` olarak görünür, belge incelemeye düşer.
- Revizyon çelişkisi tespiti yalnızca uyarı düzeyinde (çok belgeli cevaplarda).
- Yetki yalnızca mantıksal (ABAC); farklı gizlilik alanları için ayrı indeks/ağ gerekebilir (rehber §7).
