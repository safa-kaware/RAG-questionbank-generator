"""Application configuration. All values can be changed in backend/.env (or environment variables)."""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # AI provider: "ollama" (local, default) or "gemini" (free cloud API for the public demo)
    llm_provider: str = "ollama"
    gemini_api_key: str = ""
    gemini_embed_dims: int = 768

    # Vector storage: "chroma" (local, default) or "sqlite" (lightweight, for the free cloud demo)
    vector_backend: str = "chroma"

    # Public demo options
    seed_sample: bool = False  # load a sample document whenever the database is empty
    access_password: str = ""  # if set, the API requires this key in the X-Access-Key header

    # Ollama
    ollama_base_url: str = "http://localhost:11434"
    llm_model: str = "qwen2.5:3b"  # with provider=gemini this is the Gemini model id
    embed_model: str = "nomic-embed-text"  # with provider=gemini this is the Gemini embedding model id
    llm_num_ctx: int = 4096
    llm_temperature: float = 0.2
    llm_keep_alive: str = "30m"  # how long models stay loaded after use
    embed_on_cpu: bool = True  # keeps GPU memory free for the LLM
    ollama_timeout_seconds: int = 300

    # Document processing
    max_upload_mb: int = 25
    chunk_size: int = 900
    chunk_overlap: int = 150

    # Retrieval / chat
    top_k: int = 5
    max_distance: float = 0.60  # lower = stricter relevance (cosine distance)
    history_messages: int = 6
    max_context_chars: int = 5000

    # CORS (comma-separated list of allowed website origins)
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    @property
    def upload_dir(self) -> Path:
        return DATA_DIR / "uploads"

    @property
    def chroma_dir(self) -> Path:
        return DATA_DIR / "chroma"

    @property
    def db_path(self) -> Path:
        return DATA_DIR / "documind.db"

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip().rstrip("/") for o in self.cors_origins.split(",") if o.strip()]

    def ensure_dirs(self) -> None:
        self.upload_dir.mkdir(parents=True, exist_ok=True)
        self.chroma_dir.mkdir(parents=True, exist_ok=True)


@lru_cache
def get_settings() -> Settings:
    return Settings()