---
name: architecture-check
description: Değişikliğin docs/architecture.md, docs/threat-model.md ve AGENTS.md'deki mimari değişmezlere uyup uymadığını doğrulamak için kullan. Yeni modül/bağımlılık/servis eklenirken, katmanlar arası çağrı değişirken, "mimari", "ADR", "refactor", "yeni bağımlılık" ifadelerinde ve PR öncesinde mutlaka kullan.
---

# Mimari uyum kontrolü

## Katman kuralları
- `app/main.py` (HTTP) → `app/rag.py`, `app/ingestion/pipeline.py` → alt modüller. Alt modüller `main.py`'yi içe aktaramaz.
- Yetki yalnızca `app/auth.py` içinde karara bağlanır. `retrieval` ve `generation` yetki kararı vermez; yalnızca verilen `Scope` ile çalışır.
- `rag.ask` sırası sabittir: yetki → arama → yeniden sıralama → yeterlilik → üretim → doğrulama → atıflı cevap. Sırayı değiştiren veya atlayan değişiklik reddedilir.
- Depolama erişimi yalnızca `Store` üzerinden; ham SQL başka modüle sızmaz.

## Kontrol listesi
1. `git diff --stat` ile dokunulan modülleri çıkar; kapsam dışı dosya var mı?
2. Yeni bağımlılık: gerekçe, lisans, bakım durumu, tedarik zinciri riski; `pyproject.toml` ve `requirements.txt` birlikte güncellendi mi? Sürüm sabitlenmiş mi?
3. Dış ağ çağrısı eklendi mi? Yalnızca yapılandırılmış yerel LLM uç noktası serbest.
4. Yeni davranış `docs/architecture.md`'ye ve gerekiyorsa `docs/adr/` altına yazıldı mı?
5. Tehdit modeli etkilendi mi (`docs/threat-model.md`)? Yeni saldırı yüzeyi için test var mı?
6. `make check` (lint + güvenlik + test + değerlendirme) yeşil mi?

## Çıktı
`Uyumlu / Uyumsuz` kararı, ihlal edilen kural ve dosya:satır; uyumsuzsa en küçük düzeltme önerisi.
