from pathlib import Path

from tests.conftest import CORPUS, H, upload

SART = Path(CORPUS, "sartname_abc42_revc.txt").read_bytes()
Q = {"question": "ABC-42 parçasının montaj toleransı nedir?"}


def test_no_acl_leakage_between_groups(client, users):
    d = upload(client, users["ali"], "s.txt", SART, groups="proje-a")
    r = client.post("/api/ask", headers=H(users["veli"]), json=Q).json()
    assert r["status"] == "denied" and not r["citations"]
    assert client.get(f"/api/documents/{d['doc_id']}", headers=H(users["veli"])).status_code == 404
    assert client.get(f"/api/documents/{d['doc_id']}/pages/1", headers=H(users["veli"])).status_code == 404
    assert client.get("/api/documents", headers=H(users["veli"])).json() == []


def test_clearance_level_enforced(client, users):
    upload(client, users["ali"], "s.txt", SART, classification=2, groups="proje-a,proje-b")
    low = client.post("/api/users", headers=H("admin-token"),
                      json={"username": "stajyer", "groups": ["proje-a"], "clearance": 1}).json()["token"]
    assert client.post("/api/ask", headers=H(low), json=Q).json()["status"] == "denied"


def test_revocation_takes_effect_immediately(client, users):
    d = upload(client, users["ali"], "s.txt", SART, groups="proje-a,proje-b")
    assert client.post("/api/ask", headers=H(users["veli"]), json=Q).json()["status"] == "answered"
    client.patch(f"/api/documents/{d['doc_id']}/acl", headers=H(users["ali"]), json={"groups": ["proje-a"]})
    assert client.post("/api/ask", headers=H(users["veli"]), json=Q).json()["status"] == "denied"
    client.delete(f"/api/documents/{d['doc_id']}", headers=H(users["ali"]))
    assert client.post("/api/ask", headers=H(users["ali"]), json=Q).json()["status"] == "denied"


def test_admin_role_does_not_grant_read_access(client, users):
    upload(client, users["ali"], "s.txt", SART, groups="proje-a")
    assert client.post("/api/ask", headers=H("admin-token"), json=Q).json()["status"] == "denied"


def test_unauthenticated_requests_rejected(client):
    assert client.post("/api/ask", json=Q).status_code == 401
    assert client.get("/api/documents", headers=H("yanlis")).status_code == 401


def test_cannot_classify_above_own_clearance(client, users):
    r = client.post("/api/documents", headers=H(users["ali"]), files={"file": ("a.txt", b"x" * 50)},
                    data={"classification": "5", "groups": "proje-a"})
    assert r.status_code == 403


def test_audit_chain_detects_tampering(client, users):
    upload(client, users["ali"], "s.txt", SART)
    assert client.get("/api/audit/verify", headers=H("admin-token")).json()["chain_valid"]
    import sqlite3
    with sqlite3.connect(client.settings.db_path) as c:
        c.execute("UPDATE audit SET detail='{}' WHERE id=1")
    assert not client.get("/api/audit/verify", headers=H("admin-token")).json()["chain_valid"]
