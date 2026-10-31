from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app

CORPUS = "tests/rag_evals/corpus"


@pytest.fixture
def client(tmp_path):
    s = Settings(data_dir=tmp_path, admin_token="admin-token", min_page_chars=5)
    with TestClient(create_app(s)) as c:
        c.settings = s  # type: ignore[attr-defined]
        yield c


def H(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def users(client):
    """ali: proje-a (seviye 2), veli: proje-b (seviye 2)."""
    out = {}
    for name, grp in (("ali", ["proje-a"]), ("veli", ["proje-b"])):
        r = client.post("/api/users", headers=H("admin-token"),
                        json={"username": name, "groups": grp, "clearance": 2})
        out[name] = r.json()["token"]
    return out


def upload(client, token, filename, content: bytes, classification=1, groups="proje-a", **extra):
    r = client.post("/api/documents", headers=H(token), files={"file": (filename, content)},
                    data={"classification": str(classification), "groups": groups, **extra})
    assert r.status_code == 202, r.text
    return r.json()
