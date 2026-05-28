from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    app_env: str = "development"
    log_level: str = "INFO"

    qdrant_url: str = "http://localhost:6333"
    qdrant_collection: str = "memories"

    embedding_model: str = "intfloat/multilingual-e5-large"
    embedding_sparse_model: str = "Qdrant/bm25"
    embedding_device: str = "cpu"
    embedding_batch_size: int = 8

    raw_store_dir: Path = Path("./archive/raw")
    attachments_dir: Path = Path("./archive/attachments")

    mcp_transport: str = "stdio"  # stdio | streamable-http
    mcp_host: str = "127.0.0.1"
    mcp_port: int = 8765


settings = Settings()
