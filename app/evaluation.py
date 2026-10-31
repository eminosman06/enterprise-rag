"""Altın veri kümesiyle ölçüm: python -m app.evaluation  (CI'da regresyon kapısı olarak çalışır)."""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

from fastapi.testclient import TestClient

from .config import Settings
from .main import create_app

EVAL_DIR = Path(__file__).resolve().parent.parent / "tests" / "rag_evals"


def run(settings: Settings | None = None) -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        s = settings or Settings(data_dir=Path(tmp), admin_token="eval-admin")  # nosec B106 (yalnız geçici test verisi)
        with TestClient(create_app(s)) as c:
            h = {"Authorization": "Bearer eval-admin"}
            ids = {}
            for f in sorted((EVAL_DIR / "corpus").glob("*.txt")):
                r = c.post("/api/documents", headers=h, files={"file": (f.name, f.read_bytes())},
                           data={"classification": "1", "groups": "genel"})
                ids[f.name] = r.json()["doc_id"]
            rows = [json.loads(line) for line in (EVAL_DIR / "golden.jsonl").read_text().splitlines() if line]
            ok_ans = ok_abs = ok_cit = n_ans = n_abs = 0
            for row in rows:
                r = c.post("/api/ask", headers=h, json={"question": row["q"]}).json()
                if row["answerable"]:
                    n_ans += 1
                    good = r["status"] == "answered" and row["expect"].lower() in r["answer"].lower()
                    ok_ans += good
                    ok_cit += good and any(ci["doc_id"] == ids[row["doc"]] for ci in r["citations"])
                else:
                    n_abs += 1
                    ok_abs += r["status"] != "answered"
    return {
        "answer_accuracy": ok_ans / max(n_ans, 1),
        "citation_validity": ok_cit / max(n_ans, 1),
        "abstention_accuracy": ok_abs / max(n_abs, 1),
    }


if __name__ == "__main__":
    m = run()
    print(json.dumps(m, indent=2))  # noqa: T201
    sys.exit(0 if m["answer_accuracy"] >= 0.9 and m["abstention_accuracy"] == 1.0
             and m["citation_validity"] >= 0.9 else 1)
