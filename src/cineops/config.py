from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_env: str = "development"
    app_host: str = "127.0.0.1"
    app_port: int = 8000
    database_url: str = "sqlite:///./cineops.db"
    redis_url: str = "redis://localhost:6379/0"
    job_backend: str = "inline"
    log_level: str = "INFO"
    upload_dir: str = ".data/uploads"
    max_upload_bytes: int = 10 * 1024 * 1024
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"
    parallel_api_key: str = ""
    research_cache_seconds: int = 3600
    auth_secret: str = "change-me-in-production"
    auth_token_seconds: int = 3600
    otel_exporter_otlp_endpoint: str = ""
    otel_service_name: str = "cineops-api"
    demo_reset_token: str = "change-me"
    rate_limit_per_minute: int = 120

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


@lru_cache
def get_settings() -> Settings:
    return Settings()
