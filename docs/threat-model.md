# Tehdit modeli (özet)

| # | Tehdit | Önlem | Test |
|---|---|---|---|
| T1 | Yetkisiz kullanıcı başka projenin belgesini görür | Arama öncesi ABAC kapsamı; 404; yönetici ≠ okuma | `tests/security/test_authorization.py` |
| T2 | Yetki iptalinden sonra erişim | Yetki her istekte hesaplanır; cevap cache'i yok; iptalde parçalar silinir | `test_revocation_takes_effect_immediately` |
| T3 | Belge içinde prompt injection | Enjeksiyon kalıplı parça indekslenmez; kanıt "veri" bloğunda, etiket kaçışı engelli; çıktı doğrulanır | `test_prompt_injection.py` |
| T4 | Uydurma / yanlış sayı | Atıf backend'de eşlenir; sayı kanıtta yoksa red; yetersiz kanıtta cevap yok | `test_verifier.py`, `rag_evals` |
| T5 | Zararlı / şişirilmiş dosya | Uzantı + sihirli bayt, boyut, zip oranı, sayfa sınırı, karantina | `test_rejects_fake_pdf_and_bad_extension` |
| T6 | Denetim kaydı kurcalama | SHA-256 hash zinciri; `/api/audit/verify` | `test_audit_chain_detects_tampering` |
| T7 | Çökme sonrası bozuk indeks | Checkpoint, idempotent id, aktifleştirme yalnızca doğrulanınca | `tests/resilience` |
| T8 | Loglardan gizli bilgi sızması | Soru yalnızca özet (SHA-256, uzunluk) loglanır | `rag.py::_audit` |
| T9 | Dış ağa veri çıkışı | LLM yalnızca yapılandırılmış yerel uç nokta; compose'ta `internal` ağ | — (dağıtım denetimi) |
| T10 | Ajan / MCP tedarik zinciri | `.mcp.json` sürümleri sabit, minimum yetki, `settings.json` deny listesi | — (inceleme) |

## Pilotta kapsanmayanlar (üretim öncesi zorunlu)
SSO/MFA, TLS/mTLS, istek hız sınırlama, şifreli depolama ve anahtar yönetimi, yedeklerin yetki iptalini izlemesi,
sızma testi, kurumun güvenlik birimi onayı.
