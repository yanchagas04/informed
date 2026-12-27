from collections.abc import Callable
from pathlib import Path

import httpx2
import pytest
from sqlmodel import Session, select

from src.jobs.collector import collect
from src.models import Article, Delivery, Source

G1 = (Path(__file__).parent / "fixtures" / "g1.xml").read_bytes()
Handler = Callable[[httpx2.Request], httpx2.Response]


def fake_client(handler: Handler) -> httpx2.Client:
    return httpx2.Client(transport=httpx2.MockTransport(handler))


def feed_with(*numbers: int) -> bytes:
    items = "".join(
        f"<item><title>Notícia {n}</title><link>https://example.com/{n}</link></item>"
        for n in numbers
    )
    return f'<rss version="2.0"><channel>{items}</channel></rss>'.encode()


def only_g1(response: Callable[[httpx2.Request], httpx2.Response]) -> Handler:
    """Responde como o G1; os outros jornais ficam fora do ar."""

    def handler(request: httpx2.Request) -> httpx2.Response:
        return response(request) if "g1" in request.url.host else httpx2.Response(503)

    return handler


def get_source(session: Session, slug: str) -> Source:
    return session.exec(select(Source).where(Source.slug == slug)).one()


def test_one_failing_source_does_not_stop_the_others(session: Session) -> None:
    collect(session, fake_client(only_g1(lambda _: httpx2.Response(200, content=G1))))

    g1, estadao = get_source(session, "g1"), get_source(session, "estadao")
    assert [a.source_id for a in session.exec(select(Article))] == [g1.id]
    assert g1.last_error is None and g1.last_fetched_at is not None
    assert "503" in (estadao.last_error or "") and estadao.last_fetched_at is None


def test_network_error_and_invalid_page_are_recorded(session: Session) -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        if "g1" in request.url.host:
            raise httpx2.ConnectTimeout("demorou demais")
        return httpx2.Response(200, text="<html>Em manutenção</html>")

    collect(session, fake_client(handler))

    assert get_source(session, "g1").last_error == "ConnectTimeout: demorou demais"
    assert "não é um feed" in (get_source(session, "folha_de_sao_paulo").last_error or "")


def test_unchanged_feed_sends_validators_and_saves_nothing(session: Session) -> None:
    received: list[httpx2.Headers] = []

    def respond(request: httpx2.Request) -> httpx2.Response:
        received.append(request.headers)
        if "if-none-match" in request.headers:
            return httpx2.Response(304)
        return httpx2.Response(200, content=G1, headers={"ETag": '"v1"', "Last-Modified": "ontem"})

    client = fake_client(only_g1(respond))
    collect(session, client)
    collect(session, client)

    assert "if-none-match" not in received[0]
    assert received[1]["if-none-match"] == '"v1"'
    assert received[1]["if-modified-since"] == "ontem"
    assert get_source(session, "g1").etag == '"v1"'
    assert len(session.exec(select(Article)).all()) == 1


@pytest.mark.parametrize("notify", [True, False])
def test_only_later_rounds_queue_deliveries(session: Session, notify: bool) -> None:
    bodies = [feed_with(1, 2), feed_with(1, 2, 3)]
    client = fake_client(only_g1(lambda _: httpx2.Response(200, content=bodies.pop(0))))

    collect(session, client, notify=notify)
    assert session.exec(select(Delivery)).all() == []
    collect(session, client, notify=notify)

    new = session.exec(select(Article).where(Article.url == "https://example.com/3")).one()
    payloads = [d.payload for d in session.exec(select(Delivery))]
    assert payloads == ([{"article_ids": [new.id]}] if notify else [])
