"""SQLite depolama: kullanıcılar, belge sürümleri, parçalar, zincirli denetim kaydı.

Üretimde PostgreSQL + OpenSearch ile değiştirilebilir; arayüz bilinçli olarak dar tutuldu.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(
  username TEXT PRIMARY KEY, token_hash TEXT UNIQUE NOT NULL, groups TEXT NOT NULL,
  clearance INTEGER NOT NULL, is_admin INTEGER NOT NULL, active INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS documents(
  doc_id TEXT NOT NULL, version INTEGER NOT NULL, name TEXT NOT NULL, sha256 TEXT NOT NULL,
  status TEXT NOT NULL, classification INTEGER NOT NULL, groups TEXT NOT NULL, owner TEXT NOT NULL,
  total_pages INTEGER NOT NULL DEFAULT 0, pages_done INTEGER NOT NULL DEFAULT 0,
  low_quality_pages TEXT NOT NULL DEFAULT '[]', suspicious_chunks INTEGER NOT NULL DEFAULT 0,
  parser_version TEXT NOT NULL DEFAULT '', file_path TEXT NOT NULL DEFAULT '',
  last_section TEXT NOT NULL DEFAULT '', error TEXT NOT NULL DEFAULT '',
  created_at REAL NOT NULL, updated_at REAL NOT NULL, PRIMARY KEY(doc_id, version));
CREATE TABLE IF NOT EXISTS chunks(
  chunk_id TEXT PRIMARY KEY, doc_id TEXT NOT NULL, version INTEGER NOT NULL, page INTEGER NOT NULL,
  section TEXT NOT NULL, text TEXT NOT NULL, tokens TEXT NOT NULL, content_hash TEXT NOT NULL,
  parser_version TEXT NOT NULL, vector BLOB);
CREATE INDEX IF NOT EXISTS idx_chunks_doc ON chunks(doc_id, version);
CREATE TABLE IF NOT EXISTS audit(
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL NOT NULL, actor TEXT NOT NULL, action TEXT NOT NULL,
  detail TEXT NOT NULL, prev_hash TEXT NOT NULL, hash TEXT NOT NULL);
"""

DOC_COLUMNS = {
    "status", "classification", "groups", "total_pages", "pages_done", "low_quality_pages",
    "suspicious_chunks", "parser_version", "file_path", "last_section", "error",
}
JSON_COLUMNS = {"groups", "low_quality_pages"}


class Store:
    def __init__(self, db_path: Path):
        self.db_path = db_path
        db_path.parent.mkdir(parents=True, exist_ok=True)
        with self.conn() as c:
            c.execute("PRAGMA journal_mode=WAL")
            c.executescript(SCHEMA)

    @contextmanager
    def conn(self) -> Iterator[sqlite3.Connection]:
        c = sqlite3.connect(self.db_path, timeout=30)
        c.row_factory = sqlite3.Row
        try:
            yield c
            c.commit()
        except Exception:
            c.rollback()
            raise
        finally:
            c.close()

    # ---- kullanıcılar -------------------------------------------------
    def add_user(self, username: str, token_hash: str, groups: list[str], clearance: int,
                 is_admin: bool) -> None:
        with self.conn() as c:
            c.execute(
                "INSERT INTO users(username, token_hash, groups, clearance, is_admin) VALUES(?,?,?,?,?)",
                (username, token_hash, json.dumps(groups), clearance, int(is_admin)),
            )

    def user_by_token_hash(self, token_hash: str) -> dict[str, Any] | None:
        with self.conn() as c:
            r = c.execute("SELECT * FROM users WHERE token_hash=? AND active=1", (token_hash,)).fetchone()
        if not r:
            return None
        d = dict(r)
        d["groups"] = json.loads(d["groups"])
        d["is_admin"] = bool(d["is_admin"])
        return d

    def user_count(self) -> int:
        with self.conn() as c:
            return c.execute("SELECT COUNT(*) FROM users").fetchone()[0]

    # ---- belgeler -----------------------------------------------------
    @staticmethod
    def _doc(r: sqlite3.Row | None) -> dict[str, Any] | None:
        if r is None:
            return None
        d = dict(r)
        for k in JSON_COLUMNS:
            d[k] = json.loads(d[k])
        return d

    def create_document(self, *, doc_id: str, version: int, name: str, sha256: str, status: str,
                        classification: int, groups: list[str], owner: str, file_path: str,
                        parser_version: str) -> None:
        now = time.time()
        with self.conn() as c:
            c.execute(
                """INSERT INTO documents(doc_id, version, name, sha256, status, classification, groups,
                   owner, file_path, parser_version, created_at, updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
                (doc_id, version, name, sha256, status, classification, json.dumps(groups), owner,
                 file_path, parser_version, now, now),
            )

    def get_document(self, doc_id: str, version: int | None = None) -> dict[str, Any] | None:
        q = "SELECT * FROM documents WHERE doc_id=?"
        args: list[Any] = [doc_id]
        if version is not None:
            q += " AND version=?"
            args.append(version)
        q += " ORDER BY version DESC LIMIT 1"
        with self.conn() as c:
            return self._doc(c.execute(q, args).fetchone())

    def list_documents(self, active_only: bool = False) -> list[dict[str, Any]]:
        """Her doc_id için en güncel satır (active_only ise yalnız aktif sürümler)."""
        q = """SELECT d.* FROM documents d JOIN (SELECT doc_id, MAX(version) v FROM documents {w} GROUP BY doc_id) m
               ON d.doc_id=m.doc_id AND d.version=m.v ORDER BY d.created_at DESC"""
        q = q.format(w="WHERE status='active'" if active_only else "")
        with self.conn() as c:
            return [self._doc(r) for r in c.execute(q).fetchall()]  # type: ignore[misc]

    def find_active_by_sha(self, sha256: str) -> dict[str, Any] | None:
        with self.conn() as c:
            return self._doc(
                c.execute("SELECT * FROM documents WHERE sha256=? AND status='active' LIMIT 1", (sha256,)).fetchone()
            )

    def update_document(self, doc_id: str, version: int, **fields: Any) -> None:
        bad = set(fields) - DOC_COLUMNS
        if bad:
            raise ValueError(f"izin verilmeyen sütun: {bad}")
        vals = [json.dumps(v) if k in JSON_COLUMNS else v for k, v in fields.items()]
        sets = ", ".join(f"{k}=?" for k in fields) + ", updated_at=?"
        with self.conn() as c:
            c.execute(f"UPDATE documents SET {sets} WHERE doc_id=? AND version=?",  # noqa: S608  # nosec B608
                      [*vals, time.time(), doc_id, version])

    def activate_version(self, doc_id: str, version: int) -> None:
        """Atomik geçiş: eski aktif sürüm 'superseded', yenisi 'active'."""
        with self.conn() as c:
            c.execute("UPDATE documents SET status='superseded', updated_at=? WHERE doc_id=? AND status='active'",
                      (time.time(), doc_id))
            c.execute("UPDATE documents SET status='active', updated_at=? WHERE doc_id=? AND version=?",
                      (time.time(), doc_id, version))

    def revoke_document(self, doc_id: str) -> None:
        with self.conn() as c:
            c.execute("UPDATE documents SET status='revoked', updated_at=? WHERE doc_id=?", (time.time(), doc_id))
            c.execute("DELETE FROM chunks WHERE doc_id=?", (doc_id,))

    # ---- parçalar -----------------------------------------------------
    def upsert_chunks(self, rows: list[dict[str, Any]]) -> None:
        """chunk_id deterministik olduğu için tekrar çalıştırma çift kayıt üretmez (idempotent)."""
        with self.conn() as c:
            c.executemany(
                """INSERT OR REPLACE INTO chunks(chunk_id, doc_id, version, page, section, text, tokens,
                   content_hash, parser_version, vector) VALUES(:chunk_id,:doc_id,:version,:page,:section,
                   :text,:tokens,:content_hash,:parser_version,:vector)""",
                rows,
            )

    def delete_chunks(self, doc_id: str, version: int) -> None:
        with self.conn() as c:
            c.execute("DELETE FROM chunks WHERE doc_id=? AND version=?", (doc_id, version))

    def count_chunks(self, doc_id: str, version: int) -> int:
        with self.conn() as c:
            row = c.execute("SELECT COUNT(*) FROM chunks WHERE doc_id=? AND version=?", (doc_id, version)).fetchone()
            return int(row[0])

    def active_chunks(self, doc_ids: list[str]) -> list[sqlite3.Row]:
        """YALNIZCA verilen (yetkili) belgelerin AKTİF sürümlerine ait parçalar."""
        if not doc_ids:
            return []
        ph = ",".join("?" * len(doc_ids))
        q = f"""SELECT c.*, d.name AS doc_name FROM chunks c JOIN documents d
                ON d.doc_id=c.doc_id AND d.version=c.version
                WHERE d.status='active' AND c.doc_id IN ({ph})"""  # noqa: S608  # nosec B608
        with self.conn() as c:
            return c.execute(q, doc_ids).fetchall()

    def page_chunks(self, doc_id: str, page: int) -> list[sqlite3.Row]:
        with self.conn() as c:
            return c.execute(
                """SELECT c.* FROM chunks c JOIN documents d ON d.doc_id=c.doc_id AND d.version=c.version
                   WHERE d.status='active' AND c.doc_id=? AND c.page=? ORDER BY c.chunk_id""",
                (doc_id, page),
            ).fetchall()

    # ---- denetim (hash zinciri) ---------------------------------------
    def audit(self, actor: str, action: str, detail: dict[str, Any] | None = None) -> None:
        detail_s = json.dumps(detail or {}, ensure_ascii=False, sort_keys=True)
        with self.conn() as c:
            c.execute("BEGIN IMMEDIATE")
            row = c.execute("SELECT hash FROM audit ORDER BY id DESC LIMIT 1").fetchone()
            prev = row["hash"] if row else "0" * 64
            ts = time.time()
            h = hashlib.sha256(f"{prev}|{ts}|{actor}|{action}|{detail_s}".encode()).hexdigest()
            c.execute("INSERT INTO audit(ts, actor, action, detail, prev_hash, hash) VALUES(?,?,?,?,?,?)",
                      (ts, actor, action, detail_s, prev, h))

    def verify_audit_chain(self) -> bool:
        prev = "0" * 64
        with self.conn() as c:
            for r in c.execute("SELECT * FROM audit ORDER BY id"):
                expect = hashlib.sha256(
                    f"{prev}|{r['ts']}|{r['actor']}|{r['action']}|{r['detail']}".encode()
                ).hexdigest()
                if r["prev_hash"] != prev or r["hash"] != expect:
                    return False
                prev = r["hash"]
        return True
