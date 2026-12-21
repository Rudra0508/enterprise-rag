# src/enterprise_rag/core/config.py
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: str = "development"
    secret_key: str
    database_url: str
    redis_url: str
    qdrant_url: str
    smtp_host: str = "localhost"
    smtp_port: int = 1025

    email_from: str = "no-reply@enterprise-rag.local"
    frontend_url: str = "http://localhost:3000"

    # Access token / sessions
    access_token_minutes: int = 15
    refresh_token_days: int = 7
    cookie_secure: bool = False  # set COOKIE_SECURE=true when served over HTTPS

    # OTP
    otp_ttl_seconds: int = 600
    otp_max_attempts: int = 5
    otp_resend_cooldown_seconds: int = 60
    otp_max_per_hour: int = 5

    # Login protection
    max_failed_logins: int = 5
    lockout_minutes: int = 15
    auth_rate_limit_per_minute: int = 10

    # Password reset
    reset_token_ttl_seconds: int = 1800
    reset_cooldown_seconds: int = 60

    # Workspaces
    max_workspaces_per_user: int = 10

    # Documents and ingestion
    upload_dir: str = "uploads_data"
    max_upload_mb: int = 20
    chunk_size: int = 1000  # characters
    chunk_overlap: int = 150
    embedding_model: str = "BAAI/bge-small-en-v1.5"
    qdrant_collection: str = "document_chunks_v2"  # v2 = dense + keyword vectors
    sparse_model: str = "Qdrant/bm25"
    hybrid_candidates: int = 20  # how many hits each search contributes before merging
    ingestion_timeout_seconds: int = 900

    # Question answering
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "granite4.2:8b"
    ollama_keep_alive: str = "30m"  # how long the model stays loaded after a question
    llm_timeout_seconds: float = 180.0  # the first question is slow while the model loads
    retrieval_top_k: int = 5
    rerank_model: str = "Xenova/ms-marco-MiniLM-L-6-v2"
    rerank_candidates: int = 20  # how many merged hits the reranker looks at
    min_rerank_score: float = 0.0  # below this the reranker thinks the chunk does not answer it
    max_retrieval_retries: int = 2  # extra searches with new wording when evidence is weak


settings = Settings()
