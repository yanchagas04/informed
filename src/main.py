import hashlib
from collections.abc import Awaitable, Callable
from pathlib import Path

from fastapi import FastAPI, Request, Response
from fastapi.exception_handlers import (
    http_exception_handler,
    request_validation_exception_handler,
)
from fastapi.exceptions import RequestValidationError
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from src.config import configure_logging
from src.services import article, health, job, page, source, test_panel

TAGS = [
    {"name": "Notícias", "description": "Consulta das notícias de política."},
    {"name": "Jornais", "description": "Jornais acompanhados."},
    {"name": "Tarefas", "description": "Rotinas internas, protegidas por token."},
    {"name": "Serviço", "description": "Situação da API."},
]

configure_logging()

app = FastAPI(
    title="Informed API",
    version="0.1.0",
    description="Notícias de política de jornais brasileiros.",
    openapi_tags=TAGS,
)


@app.middleware("http")
async def cache_api_reads(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    """`Cache-Control` e `ETag` nas leituras de `/api`; 304 se o cliente já tiver a versão."""
    response = await call_next(request)
    if (
        request.method != "GET"
        or not request.url.path.startswith("/api/")
        or response.status_code != 200
    ):
        return response

    body = b"".join([chunk async for chunk in response.body_iterator])
    etag = f'"{hashlib.sha256(body).hexdigest()[:32]}"'
    cache = {"Cache-Control": "public, max-age=60", "ETag": etag}

    known = request.headers.get("if-none-match", "").split(",")
    if etag in {value.strip().removeprefix("W/") for value in known}:
        return Response(status_code=304, headers=cache)
    return Response(body, headers=dict(response.headers) | cache)


def is_page(request: Request) -> bool:
    return request.method == "GET" and not request.url.path.startswith("/api/")


@app.exception_handler(StarletteHTTPException)
async def handle_http_error(request: Request, error: StarletteHTTPException) -> Response:
    """Nas páginas, o erro é HTML; na API, continua em JSON."""
    if is_page(request) and error.status_code in page.ERRORS:
        return page.render_error(request, error.status_code)
    return await http_exception_handler(request, error)


@app.exception_handler(RequestValidationError)
async def handle_invalid_request(request: Request, error: RequestValidationError) -> Response:
    if is_page(request):
        # Em /noticia/abc, o que está errado é o endereço; em /?q=..., o filtro.
        return page.render_error(request, 404 if request.path_params else 400)
    return await request_validation_exception_handler(request, error)


for module in (article, source, job, health, page, test_panel):
    app.include_router(module.router)

WEB = Path(__file__).parents[1] / "web"
for folder in ("assets", "static"):
    app.mount(f"/{folder}", StaticFiles(directory=WEB / folder), name=folder)
