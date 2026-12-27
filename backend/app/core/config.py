from functools import lru_cache
from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str
    sync_database_url: str
    redis_url: str = "redis://redis:6379/0"

    jwt_secret: str
    jwt_expire_minutes: int = 60

    cors_origins: str = "http://localhost:3000"

    storage_backend: str = "local"
    upload_dir: str = "/data/uploads"
    s3_endpoint: str = ""
    s3_access_key: str = ""
    s3_secret_key: str = ""
    s3_bucket: str = ""

    embedding_provider: str = "hash"
    gemini_api_key: str = ""
    grok_api_key: str = ""
    xai_api_key: str = ""
    openai_api_key: str = ""
    chat_model: str = ""

    data_gov_in_api_key: str = ""
    data_gov_in_resource_id: str = ""

    @field_validator("jwt_secret")
    @classmethod
    def validate_jwt_secret(cls, v: str) -> str:
        if len(v) < 32:
            raise ValueError("JWT_SECRET must be at least 32 characters long")
        return v

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
