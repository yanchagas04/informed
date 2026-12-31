"""Envia ao canal do Telegram as entregas pendentes, uma mensagem por notícia.

O token faz parte da URL: nenhum log ou erro daqui pode conter a URL da requisição.
"""

import logging
from datetime import UTC, datetime, timedelta
from html import escape
from urllib.parse import urlsplit

import httpx2
from sqlmodel import Session

from src.config import Settings
from src.controllers import ArticleController, DeliveryController
from src.models import Article, Delivery

logger = logging.getLogger(__name__)

MAX_ATTEMPTS = 5
FIRST_WAIT = timedelta(minutes=5)  # triplica a cada falha: 5, 15, 45 e 135 minutos

Message = dict[str, object]


class TelegramError(Exception):
    """Recusa do Telegram ou falha de rede, já sem o token."""

    def __init__(
        self, description: str, retry_after: int | None = None, status: int | None = None
    ) -> None:
        super().__init__(description)
        self.retry_after = retry_after
        self.status = status


def _text(value: str) -> str:
    """Escapa texto do feed; aspas ficam como estão, porque não vão em atributos."""
    return escape(value, quote=False)


def _image(url: str | None) -> str:
    """Bloco da foto; vazio sem foto ou se o endereço não for http ou https."""
    if not url or not url.lower().startswith(("http://", "https://")):
        return ""
    return f'<img src="{escape(url)}"/>'


def build_message(article: Article, site_url: str, with_image: bool = True) -> Message:
    """Foto, "jornal - título", resumo e o botão para a notícia.

    O HTML é o das mensagens ricas, que tem títulos e parágrafos. Nele, quebras de
    linha no texto não valem: cada linha precisa da sua própria tag.
    """
    text = _image(article.image_url) if with_image else ""
    text += f"<h2>{_text(article.source.name)} - {_text(article.title)}</h2>"
    if article.summary:
        text += f"<p>{_text(article.summary)}</p>"

    url = f"{site_url.rstrip('/')}/noticia/{article.id}"
    return {
        "rich_message": {"html": text},
        "reply_markup": {"inline_keyboard": [[{"text": "Ver notícia", "url": url}]]},
    }


def target_chat(settings: Settings) -> str | None:
    """O canal que recebe os envios: em teste, nunca o oficial."""
    return settings.telegram_test_chat_id if settings.test_mode else settings.telegram_chat_id


def _is_public(site_url: str | None) -> bool:
    """Se o endereço abre no celular de quem recebe."""
    return urlsplit(site_url or "").hostname not in {None, "localhost", "127.0.0.1", "0.0.0.0"}


def missing_setting(settings: Settings) -> str | None:
    """O que impede o envio de verdade; None se está tudo configurado."""
    if not settings.telegram_bot_token or not settings.telegram_bot_token.get_secret_value():
        return "TELEGRAM_BOT_TOKEN vazio"
    if settings.test_mode:
        if not settings.telegram_test_chat_id:
            return "TELEGRAM_TEST_CHAT_ID vazio"
        if settings.telegram_test_chat_id == settings.telegram_chat_id:
            return "TELEGRAM_TEST_CHAT_ID é o canal oficial"
        return None  # sem endereço público, os botões são ajustados no envio
    if not settings.telegram_chat_id:
        return "TELEGRAM_CHAT_ID vazio"
    if not _is_public(settings.site_url):
        return "SITE_URL não é um endereço público"
    return None


def send_message(client: httpx2.Client, token: str, chat_id: str, message: Message) -> None:
    url = f"https://api.telegram.org/bot{token}/sendRichMessage"
    try:
        response = client.post(url, json={"chat_id": chat_id, **message})
    except (httpx2.HTTPError, httpx2.InvalidURL) as error:
        # Só o tipo, e sem encadear: o erro original guarda a URL.
        raise TelegramError(type(error).__name__) from None

    try:
        body = response.json()
    except ValueError:
        body = None
    if not isinstance(body, dict):
        body = {}
    if response.is_success and body.get("ok"):
        return

    description = body.get("description", "resposta inesperada")
    retry_after = (body.get("parameters") or {}).get("retry_after")
    status = response.status_code
    raise TelegramError(f"{status}: {description}"[:500], retry_after, status)


def _fit_button(message: Message, article: Article, site_url: str) -> Message:
    """Em teste local, o botão abre a matéria original: o Telegram recusa localhost."""
    if not _is_public(site_url):
        message["reply_markup"] = {
            "inline_keyboard": [[{"text": "Ver notícia", "url": article.url}]]
        }
    return message


def send_article(client: httpx2.Client, settings: Settings, article: Article) -> None:
    """Envia a mensagem; se o Telegram a recusar e ela tiver foto, tenta de novo sem a foto.

    O Telegram baixa a foto do site do jornal e recusa a mensagem inteira se não conseguir.
    """
    token = settings.telegram_bot_token.get_secret_value()
    chat_id = target_chat(settings)
    site_url = settings.site_url or ""
    message = _fit_button(build_message(article, site_url), article, site_url)
    try:
        send_message(client, token, chat_id, message)
    except TelegramError as error:
        plain = build_message(article, site_url, with_image=False)
        plain = _fit_button(plain, article, site_url)
        if error.status != 400 or plain == message:
            raise
        logger.warning("mensagem com foto recusada (%s): enviando sem a foto", error)
        send_message(client, token, chat_id, plain)


def _record_failure(
    deliveries: DeliveryController, delivery: Delivery, error: TelegramError
) -> None:
    logger.warning("entrega %s: falha no envio (%s)", delivery.id, error)
    if delivery.attempts + 1 >= MAX_ATTEMPTS:
        deliveries.mark_failed(delivery, str(error))
        return

    wait = FIRST_WAIT * 3**delivery.attempts
    if error.retry_after:
        wait = timedelta(seconds=error.retry_after)
    deliveries.mark_retry(delivery, str(error), datetime.now(UTC) + wait)


def send_pending(session: Session, client: httpx2.Client, settings: Settings) -> None:
    """Envia as entregas novas e as que falharam antes e já podem ser repetidas."""
    deliveries = DeliveryController(session)
    due = deliveries.list_due()
    missing = missing_setting(settings)
    if due and missing:
        logger.warning("%s: as mensagens só aparecem aqui, no log", missing)

    for delivery in due:
        articles = ArticleController(session).get_many(delivery.payload["article_ids"])
        if not articles:
            deliveries.mark_failed(delivery, "As notícias não existem mais")
            continue

        if missing:
            # Conta como enviada: guardada, sairia atrasada quando o envio fosse configurado.
            for article in articles:
                message = build_message(article, settings.site_url or "")
                logger.info("mensagem não enviada: %s", message)
            deliveries.mark_sent(delivery)
            continue

        try:
            for article in articles:
                send_article(client, settings, article)
        except TelegramError as error:
            _record_failure(deliveries, delivery, error)
            if error.retry_after:
                break  # O limite vale para o canal todo: as outras ficam para a próxima rodada.
        else:
            deliveries.mark_sent(delivery)
