from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="RAG_", env_file=".env", extra="ignore")

    data_dir: Path = Path("data")
    admin_token: str = ""

    # Dosya kabulü
    max_upload_mb: int = 200
    max_pdf_pages: int = 5000
    allowed_extensions: tuple[str, ...] = (".pdf", ".txt", ".md", ".docx")

    # Ayrıştırma / parçalama
    parser_version: str = "pypdf-1"
    batch_pages: int = 25
    chunk_target_chars: int = 1200
    chunk_overlap_chars: int = 150
    min_page_chars: int = 30
    min_parsing_coverage: float = 0.9  # altında kalırsa belge 'needs_review' olur, aranamaz

    # Arama
    retrieval_top_k: int = 30
    rerank_top_n: int = 6
    min_coverage: float = 0.6  # sorgu terimlerinin kanıtta bulunma oranı
    min_dense_sim: float = 0.55
    embedding_backend: str = "none"  # none | sentence-transformers
    embedding_model: str = "BAAI/bge-m3"

    # Üretim
    llm_base_url: str = ""
    llm_model: str = ""
    llm_api_key: str = "EMPTY"
    llm_timeout_s: float = 60.0

    @property
    def db_path(self) -> Path:
        return self.data_dir / "rag.sqlite3"

    @property
    def files_dir(self) -> Path:
        return self.data_dir / "files"

    @property
    def quarantine_dir(self) -> Path:
        return self.data_dir / "quarantine"


@lru_cache
def get_settings() -> Settings:
    return Settings()
