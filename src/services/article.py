import base64
from datetime import date, datetime, time
from typing import Annotated
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Path, Query, status
from sqlmodel import Session

from src.controllers.article import ArticleController
from src.database import get_session
from src.schemas import ArticleListResponse, ArticleResponse, ErrorResponse

PAGE_SIZE = 20
TIMEZONE = ZoneInfo("America/Sao_Paulo")  # os dias dos filtros e do site
MAX_ID = 2**63 - 1  # limite do bigint
NO_NUL = r"^[^\x00]*$"  # o Postgres não aceita o caractere nulo

router = APIRouter(prefix="/api/articles", tags=["Notícias"])


def get_article_controller(
    session: Annotated[Session, Depends(get_session)],
) -> ArticleController:
    return ArticleController(session)


Articles = Annotated[ArticleController, Depends(get_article_controller)]


def encode_cursor(published_at: datetime, article_id: int) -> str:
    return base64.urlsafe_b64encode(f"{published_at.isoformat()}|{article_id}".encode()).decode()


def decode_cursor(cursor: str) -> tuple[datetime, int]:
    try:
        date, article_id = base64.urlsafe_b64decode(cursor).decode().split("|")
        published_at, number = datetime.fromisoformat(date), int(article_id)
        if published_at.tzinfo is None or not 0 < number <= MAX_ID:
            raise ValueError
    except ValueError:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Cursor inválido") from None
    return published_at, number


def day_range(since: date | None, until: date | None) -> tuple[datetime | None, datetime | None]:
    """Do começo do dia `since` ao fim do dia `until`, no horário de Brasília."""
    return (
        datetime.combine(since, time.min, TIMEZONE) if since else None,
        datetime.combine(until, time.max, TIMEZONE) if until else None,
    )


@router.get(
    "",
    response_model=ArticleListResponse,
    summary="Listar notícias",
    response_description="Uma página de notícias",
    responses={400: {"model": ErrorResponse, "description": "Cursor inválido"}},
)
def list_articles(
    articles: Articles,
    source: Annotated[
        str | None,
        Query(
            max_length=50,
            pattern=NO_NUL,
            description="`slug` do jornal, como em `/api/sources`.",
        ),
    ] = None,
    q: Annotated[
        str | None,
        Query(
            max_length=100,
            pattern=NO_NUL,
            description="Palavra-chave procurada no título e no resumo.",
        ),
    ] = None,
    cursor: Annotated[
        str | None,
        Query(max_length=200, description="`next_cursor` da página anterior."),
    ] = None,
    since: Annotated[
        date | None,
        Query(description="Primeiro dia de publicação (`AAAA-MM-DD`), no horário de Brasília."),
    ] = None,
    until: Annotated[
        date | None,
        Query(description="Último dia de publicação, incluído no resultado."),
    ] = None,
) -> ArticleListResponse:
    """Notícias das mais recentes para as mais antigas, 20 por página."""
    start, end = day_range(since, until)
    # Uma a mais, só para saber se existe próxima página.
    found = articles.search(
        source=source,
        q=q,
        cursor=decode_cursor(cursor) if cursor else None,
        limit=PAGE_SIZE + 1,
        since=start,
        until=end,
    )
    page = found[:PAGE_SIZE]
    next_cursor = None
    if len(found) > PAGE_SIZE:
        next_cursor = encode_cursor(page[-1].published_at, page[-1].id)
    return ArticleListResponse(
        items=[ArticleResponse.model_validate(article) for article in page],
        next_cursor=next_cursor,
    )


@router.get(
    "/{article_id}",
    response_model=ArticleResponse,
    summary="Obter uma notícia",
    response_description="A notícia pedida",
    responses={404: {"model": ErrorResponse, "description": "Notícia não encontrada"}},
)
def get_article(
    articles: Articles,
    article_id: Annotated[int, Path(ge=1, le=MAX_ID, description="Identificador da notícia.")],
) -> ArticleResponse:
    """Dados de uma notícia, com o link para a matéria original."""
    article = articles.get(article_id)
    if article is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Notícia não encontrada")
    return ArticleResponse.model_validate(article)
