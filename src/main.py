import hashlib
from collections.abc import Awaitable, Callable

import uvicorn
from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware

from src.config import get_settings
from src.services import article, health, job, source

TAGS = [
    {"name": "Notícias", "description": "Consulta das notícias de política."},
    {"name": "Jornais", "description": "Jornais acompanhados."},
    {"name": "Tarefas", "description": "Rotinas internas, protegidas por token."},
    {"name": "Serviço", "description": "Situação da API."},
]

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


# Adicionado por último para envolver os demais: o 304 também leva os cabeçalhos de CORS.
if site_url := get_settings().site_url:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[site_url.rstrip("/")],
        allow_methods=["GET"],
    )

for module in (article, source, job, health):
    app.include_router(module.router)


def run() -> None:
    """Sobe o servidor de desenvolvimento (`uv run informed`)."""
    uvicorn.run("src.main:app", reload=True, reload_dirs=["src"])
