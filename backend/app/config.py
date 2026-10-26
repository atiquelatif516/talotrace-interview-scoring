from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    anthropic_api_key: str | None = None
    scorer_model: str = "claude-opus-5-5"
    database_url: str = "sqlite:///./data/app.db"
    upload_dir: str = "./data/uploads"
    worker_enabled: bool = True
    worker_poll_seconds: float = 2.0
    worker_concurrency: int = 3
    cors_origins: str = "http://localhost:3000"
    frontend_url: str = "http://localhost:3000"
    # Audio uploads: 25 MB cap, common container types.
    max_audio_bytes: int = 25 * 1024 * 1024


settings = Settings()
