"""Kimlik doğrulama + belge yetkisi (ABAC). Yetki kararını ASLA LLM vermez."""
from __future__ import annotations

import hashlib
import secrets
from dataclasses import dataclass, field
from typing import Any

from fastapi import Depends, HTTPException, Request

from .schemas import Principal
from .store import Store


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def create_user(store: Store, username: str, groups: list[str], clearance: int, is_admin: bool,
                token: str | None = None) -> str:
    token = token or secrets.token_urlsafe(32)
    store.add_user(username, hash_token(token), groups, clearance, is_admin)
    return token


def bootstrap_admin(store: Store, preset_token: str) -> str | None:
    """Hiç kullanıcı yoksa admin oluşturur. Üretilen token yalnızca bir kez döner."""
    if store.user_count() > 0:
        return None
    token = preset_token or secrets.token_urlsafe(32)
    create_user(store, "admin", ["genel"], 1, True, token)
    return None if preset_token else token


def get_principal(request: Request) -> Principal:
    header = request.headers.get("authorization", "")
    if not header.lower().startswith("bearer "):
        raise HTTPException(401, "Kimlik doğrulama gerekli")
    user = request.app.state.store.user_by_token_hash(hash_token(header[7:].strip()))
    if not user:
        raise HTTPException(401, "Geçersiz kimlik bilgisi")
    return Principal(username=user["username"], groups=user["groups"], clearance=user["clearance"],
                     is_admin=user["is_admin"])


def require_admin(p: Principal = Depends(get_principal)) -> Principal:
    if not p.is_admin:
        raise HTTPException(403, "Yönetici yetkisi gerekli")
    return p


# ---- belge yetkisi ----------------------------------------------------
def can_access(p: Principal, doc: dict[str, Any]) -> bool:
    """Bilmesi gerekenler ilkesi: gizlilik seviyesi YETERLİ ve (grup kesişimi VEYA sahip). Aksi: red.

    Yöneticilik okuma hakkı vermez. Boş grup listesi = yalnızca sahip (fail-closed).
    """
    if doc["status"] != "active" or p.clearance < doc["classification"]:
        return False
    return doc["owner"] == p.username or bool(set(doc["groups"]) & set(p.groups))


def can_manage(p: Principal, doc: dict[str, Any]) -> bool:
    return p.is_admin or doc["owner"] == p.username


@dataclass
class Scope:
    allowed_ids: list[str] = field(default_factory=list)

    @property
    def allowed(self) -> bool:
        return bool(self.allowed_ids)


def authorize_documents(store: Store, p: Principal, requested: list[str] | None) -> Scope:
    """Arama ÖNCESİ kapsam. İstenen ama erişilemeyen belgeler sessizce elenir (varlığı sızdırılmaz)."""
    docs = store.list_documents(active_only=True)
    ok = [d["doc_id"] for d in docs if can_access(p, d)]
    if requested is not None:
        ok = [i for i in ok if i in set(requested)]
    return Scope(allowed_ids=ok)
