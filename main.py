"""Atalho para testar o InFormed nesta máquina. Precisa do Docker.

    uv run python main.py          site e API em http://localhost:8000, com notícias de verdade
    uv run python main.py testes   pytest e ruff

Usa o Postgres do docker-compose, nunca o banco do .env. Só envia ao Telegram com TEST_MODE=true no
.env, e então apenas ao canal de teste.
"""

import os
import subprocess
import sys
from pathlib import Path

import uvicorn
from sqlalchemy import text

from src.config import configure_logging
from src.database import build_engine, get_engine

ROOT = Path(__file__).parent
SERVER_URL = "postgresql://postgres:test@127.0.0.1:54329/postgres"
DATABASE = "informed"

# Variáveis de ambiente têm prioridade sobre o .env.
LOCAL_SETTINGS = {
    "DATABASE_URL": SERVER_URL.removesuffix("postgres") + DATABASE,
    "SITE_URL": "http://localhost:8000",  # fora do modo de teste, nada é enviado
}


def run(*command: str) -> None:
    """Roda um comando na raiz do projeto e para tudo se ele falhar."""
    result = subprocess.run(command, cwd=ROOT)
    if result.returncode:
        sys.exit(result.returncode)


def prepare_database() -> None:
    """Cria o banco local e aplica os scripts, se ainda não existir."""
    server = build_engine(SERVER_URL).execution_options(isolation_level="AUTOCOMMIT")
    with server.connect() as connection:
        query = text("select 1 from pg_database where datname = :name")
        if not connection.scalar(query, {"name": DATABASE}):
            connection.execute(text(f"create database {DATABASE}"))
    server.dispose()

    raw = get_engine().raw_connection()
    try:
        cursor = raw.cursor()
        cursor.execute("select to_regclass('public.sources')")
        if cursor.fetchone()[0] is None:
            for script in sorted((ROOT / "supabase").glob("*.sql")):
                cursor.execute(script.read_text())
            raw.commit()
    finally:
        raw.close()


def serve() -> None:
    os.environ.update(LOCAL_SETTINGS)
    configure_logging()
    prepare_database()

    # Importado aqui porque lê a configuração definida acima.
    from src.jobs.collector import run_round

    print("Coletando as notícias dos jornais...")
    run_round()
    print("Site em http://localhost:8000 (Ctrl+C para parar)")
    uvicorn.run("src.main:app", reload=True, reload_dirs=[str(ROOT / "src")])


if __name__ == "__main__":
    arguments = sys.argv[1:]
    if arguments not in ([], ["testes"]):
        sys.exit(__doc__)

    run("docker", "compose", "up", "-d", "--wait", "db-test")
    if arguments:
        run("uv", "run", "pytest")
        run("uv", "run", "ruff", "check", ".")
        run("uv", "run", "ruff", "format", "--check", ".")
    else:
        serve()
