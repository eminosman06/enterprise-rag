---
name: document-parser-test
description: Belge ayrıştırma, OCR, chunking, checkpoint/devam etme veya sürüm geçişi kodunu (app/ingestion/*) yazarken ya da değiştirirken kullan. "PDF", "OCR", "tablo", "sayfa", "chunk", "ingestion", "büyük dosya", "çöktü/devam" ifadelerinde ve yeni dosya biçimi eklenirken mutlaka kullan.
---

# Belge ayrıştırma testi

## Değişmezler (testle kanıtla)
1. **Kısmi indeks aranamaz**: işlem ortasında çöken belge `failed` kalır, `active_chunks` boş döner.
2. **Devam edilebilir + idempotent**: `pages_done` kaldığı yerden sürer; sonuçta çift chunk yok (`tests/resilience/test_resume.py`).
3. **Kaynak bütünlüğü**: her chunk `doc_id, version, page, section, content_hash, parser_version` taşır; chunk sayfa sınırını aşmaz.
4. **Sessizce atlanan sayfa yok**: düşük metinli sayfalar `low_quality_pages`'e girer; kapsam `min_parsing_coverage` altındaysa belge `needs_review` olur.
5. **Şüpheli içerik**: enjeksiyon kalıbı taşıyan chunk indekslenmez, denetime yazılır.
6. **Sürüm değişimi atomik**: yeni sürüm hazır olana kadar eski onaylı sürüm aranabilir kalır.

## Yeni parser eklerken
- `iter_pages(path, ext, start_page)` imzasını koru (sayfa başına `PageText`).
- `validate_upload` içine sihirli bayt / boyut / arşiv kontrolü ekle.
- Sentetik örnek dosyayla (üretilen PDF/DOCX) en az: normal, bozuk, boş sayfalı, çok sayfalı ve şifreli durum test et.
- Tablo, formül, CAD/çizim gibi içerikte tek parser'ın yeterli olduğunu varsayma; güvenilmez çıkarımı `low_quality_pages` ile işaretle.

## Komutlar
```
python -m pytest tests/unit tests/resilience tests/integration -k "pdf or resume or chunk"
```
