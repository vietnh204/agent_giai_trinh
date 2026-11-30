"""Application configuration — reads environment variables via python-dotenv.

Copy ``.env.example`` to ``.env`` and fill in real values before running.
All NVIDIA NIM model IDs come from ``.env`` so the backend can switch models
without code changes.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

try:
    import truststore
    truststore.inject_into_ssl()
except Exception:
    pass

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
    nim_base_url_vlm: str | None = Field(
        default=None,
        description="Base URL riêng cho mô hình VLM (tùy chọn). Nếu để trống, dùng nvidia_base_url.",
    )
    nim_retrieval_base_url: str = Field(
        default="https://ai.api.nvidia.com",
        description="NIM Retrieval base URL for parse/rerank models",
    )
    

    ocr_adapter: str = Field(
        default="auto",
        description="mock | parse | vlm | fallback (Parse trước, ảnh không có chữ thì VLM). auto = fallback khi có NVIDIA_API_KEY, ngược lại mock.",
    )

    # Nemotron 3.5 model IDs (per docs/workflow.md §9)
    # Kiểm tra model ID hợp lệ tại https://integrate.api.nvidia.com/v1/models
    nim_model_parse: str = Field(
        default="nvidia/nemotron-3.5-parse",
        description="Document/OCR parse model",
    )
    nim_model_embed: str = Field(
        default="nvidia/nemotron-3.5-embed-1b",
        description="Embedding model for RAG",
    )
    ssl_verify: bool = Field(
        default=True,
        description="Xác thực chứng chỉ SSL khi gọi API bên ngoài. Đặt False nếu mạng nội bộ/proxy gây lỗi SSL certificate verify failed.",
    )
    enable_nim_embeddings: bool = Field(
        default=False,
        description="Bật gọi API NVIDIA NIM Embeddings từ xa. Mặc định False để dùng vector nội bộ cực nhanh và tránh lỗi timeout mạng/SSL.",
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
        default="nvidia/nemotron-3.5-super-vl-120b-a12b",
        description="Text agent for reasoning / tool use",
    )
    nim_model_decomposer: str = Field(
        default="z-ai/glm-5.3-flash",
        description="Lightweight LLM for query decomposition / sub-question splitting",
    )

    # Inference parameters
    nim_temperature: float = Field(default=0.2)
    nim_top_p: float = Field(default=0.95)
    nim_max_tokens: int = Field(default=8192)
    nim_reasoning_budget: int = Field(default=16384)
    nim_enable_thinking: bool = Field(default=True)

    # ── LLM Provider & DeepSeek API ─────────────────────────────────────
    llm_provider: str = Field(
        default="nvidia",
        description="deepseek | nvidia (tự động chuyển sang NVIDIA NIM nếu DeepSeek không có hoặc lỗi)",
    )
    deepseek_api_key: str = Field(default="", description="DeepSeek API Key")
    deepseek_base_url: str = Field(default="https://api.deepseek.com", description="DeepSeek API Base URL")
    deepseek_model: str = Field(default="deepseek-chat", description="deepseek-chat | deepseek-reasoner")
    judge_provider: str = Field(default="deepseek", description="Model của agent judge: deepseek | nvidia (NIM VLM, nemotron)")
    judge_deepseek_model: str = Field(default="deepseek-reasoner", description="Model DeepSeek khi JUDGE_PROVIDER=deepseek")
    llm_fallback_status_codes: list[int] = Field(
        default=[429, 408, 500, 502, 503, 504, 400, 401, 403, 404],
        description="Danh sách mã HTTP (bao gồm 429 Rate Limit) kích hoạt fallback sang NIM ngay lập tức",
    )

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
    demo_user_password: str = Field(default="", description="Password for seeded synthetic users; empty = do not seed users")

    max_upload_size_mb: int = Field(default=10)
    max_files_per_case: int = Field(default=5)
    allowed_upload_types: str = Field(default="image/jpeg,image/png,application/pdf")

    # ── Database & Paths ────────────────────────────────────────────────
    database_url: str = Field(default="sqlite:///./data/app.db")
    data_dir: Path = Field(default=Path("./data/synthetic_100"), description="Default data directory path")
    evidence_dir: Path = Field(default=Path("./data/synthetic_100/evidence"), description="Evidence storage directory")

    # ── Vector DB / In-memory Store ─────────────────────────────────────
    vector_store_type: str = Field(default="in_memory", description="in_memory | sqlite_vec | qdrant")
    vector_dimension: int = Field(default=2048, description="Dimension of nemotron-3.5-embed-1b")
    vector_index_path: str = Field(default="./data/vector_store", description="Vector index persistence path")

    # ── Chatbot RAG (Driver Policy & Appeal Q&A) ────────────────────────
    enable_query_decomposition: bool = Field(default=True, description="Enable sub-question splitting for compound queries")
    max_sub_queries: int = Field(default=2, description="Max sub-questions from decomposition (strict limit: 2)")
    chatbot_subquery_duplicate_threshold: float = Field(
        default=0.82,
        description="Cosine similarity threshold to filter duplicate context sub-queries (>= 0.82)",
    )
    chatbot_subquery_spam_threshold: float = Field(
        default=0.15,
        description="Minimum cosine similarity against domain context to filter out spam/off-topic sub-queries",
    )
    chatbot_dedup_similarity_threshold: float = Field(default=0.85, description="Text similarity threshold for deduplication (0.85)")
    chatbot_score_cutoff: float = Field(default=0.85, description="Score cutoff threshold to prune low-relevance tangential chunks")
    chatbot_retriever_candidates: int = Field(default=15, description="Initial candidate count from hybrid search (15 sau khi đo: xem scripts/measure_candidates.py)")
    chatbot_reranker_top_k: int = Field(default=4, description="Top chunks kept after cross-encoder rerank (3-5)")
    chatbot_reranker_threshold: float = Field(default=0.45, description="Minimum rerank score to consider relevant")
    chatbot_max_history_turns: int = Field(default=6, description="Max conversation turns to keep in context")
    chatbot_temperature: float = Field(default=0.3, description="Temperature for driver chatbot responses")
    chatbot_warm_index: bool = Field(
        default=True,
        description="Nạp sẵn index policy khi khởi động backend; tắt trong test để không gọi NIM",
    )

    # ── Assessment RAG (Audit Agent & Fact-Checking) ────────────────────
    rag_top_k: int = Field(default=5)
    rag_chunk_size: int = Field(default=300)
    rag_chunk_overlap: int = Field(default=50)
    rag_no_answer_threshold: float = Field(default=0.40)
    assessment_retriever_candidates: int = Field(default=25, description="Initial candidate count for assessment RAG")
    assessment_reranker_top_k: int = Field(default=5, description="Top reranked chunks for assessment")
    assessment_reranker_threshold: float = Field(default=0.50, description="Confidence threshold for assessment facts")

    # ── Logging / security ──────────────────────────────────────────────
    log_level: str = Field(default="INFO")
    log_redact_headers: bool = Field(default=True)

    # ── Langfuse observability (agent & LLM call tracing) ─────────────────
    # Free to self-host; keys are loaded from the environment (``.env`` via
    # python-dotenv in this module). This field block never reads ``.env``
    # directly. Set LANGFUSE_HOST=https://jp.cloud.langfuse.com to use the JP
    # cloud region, or self-host and point LANGFUSE_HOST at your own instance.
    langfuse_public_key: str = Field(
        default="", description="Langfuse public key (env: LANGFUSE_PUBLIC_KEY)"
    )
    langfuse_secret_key: str = Field(
        default="", description="Langfuse secret key (env: LANGFUSE_SECRET_KEY)"
    )
    langfuse_host: str = Field(
        default="https://jp.cloud.langfuse.com",
        description="Langfuse base URL (env: LANGFUSE_HOST)",
    )
    langfuse_enabled: bool = Field(
        default=False,
        description="Enable Langfuse tracing (env: LANGFUSE_ENABLED)",
    )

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
