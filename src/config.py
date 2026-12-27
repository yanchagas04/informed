import logging
from functools import lru_cache

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: SecretStr
    site_url: str | None = None
    collect_token: SecretStr | None = None
    telegram_url: str | None = None


@lru_cache
def get_settings() -> Settings:
    return Settings()


def configure_logging() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(name)s: %(message)s")
    # O httpx2 registra URLs no nível INFO, e a do Telegram contém o token.
    logging.getLogger("httpx2").setLevel(logging.WARNING)
