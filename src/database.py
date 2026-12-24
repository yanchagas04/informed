from collections.abc import Iterator
from functools import lru_cache

from sqlalchemy import Engine, make_url
from sqlmodel import Session, create_engine

from src.config import get_settings


def build_engine(database_url: str) -> Engine:
    # O Supabase entrega "postgresql://"; o SQLAlchemy precisa saber qual driver usar.
    url = make_url(database_url).set(drivername="postgresql+psycopg")
    return create_engine(url, pool_pre_ping=True)


@lru_cache
def get_engine() -> Engine:
    return build_engine(get_settings().database_url.get_secret_value())


def get_session() -> Iterator[Session]:
    """Uma sessão por requisição; use com Depends() no FastAPI."""
    with Session(get_engine()) as session:
        yield session
