from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "sqlite:///./pantrychef.db"
    redis_url: str | None = None  # None -> in-memory cache / rate limiter
    anthropic_api_key: str | None = None
    llm_model: str = "claude-sonnet-5-5"
    llm_timeout_seconds: float = 60.0
    cache_ttl_seconds: int = 3600
    rate_limit_per_minute: int = 10


settings = Settings()
