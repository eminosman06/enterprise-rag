# Enterprise RAG — güvenli, kaynak gösteren belge zekâsı

Yüklenen belgelere (PDF, DOCX, TXT, MD) dayanarak **yalnızca kanıtla** cevap veren, kullanıcı yetkisini arama öncesinde uygulayan,
cevabı doğrulayan ve kanıt yoksa **cevap vermeyen** bir RAG sistemidir. "Savunma Sanayii İçin Kurumsal RAG Sistemi" rehberinin çalışan çekirdeğidir.

## Hızlı başlangıç
```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
export RAG_ADMIN_TOKEN=degistir-beni        # boşsa ilk açılışta üretilip bir kez yazdırılır
make run                                    # http://127.0.0.1:8000
```
Tarayıcıda belirteci girin → belge yükleyin → soru sorun. Cevaptaki `[S1]` rozetine tıklayınca kaynak sayfa açılır.

Ek kullanıcı: `python -m app.cli create-user ali --groups proje-a --clearance 2`

## Yerel LLM (isteğe bağlı)
Yapılandırılmazsa sistem **doğrudan alıntı** moduyla çalışır (kanıttaki cümleler aynen, atıflı verilir; uydurma imkânsız).
OpenAI uyumlu bir yerel sunucu (vLLM, Ollama, llama.cpp) bağlamak için:
```bash
export RAG_LLM_BASE_URL=http://localhost:8001/v1
export RAG_LLM_MODEL=Qwen/Qwen2.5-7B-Instruct
```
Model çıktısı yine doğrulayıcıdan geçer; kanıtta olmayan sayı ya da geçersiz atıf varsa cevap reddedilir.
Anlamsal arama için: `pip install -e ".[embeddings]"` ve `RAG_EMBEDDING_BACKEND=sentence-transformers` (varsayılan model BGE-M3).

## API özeti
| Yöntem | Yol | Açıklama |
|---|---|---|
| POST | `/api/documents` | Yükle (`file`, `classification`, `groups`, ops. `replace_doc_id` ile yeni sürüm) |
| GET | `/api/documents` | Erişebildiğiniz belgeler ve işleme durumu |
| PATCH / DELETE | `/api/documents/{id}/acl` · `/api/documents/{id}` | Yetki güncelle / iptal et (anında etkili) |
| POST | `/api/documents/{id}/versions/{v}/approve` | (yönetici) `needs_review` sürümünü onayla |
| GET | `/api/documents/{id}/pages/{n}` | Kaynak sayfa (yetki yeniden denetlenir) |
| POST | `/api/ask` | `{question, document_ids?}` → atıflı cevap veya `insufficient_evidence` |
| POST | `/api/users` · GET `/api/audit/verify` | (yönetici) kullanıcı ekle · denetim zinciri doğrula |

## Tasarım özeti
- **Yetki modelden bağımsız**: gizlilik seviyesi + grup (ABAC), arama öncesi; yönetici ≠ okuma; boş grup = yalnızca sahip.
- **Doğrulama**: cümle başına atıf, cevaptaki her sayı kanıtta bulunmalı (0,05 ↔ 0,5 hatası yakalanır), atıf anında yetki yeniden kontrol.
- **Dayanıklı işleme**: sayfa checkpoint'i, idempotent chunk kimliği, kısmi indeks aranamaz, kapsam yetersizse `needs_review`.
- **Güvenlik**: sihirli bayt/boyut/zip oranı kontrolü, karantina, prompt injection'lı parçalar indekslenmez, hash zincirli denetim, cache yok.
- **Türkçe**: büyük/küçük `İ/ı` normalizasyonu, kaba kök bulma, `ABC-42`/`MIL-STD-810` tanımlayıcılarının korunması.

Ayrıntı: `docs/architecture.md`, `docs/threat-model.md`.

## Geliştirme: skill'ler, alt ajanlar ve MCP
| Konum | İçerik |
|---|---|
| `AGENTS.md` / `CLAUDE.md` | Kalıcı mühendislik kuralları ve değişmezler (Codex ve Claude Code ortak) |
| `.claude/skills/` | `secure-api-review`, `rag-evaluation`, `document-parser-test`, `architecture-check` |
| `.claude/agents/` | `independent-reviewer`, `security-agent`, `evaluation-agent` |
| `.mcp.json` | context7 (sürüm dokümantasyonu), git, filesystem (yalnızca repo), semgrep — **sürümleri sabit** |
| `.claude/settings.json` | İzinli komutlar; `.env`, `data/`, `curl`, `git push` engelli |

Gizli bir ortamda `npx`/`uvx` ile dış ağdan paket çekmek yerine bu paketleri iç aynadan sağlayın; context7 yerine yerel doküman aynası tercih edin.

## Doğrulama
```bash
make check      # ruff + bandit + pytest (31 test) + altın veri kümesi değerlendirmesi
```
`python -m app.evaluation` metrikleri (answer_accuracy, citation_validity, abstention_accuracy) yazdırır; eşik altında çıkış kodu 1 verir (CI kapısı).
Yalnızca **sentetik** belgeler kullanılır (`tests/rag_evals/corpus`). Gerçek gizli veriyi bu sisteme kurumsal onay olmadan yüklemeyin.

## Bilinen sınırlar
OCR yok (taranmış sayfalar işaretlenir), BM25 bellekte hesaplanır (pilot ölçeği), SSO/TLS/hız sınırı yok. Üretim geçiş yolu `docs/architecture.md` tablosunda.
