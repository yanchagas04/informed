"""Uma rodada de coleta: lê os feeds e grava as notícias novas.

No terminal: `uv run python -m src.jobs.collector`.
"""

import logging

import httpx2
from sqlmodel import Session

from src.config import configure_logging
from src.controllers import ArticleController, SourceController
from src.database import get_engine
from src.jobs.feed import parse_feed
from src.jobs.sources import SECTIONS
from src.models import Source

logger = logging.getLogger(__name__)

TIMEOUT_SECONDS = 20
# Alguns jornais recusam o identificador padrão das bibliotecas HTTP.
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; RSS reader)"}


def fetch(client: httpx2.Client, source: Source) -> httpx2.Response:
    """Baixa o feed; a resposta é 304 se nada mudou desde a última coleta."""
    headers = {}
    if source.etag:
        headers["If-None-Match"] = source.etag
    if source.last_modified:
        headers["If-Modified-Since"] = source.last_modified

    response = client.get(source.url, headers=headers)
    if response.status_code != httpx2.codes.NOT_MODIFIED:
        response.raise_for_status()
    return response


def collect_source(session: Session, client: httpx2.Client, source: Source, notify: bool) -> int:
    """Coleta um jornal e devolve quantas notícias eram novas."""
    sources = SourceController(session)
    response = fetch(client, source)
    if response.status_code == httpx2.codes.NOT_MODIFIED:
        sources.mark_fetched(source, source.etag, source.last_modified)
        return 0

    articles = parse_feed(response.content, SECTIONS.get(source.slug, "/"))
    # A primeira coleta traz notícias antigas: não avisa ninguém.
    is_first = source.last_fetched_at is None
    saved = ArticleController(session).save_new(source.id, articles, notify=notify and not is_first)
    # Só depois de gravar: se algo falhar antes, a próxima rodada baixa o feed de novo.
    sources.mark_fetched(
        source, response.headers.get("etag"), response.headers.get("last-modified")
    )
    return len(saved)


def collect(session: Session, client: httpx2.Client, notify: bool = False) -> None:
    """Coleta todos os jornais. O erro de um não interrompe os outros."""
    sources = SourceController(session)
    for source in sources.list_all():
        slug = source.slug
        try:
            count = collect_source(session, client, source, notify)
        except Exception as error:
            session.rollback()
            logger.warning("%s: falha na coleta", slug, exc_info=True)
            sources.mark_error(source, f"{type(error).__name__}: {error}"[:500])
        else:
            logger.info("%s: %d notícias novas", slug, count)


def run_round() -> None:
    """Uma rodada com o banco e a rede de verdade.

    `notify` fica desligado até a etapa 4: sem quem as envie, as entregas se
    acumulariam e o canal receberia notícias antigas de uma vez.
    """
    with (
        Session(get_engine()) as session,
        httpx2.Client(headers=HEADERS, timeout=TIMEOUT_SECONDS, follow_redirects=True) as client,
    ):
        collect(session, client)


if __name__ == "__main__":
    configure_logging()
    run_round()
