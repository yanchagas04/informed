from datetime import date, datetime, timedelta
from pathlib import Path as FilePath
from typing import Annotated
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request, status
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from src.config import Settings, get_settings
from src.controllers.source import SourceController
from src.services.article import (
    MAX_ID,
    NO_NUL,
    PAGE_SIZE,
    TIMEZONE,
    Articles,
    day_range,
    get_article,
)
from src.services.source import get_source_controller, list_sources

MAX_PAGE = 1_000_000  # evita um salto absurdo no banco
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


def parse_day(value: str) -> date | None:
    """Dia vindo do formulário; o campo vazio chega como texto vazio."""
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Data inválida") from None


def period_label(since: date | None, until: date | None) -> str:
    """`em 01/12/2026`, `de … a …`, `desde …`, `até …` ou vazio, sem filtro de data."""
    first, last = (f"{day:%d/%m/%Y}" if day else None for day in (since, until))
    if first and last:
        return f"em {first}" if first == last else f"de {first} a {last}"
    if first:
        return f"desde {first}"
    return f"até {last}" if last else ""


def page_numbers(current: int, total: int) -> list[int | None]:
    """A primeira, a última e as vizinhas da atual; `None` marca um salto."""
    shown = sorted({1, total} | set(range(max(current - 1, 1), min(current + 1, total) + 1)))
    numbers: list[int | None] = []
    previous = 0
    for number in shown:
        if number - previous == 2:  # uma página só não vira reticências
            numbers.append(number - 1)
        elif number - previous > 2:
            numbers.append(None)
        numbers.append(number)
        previous = number
    return numbers


def is_web_url(url: str | None) -> bool:
    """Só estas URLs, vindas dos feeds, podem virar link ou imagem."""
    return bool(url) and url.lower().startswith(("http://", "https://"))


WEB = FilePath(__file__).parents[2] / "web"


def static_url(name: str) -> str:
    """Endereço de um CSS ou JS com a versão do arquivo.

    Sem ela, o navegador pode juntar a página nova com o arquivo antigo que guardou.
    """
    return f"/static/{name}?v={(WEB / 'static' / name).stat().st_mtime_ns}"


templates = Jinja2Templates(directory=WEB / "templates")
templates.env.globals["static_url"] = static_url
templates.env.filters |= {"day_label": day_label, "clock": clock, "full_date": full_date}
templates.env.tests["web_url"] = is_web_url


def set_site_url(request: Request, settings: Annotated[Settings, Depends(get_settings)]) -> None:
    """Endereço público do site, para as tags da prévia de link, e o modo de teste."""
    request.state.test_mode = settings.test_mode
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
    since: Annotated[str, Query(max_length=10)] = "",
    until: Annotated[str, Query(max_length=10)] = "",
    page: Annotated[int, Query(ge=1, le=MAX_PAGE)] = 1,
) -> HTMLResponse:
    first_day, last_day = parse_day(since), parse_day(until)
    start, end = day_range(first_day, last_day)
    total = articles.count(source=source, q=q, since=start, until=end)
    pages = max(1, -(-total // PAGE_SIZE))  # divisão arredondada para cima
    if page > pages:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Página inexistente")
    found = articles.search(
        source=source,
        q=q,
        since=start,
        until=end,
        offset=(page - 1) * PAGE_SIZE,
        limit=PAGE_SIZE,
    )
    names = list_sources(sources)

    def page_url(number: int) -> str:
        first = str(number) if number > 1 else None
        return list_url(q=q, source=source, since=since, until=until, page=first)

    return templates.TemplateResponse(
        request,
        "list.html",
        {
            "articles": found,
            "sources": names,
            "source": source,
            "source_name": next((item.name for item in names if item.slug == source), None),
            "q": q,
            "since": since,
            "until": until,
            "period": period_label(first_day, last_day),
            "inverted": bool(first_day and last_day and first_day > last_day),
            "page": page,
            "pages": pages,
            "page_numbers": page_numbers(page, pages),
            "page_url": page_url,
        },
    )


@router.get("/noticia/{article_id}")
def show_article(
    request: Request,
    articles: Articles,
    article_id: Annotated[int, Path(ge=1, le=MAX_ID)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> HTMLResponse:
    article = get_article(articles, article_id)
    share_text = f"{article.title}\n{request.state.site_url}/noticia/{article.id}"
    if settings.telegram_url:
        share_text += f"\n\nEntre no nosso canal no Telegram: {settings.telegram_url}"
    return templates.TemplateResponse(
        request, "article.html", {"article": article, "share_text": share_text}
    )


@router.get("/notificacoes")
def show_notifications(
    request: Request, settings: Annotated[Settings, Depends(get_settings)]
) -> HTMLResponse:
    return templates.TemplateResponse(
        request, "notifications.html", {"telegram_url": settings.telegram_url}
    )
