"""Painel do modo de teste: envia mensagens ao canal de teste. Fora do modo, a rota não existe."""

from collections.abc import Iterator
from html import escape
from typing import Annotated, Literal

import httpx2
from fastapi import APIRouter, Depends, Form, HTTPException, Request, status
from fastapi.responses import HTMLResponse, JSONResponse, Response

from src.config import Settings, get_settings
from src.jobs.telegram import (
    TelegramError,
    missing_setting,
    send_article,
    send_message,
    target_chat,
)
from src.services.article import MAX_ID, Articles
from src.services.page import set_site_url, templates

router = APIRouter(include_in_schema=False, dependencies=[Depends(set_site_url)])


def get_telegram_client() -> Iterator[httpx2.Client]:
    with httpx2.Client(timeout=30) as client:
        yield client


@router.post("/teste/enviar", response_class=HTMLResponse)
def send_test(
    request: Request,
    articles: Articles,
    settings: Annotated[Settings, Depends(get_settings)],
    client: Annotated[httpx2.Client, Depends(get_telegram_client)],
    kind: Annotated[Literal["noticia", "texto"], Form()],
    article_id: Annotated[int | None, Form(ge=1, le=MAX_ID)] = None,
    text: Annotated[str, Form(max_length=1000)] = "",
    back: Annotated[str, Form(max_length=200)] = "/",
) -> Response:
    if not settings.test_mode:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    # Outro site não pode fazer o navegador enviar o formulário.
    if request.headers.get("sec-fetch-site", "same-origin") not in {"same-origin", "none"}:
        raise HTTPException(status.HTTP_403_FORBIDDEN)

    error = missing_setting(settings)
    if not error:
        try:
            if kind == "texto":
                lines = [line.strip() for line in text.splitlines() if line.strip()]
                if not lines:
                    error = "Escreva o texto da mensagem"
                else:
                    html = "".join(f"<p>{escape(line, quote=False)}</p>" for line in lines)
                    send_message(
                        client,
                        settings.telegram_bot_token.get_secret_value(),
                        target_chat(settings),
                        {"rich_message": {"html": html}},
                    )
            else:
                # A notícia pedida ou, fora da página de uma, a mais recente.
                found = articles.get_many([article_id]) if article_id else articles.search(limit=1)
                if found:
                    send_article(client, settings, found[0])
                else:
                    error = "Não há notícia para enviar"
        except TelegramError as failure:
            error = str(failure)

    # O script do painel quer só o resultado; sem JavaScript, o formulário recebe uma página.
    if request.headers.get("accept") == "application/json":
        return JSONResponse({"error": error, "chat": target_chat(settings)})

    # Só caminhos do próprio site.
    safe_back = back if back.startswith("/") and not back.startswith(("//", "/\\")) else "/"
    return templates.TemplateResponse(
        request,
        "test_result.html",
        {"error": error, "chat": target_chat(settings), "back": safe_back},
    )
