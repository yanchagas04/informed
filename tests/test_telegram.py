import json
import logging
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import httpx2
import pytest
from pydantic import SecretStr
from sqlmodel import Session, select

from src.config import Settings
from src.controllers import ArticleController, SourceController
from src.jobs.telegram import MAX_ATTEMPTS, send_pending
from src.models import Delivery, DeliveryStatus, NewArticle

TOKEN = "123:segredo"
OK = {"ok": True, "result": {}}


def make_settings(**changes: object) -> Settings:
    values: dict[str, object] = {
        "database_url": SecretStr("x"),
        "site_url": "https://informed.test/",
        "telegram_bot_token": SecretStr(TOKEN),
        "telegram_chat_id": "@canal",
        "notification_limit": 5,
    }
    return Settings(_env_file=None, **(values | changes))


class FakeTelegram:
    """Guarda as mensagens recebidas; `respond` escolhe a resposta."""

    def __init__(self, respond: Callable[[], httpx2.Response] | None = None) -> None:
        self.respond = respond or (lambda: httpx2.Response(200, json=OK))
        self.urls: list[str] = []
        self.messages: list[dict] = []
        self.client = httpx2.Client(transport=httpx2.MockTransport(self._handle))

    def _handle(self, request: httpx2.Request) -> httpx2.Response:
        self.urls.append(str(request.url))
        self.messages.append(json.loads(request.content))
        return self.respond()


def queue(
    session: Session, slug: str, *titles: str, summary: str = "", image_url: str | None = None
) -> None:
    """Grava notícias novas de um jornal, com o aviso pendente, como faz a coleta."""
    source = next(s for s in SourceController(session).list_all() if s.slug == slug)
    start = datetime(2026, 12, 27, tzinfo=UTC)
    articles = [
        NewArticle(
            title=title,
            summary=summary,
            image_url=image_url,
            url=f"https://example.com/{slug}/{title}",
            published_at=start + timedelta(minutes=n),
        )
        for n, title in enumerate(titles)
    ]
    ArticleController(session).save_new(source.id, articles, notify=True)


def all_deliveries(session: Session) -> list[Delivery]:
    return list(session.exec(select(Delivery).order_by(Delivery.id)))


def make_due(session: Session) -> None:
    for delivery in all_deliveries(session):
        delivery.next_attempt_at = datetime.now(UTC) - timedelta(minutes=1)
        session.add(delivery)
    session.commit()


def test_sends_one_escaped_message_per_article(session: Session) -> None:
    queue(session, "g1", "Câmara & <Senado>", "Segunda", summary='Votação "adiada"')
    telegram = FakeTelegram()

    send_pending(session, telegram.client, make_settings())
    send_pending(session, telegram.client, make_settings())  # nada a repetir

    assert telegram.urls == [f"https://api.telegram.org/bot{TOKEN}/sendRichMessage"] * 2
    article_id = all_deliveries(session)[0].payload["article_ids"][0]
    assert telegram.messages[0] == {
        "chat_id": "@canal",
        "rich_message": {
            "html": '<h2>G1 - Câmara &amp; &lt;Senado&gt;</h2><p>Votação "adiada"</p>'
        },
        "reply_markup": {
            "inline_keyboard": [
                [{"text": "Ver notícia", "url": f"https://informed.test/noticia/{article_id}"}]
            ]
        },
    }
    assert {d.status for d in all_deliveries(session)} == {DeliveryStatus.SENT}


def test_image_goes_on_top(session: Session) -> None:
    queue(session, "g1", "a", image_url="https://example.com/foto.jpg?w=1&h=2")
    telegram = FakeTelegram()

    send_pending(session, telegram.client, make_settings())

    [message] = telegram.messages
    assert message["rich_message"]["html"] == (
        '<img src="https://example.com/foto.jpg?w=1&amp;h=2"/><h2>G1 - a</h2>'
    )


def test_ignores_image_that_is_not_http(session: Session) -> None:
    queue(session, "g1", "a", image_url="data:image/png;base64,AAAA")
    telegram = FakeTelegram()

    send_pending(session, telegram.client, make_settings())

    assert telegram.messages[0]["rich_message"]["html"] == "<h2>G1 - a</h2>"


def test_refused_image_is_sent_without_it(session: Session) -> None:
    queue(session, "g1", "a", image_url="https://example.com/sumiu.jpg")
    refusal = {"ok": False, "description": "Bad Request: failed to get HTTP URL content"}
    answers = [httpx2.Response(400, json=refusal), httpx2.Response(200, json=OK)]
    telegram = FakeTelegram(lambda: answers.pop(0))

    send_pending(session, telegram.client, make_settings())

    assert telegram.messages[1]["rich_message"]["html"] == "<h2>G1 - a</h2>"
    [delivery] = all_deliveries(session)
    assert (delivery.status, delivery.attempts) == (DeliveryStatus.SENT, 1)


def test_limit_counts_the_whole_round(session: Session) -> None:
    queue(session, "g1", "a", "b", "c", "d")
    queue(session, "estadao", "e", "f")
    telegram = FakeTelegram()

    send_pending(session, telegram.client, make_settings())

    [message] = telegram.messages
    assert message["rich_message"] == {
        "html": "<h2>6 notícias novas</h2><ul><li>G1: 4</li><li>Estadão: 2</li></ul>"
    }
    [[button]] = message["reply_markup"]["inline_keyboard"]
    assert button == {"text": "Ver notícias", "url": "https://informed.test/noticias"}


def test_up_to_the_limit_stays_separate(session: Session) -> None:
    queue(session, "g1", "a", "b", "c")
    queue(session, "estadao", "d", "e")
    telegram = FakeTelegram()

    send_pending(session, telegram.client, make_settings())

    assert len(telegram.messages) == 5


def test_failure_repeats_only_what_failed(session: Session) -> None:
    queue(session, "g1", "a", "b")
    answers = [httpx2.Response(200, json=OK), httpx2.Response(502, text="<html>")]
    telegram = FakeTelegram(lambda: answers.pop(0))
    send_pending(session, telegram.client, make_settings())

    sent, failed = all_deliveries(session)
    assert sent.status == DeliveryStatus.SENT
    assert (failed.status, failed.attempts) == (DeliveryStatus.PENDING, 1)
    assert failed.next_attempt_at > datetime.now(UTC) + timedelta(minutes=4)

    make_due(session)
    again = FakeTelegram()
    send_pending(session, again.client, make_settings())
    assert [m["rich_message"]["html"] for m in again.messages] == ["<h2>G1 - b</h2>"]


def test_gives_up_after_the_last_attempt(session: Session) -> None:
    queue(session, "g1", "a")
    refusal = {"ok": False, "description": "Bad Request: chat not found"}
    telegram = FakeTelegram(lambda: httpx2.Response(400, json=refusal))

    for _ in range(MAX_ATTEMPTS + 1):
        make_due(session)
        send_pending(session, telegram.client, make_settings())

    [delivery] = all_deliveries(session)
    assert len(telegram.messages) == MAX_ATTEMPTS
    assert (delivery.status, delivery.attempts) == (DeliveryStatus.FAILED, MAX_ATTEMPTS)
    assert delivery.last_error == "400: Bad Request: chat not found"


def test_rate_limit_waits_and_stops_the_round(session: Session) -> None:
    queue(session, "g1", "a", "b")
    body = {"ok": False, "description": "Too Many Requests", "parameters": {"retry_after": 3600}}
    telegram = FakeTelegram(lambda: httpx2.Response(429, json=body))

    send_pending(session, telegram.client, make_settings())

    first, second = all_deliveries(session)
    assert len(telegram.messages) == 1
    assert first.next_attempt_at > datetime.now(UTC) + timedelta(minutes=59)
    assert (second.status, second.attempts) == (DeliveryStatus.PENDING, 0)


def test_network_error_never_exposes_the_token(
    session: Session, caplog: pytest.LogCaptureFixture
) -> None:
    queue(session, "g1", "a")

    def fail() -> httpx2.Response:
        raise httpx2.ConnectError(f"https://api.telegram.org/bot{TOKEN}/sendRichMessage")

    # O WARNING do httpx2 é o que configure_logging aplica; o resto fica no nível mais falante.
    caplog.set_level(logging.DEBUG)
    caplog.set_level(logging.WARNING, logger="httpx2")
    send_pending(session, FakeTelegram(fail).client, make_settings())

    assert all_deliveries(session)[0].last_error == "ConnectError"
    assert "falha no envio" in caplog.text
    assert TOKEN not in caplog.text


@pytest.mark.parametrize(
    "changes",
    [
        {"telegram_bot_token": None},
        {"telegram_bot_token": SecretStr("")},
        {"telegram_chat_id": ""},
        {"site_url": "http://localhost:8000"},
        {"site_url": None},
    ],
)
def test_incomplete_settings_only_log(
    session: Session, caplog: pytest.LogCaptureFixture, changes: dict[str, object]
) -> None:
    queue(session, "g1", "Manchete")
    telegram = FakeTelegram()

    with caplog.at_level(logging.INFO):
        send_pending(session, telegram.client, make_settings(**changes))

    assert telegram.messages == []
    assert "Manchete" in caplog.text
    assert all_deliveries(session)[0].status == DeliveryStatus.SENT
