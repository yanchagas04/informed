"""Os testes usam um Postgres de verdade, em um banco temporário criado e apagado aqui.

Nunca leem DATABASE_URL, para não haver risco de tocar no Supabase.
"""

import os
import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest
from sqlalchemy import Engine, make_url, text
from sqlmodel import Session

from src.database import build_engine

SCRIPTS = sorted((Path(__file__).parent.parent / "supabase").glob("*.sql"))
# A aplicação exige DATABASE_URL ao ser importada. Este valor falso tem prioridade sobre o .env.
os.environ["DATABASE_URL"] = "postgresql://ninguem@127.0.0.1:1/nada"
os.environ["TEST_MODE"] = "false"  # o .env de quem desenvolve não muda o resultado

SERVER_URL = os.getenv("TEST_DATABASE_URL", "postgresql://postgres:test@127.0.0.1:54329/postgres")


@pytest.fixture(scope="session")
def engine() -> Iterator[Engine]:
    url = make_url(SERVER_URL)
    if url.host not in {"localhost", "127.0.0.1"}:
        pytest.exit("TEST_DATABASE_URL precisa apontar para um Postgres local.")

    name = f"informed_test_{uuid.uuid4().hex[:8]}"
    server = build_engine(SERVER_URL).execution_options(isolation_level="AUTOCOMMIT")
    with server.connect() as connection:
        connection.execute(text(f"create database {name}"))

    engine = build_engine(url.set(database=name).render_as_string(hide_password=False))
    # O mesmo SQL aplicado no Supabase: se os models divergirem dele, os testes falham.
    raw = engine.raw_connection()
    try:
        for script in SCRIPTS:
            raw.cursor().execute(script.read_text())
        raw.commit()
    finally:
        raw.close()

    yield engine

    engine.dispose()
    with server.connect() as connection:
        connection.execute(text(f"drop database {name}"))
    server.dispose()


@pytest.fixture
def session(engine: Engine) -> Iterator[Session]:
    """Banco sem notícias nem entregas, com os jornais dos scripts."""
    with engine.begin() as connection:
        connection.execute(text("truncate articles, deliveries restart identity"))
        connection.execute(
            text(
                "update sources set etag = null, last_modified = null,"
                " last_fetched_at = null, last_error = null"
            )
        )
    with Session(engine) as session:
        yield session
