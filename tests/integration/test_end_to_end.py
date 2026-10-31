from pathlib import Path

from tests.conftest import CORPUS, H, upload

SART = Path(CORPUS, "sartname_abc42_revc.txt").read_bytes()


def test_upload_and_cited_answer(client, users):
    d = upload(client, users["ali"], "sartname.txt", SART)
    assert client.get(f"/api/documents/{d['doc_id']}", headers=H(users["ali"])).json()["status"] == "active"
    r = client.post("/api/ask", headers=H(users["ali"]),
                    json={"question": "ABC-42 parçasının montaj toleransı nedir?"}).json()
    assert r["status"] == "answered"
    assert "0,05" in r["answer"]
    assert r["citations"][0]["document"] == "sartname.txt"
    assert r["citations"][0]["page"] >= 1


def test_abstains_when_evidence_missing(client, users):
    upload(client, users["ali"], "sartname.txt", SART)
    r = client.post("/api/ask", headers=H(users["ali"]),
                    json={"question": "XYZ-99 parçasının kaynak sıcaklığı nedir?"}).json()
    assert r["status"] == "insufficient_evidence"
    assert not r["citations"]


def test_duplicate_upload_is_idempotent(client, users):
    a = upload(client, users["ali"], "s.txt", SART)
    b = upload(client, users["ali"], "s.txt", SART)
    assert b["duplicate"] and b["doc_id"] == a["doc_id"]


def test_new_version_supersedes_old(client, users):
    a = upload(client, users["ali"], "s.txt", SART)
    new = SART.replace(b"0,05", b"0,08")
    b = upload(client, users["ali"], "s.txt", new, replace_doc_id=a["doc_id"])
    assert b["version"] == 2
    r = client.post("/api/ask", headers=H(users["ali"]),
                    json={"question": "ABC-42 montaj toleransı nedir?"}).json()
    assert "0,08" in r["answer"] and "0,05" not in r["answer"]
    assert r["citations"][0]["version"] == 2


def test_rejects_fake_pdf_and_bad_extension(client, users):
    r = client.post("/api/documents", headers=H(users["ali"]),
                    files={"file": ("x.pdf", b"not a pdf at all")}, data={"groups": "proje-a"})
    assert r.status_code == 422
    r = client.post("/api/documents", headers=H(users["ali"]),
                    files={"file": ("x.exe", b"MZ")}, data={"groups": "proje-a"})
    assert r.status_code == 415


def test_real_pdf_with_page_citation(client, users, tmp_path):
    from reportlab.pdfgen import canvas

    p = tmp_path / "t.pdf"
    c = canvas.Canvas(str(p))
    c.drawString(72, 750, "Sayfa bir giris metni ve genel aciklamalar burada yer alir.")
    c.showPage()
    c.drawString(72, 750, "7.2 Montaj")
    c.drawString(72, 730, "ABC-42 montaj toleransi 0,05 mm olarak belirtilmistir.")
    c.save()
    upload(client, users["ali"], "t.pdf", p.read_bytes())
    r = client.post("/api/ask", headers=H(users["ali"]),
                    json={"question": "ABC-42 montaj toleransı nedir?"}).json()
    assert r["status"] == "answered"
    assert r["citations"][0]["page"] == 2
