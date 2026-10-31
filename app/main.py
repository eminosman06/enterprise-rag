"""FastAPI uygulaması: yükleme, belge yönetimi, kaynaklı soru-cevap."""
from __future__ import annotations

import hashlib
import logging
import shutil
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import (
    BackgroundTasks,
    Depends,
    FastAPI,
    File,
    Form,
    HTTPException,
    Request,
    UploadFile,
)
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from . import auth
from .config import Settings, get_settings
from .generation.llm import LLMClient
from .ingestion import pipeline
from .ingestion.parsers import ParseError, validate_upload
from .rag import RagService
from .retrieval.embeddings import get_embedder
from .retrieval.hybrid import HybridRetriever
from .schemas import AclUpdate, AnswerResponse, AskRequest, Principal, UserCreate
from .store import Store

log = logging.getLogger("rag.api")
STATIC = Path(__file__).parent / "static"
CHUNK = 1024 * 1024


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        for d in (settings.data_dir, settings.files_dir, settings.quarantine_dir):
            d.mkdir(parents=True, exist_ok=True)
        store = Store(settings.db_path)
        embedder = get_embedder(settings)
        app.state.settings, app.state.store, app.state.embedder = settings, store, embedder
        app.state.rag = RagService(store, settings, HybridRetriever(store, settings, embedder),
                                   LLMClient(settings))
        token = auth.bootstrap_admin(store, settings.admin_token)
        if token:
            print(f"\n*** İlk yönetici belirteci (bir kez gösterilir): {token}\n")  # noqa: T201
        yield

    app = FastAPI(title="Enterprise RAG", version="0.1.0", lifespan=lifespan)

    def st(request: Request) -> Store:
        return request.app.state.store

    # ---- sağlık / kimlik ------------------------------------------------
    @app.get("/health")
    def health(request: Request) -> dict:
        return {"status": "ok", "llm": request.app.state.rag.llm.enabled,
                "embeddings": request.app.state.embedder is not None}

    @app.get("/api/me")
    def me(p: Principal = Depends(auth.get_principal)) -> Principal:
        return p

    @app.post("/api/users", status_code=201)
    def add_user(body: UserCreate, request: Request, admin: Principal = Depends(auth.require_admin)) -> dict:
        try:
            token = auth.create_user(st(request), body.username, body.groups, body.clearance, body.is_admin)
        except Exception as exc:
            raise HTTPException(409, "Kullanıcı zaten var") from exc
        st(request).audit(admin.username, "user_created", {"user": body.username})
        return {"username": body.username, "token": token}

    # ---- belgeler -------------------------------------------------------
    @app.post("/api/documents", status_code=202)
    async def upload(request: Request, background: BackgroundTasks, file: UploadFile = File(...),
                     classification: int = Form(0, ge=0, le=5), groups: str = Form(""),
                     replace_doc_id: str | None = Form(None),
                     p: Principal = Depends(auth.get_principal)) -> dict:
        store = st(request)
        if classification > p.clearance:
            raise HTTPException(403, "Kendi yetki seviyenizin üstünde sınıflandırma veremezsiniz")
        name = Path(file.filename or "belge").name[:200]
        ext = Path(name).suffix.lower()
        if ext not in settings.allowed_extensions:
            raise HTTPException(415, f"Desteklenmeyen dosya türü: {ext or '?'}")

        # 1) karantinaya akıt (boyut sınırı + SHA-256)
        qpath = settings.quarantine_dir / f"{uuid.uuid4().hex}{ext}"
        h, size, limit = hashlib.sha256(), 0, settings.max_upload_mb * CHUNK
        with qpath.open("wb") as out:
            while chunk := await file.read(CHUNK):
                size += len(chunk)
                if size > limit:
                    out.close()
                    qpath.unlink(missing_ok=True)
                    raise HTTPException(413, f"Dosya {settings.max_upload_mb} MB sınırını aşıyor")
                h.update(chunk)
                out.write(chunk)
        sha = h.hexdigest()

        try:
            validate_upload(qpath, ext, settings.max_pdf_pages)
        except ParseError as exc:
            qpath.unlink(missing_ok=True)
            store.audit(p.username, "upload_rejected", {"name": name, "reason": str(exc)})
            raise HTTPException(422, str(exc)) from exc

        # 2) sürüm / tekrar kontrolü (idempotent yükleme)
        dup = store.find_active_by_sha(sha)
        if dup and auth.can_manage(p, dup):
            qpath.unlink(missing_ok=True)
            return {"doc_id": dup["doc_id"], "version": dup["version"], "status": dup["status"],
                    "duplicate": True}
        if replace_doc_id:
            cur = store.get_document(replace_doc_id)
            if not cur or not auth.can_manage(p, cur):
                qpath.unlink(missing_ok=True)
                raise HTTPException(404, "Belge bulunamadı")
            doc_id, version = replace_doc_id, cur["version"] + 1
        else:
            doc_id, version = uuid.uuid4().hex[:12], 1

        dest = settings.files_dir / doc_id / f"v{version}" / f"original{ext}"
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(qpath), dest)
        glist = [g.strip() for g in groups.split(",") if g.strip()]
        store.create_document(doc_id=doc_id, version=version, name=name, sha256=sha, status="processing",
                              classification=classification, groups=glist, owner=p.username,
                              file_path=str(dest), parser_version=settings.parser_version)
        store.audit(p.username, "upload_accepted", {"doc_id": doc_id, "version": version, "sha256": sha})
        background.add_task(pipeline.ingest, store, settings, request.app.state.embedder, doc_id, version)
        return {"doc_id": doc_id, "version": version, "status": "processing", "duplicate": False}

    def _view(d: dict) -> dict:
        keys = ("doc_id", "version", "name", "status", "classification", "groups", "owner", "total_pages",
                "pages_done", "low_quality_pages", "suspicious_chunks", "error", "created_at")
        return {k: d[k] for k in keys}

    @app.get("/api/documents")
    def list_documents(request: Request, p: Principal = Depends(auth.get_principal)) -> list[dict]:
        out = []
        for d in st(request).list_documents():
            if auth.can_access(p, d) or auth.can_manage(p, d):
                out.append(_view(d))
        return out

    def _manageable(request: Request, doc_id: str, p: Principal) -> dict:
        d = st(request).get_document(doc_id)
        if not d or not (auth.can_manage(p, d) or auth.can_access(p, d)):
            raise HTTPException(404, "Belge bulunamadı")
        return d

    @app.get("/api/documents/{doc_id}")
    def get_document(doc_id: str, request: Request, p: Principal = Depends(auth.get_principal)) -> dict:
        return _view(_manageable(request, doc_id, p))

    @app.patch("/api/documents/{doc_id}/acl")
    def update_acl(doc_id: str, body: AclUpdate, request: Request,
                   p: Principal = Depends(auth.get_principal)) -> dict:
        d = _manageable(request, doc_id, p)
        if not auth.can_manage(p, d):
            raise HTTPException(403, "Yetkiniz yok")
        fields = {}
        if body.groups is not None:
            fields["groups"] = body.groups
        if body.classification is not None:
            fields["classification"] = body.classification
        for v in range(1, d["version"] + 1):
            if st(request).get_document(doc_id, v):
                st(request).update_document(doc_id, v, **fields)
        st(request).audit(p.username, "acl_updated", {"doc_id": doc_id, **fields})
        return {"ok": True}  # sonraki sorguda hemen etkili: yetki her istekte yeniden hesaplanır

    @app.delete("/api/documents/{doc_id}")
    def revoke(doc_id: str, request: Request, p: Principal = Depends(auth.get_principal)) -> dict:
        d = _manageable(request, doc_id, p)
        if not auth.can_manage(p, d):
            raise HTTPException(403, "Yetkiniz yok")
        st(request).revoke_document(doc_id)
        st(request).audit(p.username, "document_revoked", {"doc_id": doc_id})
        return {"ok": True}

    @app.post("/api/documents/{doc_id}/versions/{version}/approve")
    def approve(doc_id: str, version: int, request: Request,
                admin: Principal = Depends(auth.require_admin)) -> dict:
        d = st(request).get_document(doc_id, version)
        if not d or d["status"] != "needs_review":
            raise HTTPException(409, "Yalnızca 'needs_review' durumundaki sürüm onaylanabilir")
        pipeline.approve_review(st(request), doc_id, version)
        st(request).audit(admin.username, "review_approved", {"doc_id": doc_id, "version": version})
        return {"ok": True}

    @app.get("/api/documents/{doc_id}/pages/{page}")
    def source_page(doc_id: str, page: int, request: Request,
                    p: Principal = Depends(auth.get_principal)) -> dict:
        d = st(request).get_document(doc_id)
        if not d or not auth.can_access(p, d):  # kaynak görüntülemede yetki yeniden denetlenir
            raise HTTPException(404, "Kaynak bulunamadı")
        chunks = st(request).page_chunks(doc_id, page)
        st(request).audit(p.username, "source_viewed", {"doc_id": doc_id, "page": page})
        return {"document": d["name"], "version": d["version"], "page": page,
                "text": "\n\n".join(c["text"] for c in chunks)}

    # ---- soru-cevap -----------------------------------------------------
    @app.post("/api/ask")
    def ask(body: AskRequest, request: Request, p: Principal = Depends(auth.get_principal)) -> AnswerResponse:
        return request.app.state.rag.ask(p, body.question, body.document_ids)

    @app.get("/api/audit/verify")
    def audit_verify(request: Request, _: Principal = Depends(auth.require_admin)) -> dict:
        return {"chain_valid": st(request).verify_audit_chain()}

    app.mount("/static", StaticFiles(directory=STATIC), name="static")

    @app.get("/", include_in_schema=False)
    def index() -> FileResponse:
        return FileResponse(STATIC / "index.html")

    return app

