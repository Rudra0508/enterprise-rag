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


settings = Settings()
