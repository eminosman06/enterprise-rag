from app.config import Settings
from app.ingestion import pipeline
from app.store import Store


def _make(tmp_path):
    s = Settings(data_dir=tmp_path, batch_pages=2, min_page_chars=5)
    store = Store(s.db_path)
    f = tmp_path / "d.txt"
    f.write_text("\f".join(f"Sayfa {i} içeriği: parça P{i}-00 için tolerans değeri tanımlıdır." for i in range(1, 7)))
    store.create_document(doc_id="d1", version=1, name="d.txt", sha256="x", status="processing",
                          classification=0, groups=["g"], owner="u", file_path=str(f), parser_version="t")
    return s, store


def test_crash_then_resume_has_no_duplicates_and_stays_unsearchable(tmp_path):
    s, store = _make(tmp_path)
    assert pipeline.ingest(store, s, None, "d1", 1, fail_after_pages=3) == "failed"
    d = store.get_document("d1", 1)
    assert d["pages_done"] >= 2 and d["status"] == "failed"
    assert store.active_chunks(["d1"]) == []  # kısmi indeks aranamaz
    partial = store.count_chunks("d1", 1)
    assert pipeline.ingest(store, s, None, "d1", 1) == "active"
    assert store.count_chunks("d1", 1) == 6 and 0 < partial < 6
    pages = [r["page"] for r in store.active_chunks(["d1"])]
    assert sorted(pages) == [1, 2, 3, 4, 5, 6]


def test_low_coverage_goes_to_review_not_active(tmp_path):
    s = Settings(data_dir=tmp_path, min_page_chars=20)
    store = Store(s.db_path)
    f = tmp_path / "scan.txt"
    f.write_text("\f".join(["x", "y", "z", "Tek sayfada yeterli uzunlukta gerçek metin var."]))
    store.create_document(doc_id="d2", version=1, name="scan.txt", sha256="y", status="processing",
                          classification=0, groups=["g"], owner="u", file_path=str(f), parser_version="t")
    assert pipeline.ingest(store, s, None, "d2", 1) == "needs_review"
    assert store.active_chunks(["d2"]) == []
