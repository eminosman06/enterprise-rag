"""LLM yolu: modelin çıktısına güvenilmez; doğrulayıcı uydurmayı yakalar."""
from pathlib import Path

import pytest

from app.generation.llm import LLMClient
from tests.conftest import CORPUS, H, upload

SART = Path(CORPUS, "sartname_abc42_revc.txt").read_bytes()
Q = {"question": "ABC-42 parçasının montaj toleransı nedir?"}


@pytest.fixture
def llm_client(client, users, monkeypatch):
    upload(client, users["ali"], "s.txt", SART)
    monkeypatch.setattr(LLMClient, "enabled", property(lambda self: True))
    return client


def _fake(monkeypatch, text):
    monkeypatch.setattr(LLMClient, "generate", lambda self, q, ev: text)


def test_valid_llm_answer_is_accepted(llm_client, users, monkeypatch):
    _fake(monkeypatch, "ABC-42 montaj toleransı ±0,05 mm olarak belirtilmiştir. [S1]")
    r = llm_client.post("/api/ask", headers=H(users["ali"]), json=Q).json()
    assert r["status"] == "answered" and r["mode"] == "llm"


def test_hallucinated_value_is_blocked(llm_client, users, monkeypatch):
    _fake(monkeypatch, "ABC-42 montaj toleransı ±0,5 mm olarak belirtilmiştir. [S1]")
    r = llm_client.post("/api/ask", headers=H(users["ali"]), json=Q).json()
    assert r["status"] == "insufficient_evidence" and "0,5" not in r["answer"]


def test_fabricated_citation_is_blocked(llm_client, users, monkeypatch):
    _fake(monkeypatch, "ABC-42 montaj toleransı ±0,05 mm olarak belirtilmiştir. [S9]")
    assert llm_client.post("/api/ask", headers=H(users["ali"]), json=Q).json()["status"] == "insufficient_evidence"


def test_model_abstention_is_respected(llm_client, users, monkeypatch):
    _fake(monkeypatch, "YETERSIZ_KANIT")
    assert llm_client.post("/api/ask", headers=H(users["ali"]), json=Q).json()["status"] == "insufficient_evidence"


def test_llm_outage_falls_back_to_extractive(llm_client, users, monkeypatch):
    def boom(self, q, ev):
        raise ConnectionError("down")
    monkeypatch.setattr(LLMClient, "generate", boom)
    r = llm_client.post("/api/ask", headers=H(users["ali"]), json=Q).json()
    assert r["status"] == "answered" and r["mode"] == "extractive" and r["warnings"]
