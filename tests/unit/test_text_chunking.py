from app.ingestion.chunking import chunk_pages
from app.ingestion.parsers import PageText
from app.text import normalize, tokenize


def test_turkish_normalization_and_identifiers():
    assert normalize("İSTANBUL ISI") == "istanbul isi"
    t = tokenize("MIL-STD-810 ve ABC-42")
    assert "mil-std-810" in t and "abc-42" in t and "ve" not in t


def test_stemming_matches_suffixed_forms():
    assert set(tokenize("toleransı")) & set(tokenize("tolerans"))


def test_chunks_keep_page_and_section():
    pages = [PageText(1, "1 Giriş\nMetin bir."), PageText(2, "Devam metni burada.")]
    chunks, last = chunk_pages(pages)
    assert [c.page for c in chunks] == [1, 2]
    assert chunks[1].section == "1 Giriş" and last == "1 Giriş"


def test_long_text_is_split_without_crossing_pages():
    body = "\n".join(f"Satır {i} " + "x" * 80 for i in range(100))
    chunks, _ = chunk_pages([PageText(3, body)], target=500)
    assert len(chunks) > 5 and all(c.page == 3 and len(c.text) < 1500 for c in chunks)
