---
name: rag-evaluation
description: RAG doğruluğunu ölçmek, altın veri kümesini genişletmek veya arama/üretim/doğrulama kodundaki değişikliğin regresyon yaratıp yaratmadığını görmek için kullan. "değerlendir", "benchmark", "recall", "faithfulness", "abstention", "model değişti", "chunking değişti" ifadelerinde ve app/retrieval, app/generation, app/ingestion/chunking.py değişikliklerinde mutlaka kullan.
---

# RAG değerlendirmesi

## Çalıştırma
```
python -m app.evaluation        # metrikleri yazdırır, eşik altındaysa çıkış kodu 1
python -m pytest tests/rag_evals
```

## Metrikler ve kabul eşikleri (pilot başlangıcı; gerçek veriyle kalibre et)
| Metrik | Eşik |
|---|---|
| answer_accuracy | ≥ 0,90 |
| citation_validity | ≥ 0,90 (cevaptaki atıf doğru belgeye gitmeli) |
| abstention_accuracy | = 1,0 (kanıt yoksa cevap verilmemeli) |
| ACL leakage | = 0 (tests/security) |

## Altın veri kümesi kuralları
- Soru satırı: `tests/rag_evals/golden.jsonl` → `{q, doc, expect, answerable}`.
- Her yeni özellik için en az bir **cevaplanabilir** ve bir **cevaplanamaz** soru ekle.
- Mutlaka kapsa: çelişen revizyon, ölçü birimi/ondalık (0,05 ↔ 0,5), tanımlayıcı (ABC-42), tablo değeri, Türkçe ek almış sözcük.
- Yalnızca sentetik veya izinli belge kullan (`tests/rag_evals/corpus/`). Gerçek gizli veri asla.
- Beklenen cevabı alan uzmanı doğrulamadan "kesin referans" sayma; LLM ile üretilen etiketleri işaretle.

## Regresyon kuralı
Embedding, reranker, chunk boyutu, eşik (`min_coverage`) veya model değişince tüm kümeyi yeniden çalıştır; kritik metrik düşerse değişikliği birleştirme. Sonucu önceki sayılarla karşılaştırıp raporla.
