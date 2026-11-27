from functools import lru_cache
from typing import List
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    APP_NAME: str = "ClarityStock AI"
    APP_VERSION: str = "1.0.0"
    ENVIRONMENT: str = "development"

    # Database: PostgreSQL in Docker/production, SQLite fallback for effortless local dev
    DATABASE_URL: str = "sqlite:///./claritystock.db"

    # Security
    JWT_SECRET_KEY: str = "claritystock-dev-secret-change-in-production"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 720

    # CORS
    CORS_ORIGINS: str = "http://localhost:5173,http://localhost:3000,http://127.0.0.1:5173"

    # AI Provider Abstraction
    AI_PROVIDER: str = "auto"  # auto | gemini | openai | local
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-2.5-flash"
    OPENAI_API_KEY: str = ""
    OPENAI_MODEL: str = "gpt-4o-mini"

    # Streaming / Kafka (optional; simulated event service always active)
    KAFKA_ENABLED: bool = False
    KAFKA_BOOTSTRAP_SERVERS: str = "localhost:9092"
    KAFKA_TOPIC: str = "claritystock.events"

    # Rate limiting for AI endpoints (requests per minute per user)
    AI_RATE_LIMIT_PER_MINUTE: int = 30

    model_config = {
        "env_file": ".env",
        "extra": "ignore",
    }

    @property
    def cors_origin_list(self) -> List[str]:
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
