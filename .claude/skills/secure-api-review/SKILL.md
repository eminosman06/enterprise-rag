---
name: secure-api-review
description: Bu projedeki API, yetkilendirme, yükleme ve belge erişimi kodunu güvenlik açısından incelemek için kullan. app/main.py, app/auth.py, app/store.py veya yeni bir endpoint değiştiğinde, "güvenlik incelemesi", "yetki kontrolü", "ACL", "sızıntı", "upload" ifadeleri geçtiğinde mutlaka bu skill'i uygula; kullanıcı açıkça istemese bile yetkiyle ilgili her değişiklikten sonra çalıştır.
---

# Güvenli API incelemesi

Amaç: yetkisiz veri erişimini, sızıntıyı ve kontrolsüz girdiyi değişiklik birleştirilmeden önce yakalamak.

## Adımlar
1. `git diff` ile değişen endpoint ve servisleri listele.
2. Her endpoint için aşağıdaki kontrol listesini işle; her madde için dosya:satır kanıtı yaz.
3. `ruff check .` ve `bandit -r app` çalıştır; yeni bulguyu açıkla veya düzelt (bastırmak için gerekçe şart).
4. `tests/security/` altına, bulduğun her açık için başarısız olan bir test ekle, sonra düzelt.

## Kontrol listesi
- Endpoint `Depends(auth.get_principal)` ya da `require_admin` kullanıyor mu? Anonim erişim yalnızca `/health` ve statik dosyalarda olmalı.
- Belge verisi okuyan her yol `auth.can_access` / `authorize_documents` üzerinden mi geçiyor? Yetki kararı LLM'e veya istemci verisine bırakılmamalı.
- Erişilemeyen belge için `404` dönüyor mu (varlığı sızdırmamak için `403` değil)?
- Yönetici rolü okuma hakkı veriyor mu? Vermemeli (bilmesi gerekenler ilkesi).
- Kaynak sayfa görüntüleme ve atıf anında yetki yeniden denetleniyor mu?
- Yükleme: boyut sınırı, uzantı beyaz listesi, sihirli bayt, karantina, SHA-256, arşiv şişirme.
- Dosya adı yalnızca metadata mı? Yol birleştirmede kullanıcı girdisi var mı?
- SQL yalnızca parametreli mi? f-string SQL'de yalnızca beyaz listeli sütun veya `?` üretimi olmalı.
- Loglara soru/yanıt metni, belge içeriği ya da token yazılıyor mu? Yazılmamalı.
- Cache, embedding ve yedekler iptal edilen belgeden temizleniyor mu?
- Hata durumunda sistem kapalı mı kalıyor (fail closed)?

## Çıktı biçimi
`Bulgu | Önem (Kritik/Yüksek/Orta/Düşük) | Kanıt (dosya:satır) | Öneri | Eklenen test`
Bulgu yoksa hangi maddelerin nasıl doğrulandığını yaz; "sorun yok" demekle yetinme.
