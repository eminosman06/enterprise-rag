from app.generation.verifier import verify
from app.retrieval.hybrid import Evidence


def ev(sid, text, doc="d1"):
    e = Evidence(sid, doc, 1, "x", 1, "", text)
    e.source_id = sid
    return e


E = [ev("S1", "ABC-42 montaj toleransı ±0,05 mm olarak belirtilmiştir.")]
ok = lambda _id: True  # noqa: E731


def test_accepts_supported_answer():
    assert verify("Montaj toleransı ±0,05 mm olarak belirtilmiştir. [S1]", E, ok).ok


def test_rejects_fabricated_number():
    v = verify("Montaj toleransı ±0,5 mm olarak belirtilmiştir. [S1]", E, ok)
    assert not v.ok and "sayı" in v.reasons[0]


def test_rejects_unknown_citation_and_missing_citation():
    assert not verify("Montaj toleransı belirtilmiştir. [S7]", E, ok).ok
    assert not verify("Montaj toleransı belirtilmiştir.", E, ok).ok


def test_rejects_when_authorization_lost():
    assert not verify("Montaj toleransı ±0,05 mm olarak belirtilmiştir. [S1]", E, lambda _i: False).ok
