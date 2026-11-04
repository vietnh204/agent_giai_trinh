"""Application configuration — reads environment variables via python-dotenv.

Copy ``.env.example`` to ``.env`` and fill in real values before running.
All NVIDIA NIM model IDs come from ``.env`` so the backend can switch models
without code changes.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv
from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


# Load .env automatically when this module is imported.
load_dotenv()


class Settings(BaseSettings):
    """Runtime configuration sourced from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ── NVIDIA NIM API ──────────────────────────────────────────────────
    nvidia_api_key: str = Field(default="", description="NVIDIA NIM API key")
    nvidia_base_url: str = Field(
        default="https://integrate.api.nvidia.com",
        description="NIM base URL for chat/completions/embeddings (cloud or on-prem)",
    )
    nim_retrieval_base_url: str = Field(
        default="https://ai.api.nvidia.com",
        description="NIM Retrieval base URL for parse/rerank models",
    )

    # Nemotron 3.5 model IDs (per docs/workflow.md §9)
    # Kiểm tra model ID hợp lệ tại https://integrate.api.nvidia.com/v1/models
    nim_model_parse: str = Field(
        default="nvidia/nemotron-3.5-parse",
        description="Document/OCR parse model",
    )
    nim_model_embed: str = Field(
        default="nvidia/nemotron-3.5-embed-8b",
        description="Embedding model for RAG",
    )
    nim_model_rerank: str = Field(
        default="nvidia/nemotron-3.5-rerank-8b",
        description="Reranking model for RAG (may require on-prem NIM)",
    )
    nim_model_vlm: str = Field(
        default="nvidia/nemotron-3.5-super-vl-120b-a12b",
        description="Vision-language model for image evidence",
    )
    nim_model_agent: str = Field(
        default="nvidia/nemotron-3-super-120b-a12b",
        description="Text agent for reasoning / tool use",
    )

    # Inference parameters
    nim_temperature: float = Field(default=0.2)
    nim_top_p: float = Field(default=0.95)
    nim_max_tokens: int = Field(default=4096)
    nim_reasoning_budget: int = Field(default=16384)
    nim_enable_thinking: bool = Field(default=True)

    # ── NIM on-prem (optional) ──────────────────────────────────────────
    ngc_api_key: str = Field(default="")
    local_nim_cache: str = Field(default="./.nim_cache")
    nim_model_profile: str | None = Field(default=None)
    nvidia_driver_capabilities: str = Field(default="compute,utility,video")

    # ── Backend API ─────────────────────────────────────────────────────
    backend_host: str = Field(default="127.0.0.1")
    backend_port: int = Field(default=8001)
    backend_workers: int = Field(default=1)

    session_secret_key: str = Field(default="", description="Session cookie signing key")
    session_cookie_name: str = Field(default="session")
    session_max_age_seconds: int = Field(default=3600)

    max_upload_size_mb: int = Field(default=10)
    max_files_per_case: int = Field(default=5)
    allowed_upload_types: str = Field(default="image/jpeg,image/png,application/pdf")

    # ── Database ────────────────────────────────────────────────────────
    database_url: str = Field(default="sqlite:///./data/app.db")

    # ── RAG / Retrieval ─────────────────────────────────────────────────
    rag_top_k: int = Field(default=5)
    rag_chunk_size: int = Field(default=300)
    rag_chunk_overlap: int = Field(default=50)
    rag_no_answer_threshold: float = Field(default=0.40)

    # ── Logging / security ──────────────────────────────────────────────
    log_level: str = Field(default="INFO")
    log_redact_headers: bool = Field(default=True)

    # ── WebView / bridge ────────────────────────────────────────────────
    bridge_version: str = Field(default="1.0")
    bridge_request_id_prefix: str = Field(default="DEMO_BR")
    allowed_bridge_origins: str = Field(default="http://127.0.0.1:8000,https://127.0.0.1:8001")

    # ── Environment ─────────────────────────────────────────────────────
    app_env: str = Field(default="development")
    python_unbuffered: str = Field(default="1")

    @field_validator("nvidia_api_key")
    @classmethod
    def _warn_missing_api_key(cls, v: str) -> str:
        if not v:
            # Do not raise — baseline can still run without NIM.
            return v
        return v


@lru_cache()
def get_settings() -> Settings:
    """Cached settings singleton."""
    return Settings()


__all__ = ["Settings", "get_settings"]
