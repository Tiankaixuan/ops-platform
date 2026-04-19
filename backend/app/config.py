from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    APP_NAME: str = "Ops Platform"
    APP_VERSION: str = "2.0.0"
    DEBUG: bool = True

    DATABASE_URL: str = "postgresql+asyncpg://ops:ops_secret_2026@localhost:5432/ops_platform"
    REDIS_URL: str = "redis://localhost:6379/0"

    PROMETHEUS_URL: str = "http://localhost:9090"
    ALERTMANAGER_URL: str = "http://localhost:9093"
    NETBOX_URL: str = "http://localhost:8080"
    NETBOX_TOKEN: str = ""
    LOKI_URL: str = "http://localhost:3100"

    WEBHOOK_SECRET: str = "ops_platform_webhook_2026"
    NETBOX_SYNC_INTERVAL_SEC: int = 300
    INCIDENT_AGGREGATION_WINDOW_MIN: int = 5
    ANOMALY_CHECK_INTERVAL_SEC: int = 300

    class Config:
        env_file = ".env"


@lru_cache()
def get_settings() -> Settings:
    return Settings()
