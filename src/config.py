import logging
from functools import lru_cache

from pydantic import PositiveInt, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: SecretStr
    site_url: str | None = None
    collect_token: SecretStr | None = None
    telegram_url: str | None = None
    telegram_bot_token: SecretStr | None = None
    telegram_chat_id: str | None = None
    # Acima disso, as notícias novas de uma rodada viram uma mensagem só.
    notification_limit: PositiveInt = 5


@lru_cache
def get_settings() -> Settings:
    return Settings()


def configure_logging() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(name)s: %(message)s")
    # O httpx2 registra URLs no nível INFO, e a do Telegram contém o token.
    logging.getLogger("httpx2").setLevel(logging.WARNING)
