from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str = "postgresql+psycopg://relay:relay@localhost:5432/relay"
    request_timeout_seconds: float = 10
    max_attempts: int = 5
    poll_interval_seconds: float = 1
    api_key: str = Field(default="local-dev-key-change-me", validation_alias="RELAY_API_KEY")
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()
