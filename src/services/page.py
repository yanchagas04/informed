from datetime import date, datetime, timedelta
from pathlib import Path as FilePath
from typing import Annotated
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Path, Query, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from src.config import Settings, get_settings
from src.controllers.source import SourceController
from src.services.article import MAX_ID, NO_NUL, Articles, get_article, list_articles
from src.services.source import get_source_controller, list_sources

TIMEZONE = ZoneInfo("America/Sao_Paulo")
WEEKDAYS = ["segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo"]
MONTHS = [
    "janeiro",
    "fevereiro",
    "março",
    "abril",
    "maio",
    "junho",
    "julho",
    "agosto",
    "setembro",
    "outubro",
    "novembro",
    "dezembro",
]
ERRORS = {
    404: ("Página não encontrada", "O endereço pode estar errado ou a notícia não existe."),
    400: ("Endereço inválido", "O filtro ou a página deste link não existe. Recomece pela lista."),
}


def local_day(moment: datetime) -> date:
    return moment.astimezone(TIMEZONE).date()


def day_label(moment: datetime) -> str:
    """`hoje`, `ontem` ou `sexta, 25 de dezembro`; o ano só aparece se não for o atual."""
    day, today = local_day(moment), datetime.now(TIMEZONE).date()
    if day == today:
        return "hoje"
    if day == today - timedelta(days=1):
        return "ontem"
    label = f"{WEEKDAYS[day.weekday()]}, {day.day} de {MONTHS[day.month - 1]}"
    return label if day.year == today.year else f"{label} de {day.year}"


def clock(moment: datetime) -> str:
    return moment.astimezone(TIMEZONE).strftime("%Hh%M")


def full_date(moment: datetime) -> str:
    day = local_day(moment)
    return f"{day.day} de {MONTHS[day.month - 1]} de {day.year}, {clock(moment)}"


def is_web_url(url: str | None) -> bool:
    """Só estas URLs, vindas dos feeds, podem virar link ou imagem."""
    return bool(url) and url.lower().startswith(("http://", "https://"))


templates = Jinja2Templates(directory=FilePath(__file__).parents[2] / "web" / "templates")
templates.env.filters |= {"day_label": day_label, "clock": clock, "full_date": full_date}
templates.env.tests["web_url"] = is_web_url


def set_site_url(request: Request, settings: Annotated[Settings, Depends(get_settings)]) -> None:
    """Endereço público do site, para as tags da prévia de link."""
    request.state.site_url = (settings.site_url or str(request.base_url)).rstrip("/")


router = APIRouter(
    include_in_schema=False,
    default_response_class=HTMLResponse,
    dependencies=[Depends(set_site_url)],
)


def list_url(**params: str | None) -> str:
    """Endereço da lista, sem os parâmetros vazios."""
    query = urlencode({key: value for key, value in params.items() if value})
    return f"/noticias?{query}" if query else "/noticias"


def render_error(request: Request, status_code: int) -> HTMLResponse:
    heading, message = ERRORS[status_code]
    return templates.TemplateResponse(
        request, "error.html", {"heading": heading, "message": message}, status_code=status_code
    )


@router.get("/")
def show_home(
    request: Request,
    articles: Articles,
    sources: Annotated[SourceController, Depends(get_source_controller)],
) -> HTMLResponse:
    """Apresentação do projeto, ilustrada com a última notícia de cada jornal."""
    latest = articles.latest_by_source()
    found = {article.source_id for article in latest}
    pairs = [(article.source, article) for article in latest]
    pairs += [(source, None) for source in sources.list_all() if source.id not in found]
    return templates.TemplateResponse(request, "home.html", {"latest": pairs})


@router.get("/noticias")
def show_list(
    request: Request,
    articles: Articles,
    sources: Annotated[SourceController, Depends(get_source_controller)],
    source: Annotated[str, Query(max_length=50, pattern=NO_NUL)] = "",
    q: Annotated[str, Query(max_length=100, pattern=NO_NUL)] = "",
    cursor: Annotated[str, Query(max_length=200)] = "",
) -> HTMLResponse:
    page = list_articles(articles, source=source, q=q, cursor=cursor)
    names = list_sources(sources)
    older = page.next_cursor
    return templates.TemplateResponse(
        request,
        "list.html",
        {
            "articles": page.items,
            "sources": names,
            "source": source,
            "source_name": next((item.name for item in names if item.slug == source), None),
            "q": q,
            "cursor": cursor,
            "older_url": list_url(q=q, source=source, cursor=older) if older else None,
            "newest_url": list_url(q=q, source=source),
        },
    )


@router.get("/noticia/{article_id}")
def show_article(
    request: Request,
    articles: Articles,
    article_id: Annotated[int, Path(ge=1, le=MAX_ID)],
) -> HTMLResponse:
    return templates.TemplateResponse(
        request, "article.html", {"article": get_article(articles, article_id)}
    )


@router.get("/notificacoes")
def show_notifications(
    request: Request, settings: Annotated[Settings, Depends(get_settings)]
) -> HTMLResponse:
    return templates.TemplateResponse(
        request, "notifications.html", {"telegram_url": settings.telegram_url}
    )
