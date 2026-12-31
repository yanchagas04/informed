from datetime import UTC, datetime, timedelta

import pytest
from sqlmodel import Session, select

from src.controllers import ArticleController, DeliveryController, SourceController
from src.models import Delivery, DeliveryStatus, NewArticle, Source

NOW = datetime(2026, 12, 22, 12, 0, tzinfo=UTC)


def news(number: int, title: str = "Título", summary: str = "", hours: int = 0) -> NewArticle:
    return NewArticle(
        title=title,
        summary=summary,
        url=f"https://example.com/{number}",
        published_at=NOW + timedelta(hours=hours),
    )


def source_id(session: Session, slug: str) -> int:
    return session.exec(select(Source).where(Source.slug == slug)).one().id


def test_save_new_ignores_known_urls_and_queues_deliveries(session: Session) -> None:
    articles = ArticleController(session)
    g1 = source_id(session, "g1")

    first = articles.save_new(g1, [news(1), news(2)], notify=True)
    second = articles.save_new(g1, [news(1), news(2)], notify=True)

    deliveries = DeliveryController(session).list_due()
    assert len(first) == 2 and second == []
    assert len(deliveries) == 2
    assert [d.payload["article_ids"] for d in deliveries] == [[a.id] for a in first]


def test_save_new_without_notify_creates_no_delivery(session: Session) -> None:
    ArticleController(session).save_new(source_id(session, "g1"), [news(1)], notify=False)

    assert session.exec(select(Delivery)).all() == []


def test_search_filters_by_source(session: Session) -> None:
    articles = ArticleController(session)
    articles.save_new(source_id(session, "g1"), [news(1, "do g1")], notify=False)
    articles.save_new(source_id(session, "estadao"), [news(2, "do estadão")], notify=False)

    result = articles.search(source="estadao")

    assert [a.title for a in result] == ["do estadão"]
    assert result[0].source.name == "Estadão"


def test_search_looks_in_title_and_summary_as_literal_text(session: Session) -> None:
    articles = ArticleController(session)
    batch = [news(1, "50% do STF"), news(2, "outra", summary="fala sobre stf"), news(3, "nada")]
    articles.save_new(source_id(session, "g1"), batch, notify=False)

    assert len(articles.search(q="stf")) == 2
    assert [a.title for a in articles.search(q="50%")] == ["50% do STF"]
    assert articles.search(q="5_%") == []


def test_cursor_walks_all_pages_without_repeating(session: Session) -> None:
    articles = ArticleController(session)
    # Três com a mesma data, para exercitar o desempate por id.
    batch = [news(1), news(2), news(3), news(4, hours=1), news(5, hours=-1)]
    articles.save_new(source_id(session, "g1"), batch, notify=False)

    seen: list[int] = []
    cursor = None
    while page := articles.search(cursor=cursor, limit=2):
        seen += [a.id for a in page]
        cursor = (page[-1].published_at, page[-1].id)

    assert seen == [a.id for a in articles.search(limit=100)]
    assert len(set(seen)) == 5


def test_get_returns_none_when_missing(session: Session) -> None:
    assert ArticleController(session).get(999) is None


@pytest.mark.parametrize(
    ("action", "status"),
    [("sent", DeliveryStatus.SENT), ("failed", DeliveryStatus.FAILED)],
)
def test_finished_delivery_is_not_due(
    session: Session, action: str, status: DeliveryStatus
) -> None:
    ArticleController(session).save_new(source_id(session, "g1"), [news(1)], notify=True)
    deliveries = DeliveryController(session)
    delivery = deliveries.list_due()[0]

    if action == "sent":
        deliveries.mark_sent(delivery)
    else:
        deliveries.mark_failed(delivery, "erro")

    assert deliveries.list_due() == []
    assert (delivery.status, delivery.attempts) == (status, 1)


def test_retry_waits_until_next_attempt(session: Session) -> None:
    ArticleController(session).save_new(source_id(session, "g1"), [news(1)], notify=True)
    deliveries = DeliveryController(session)

    deliveries.mark_retry(deliveries.list_due()[0], "429", datetime.now(UTC) + timedelta(hours=1))

    assert deliveries.list_due() == []


def test_error_keeps_source_as_never_fetched(session: Session) -> None:
    sources = SourceController(session)
    g1 = next(s for s in sources.list_all() if s.slug == "g1")

    sources.mark_error(g1, "timeout")
    assert g1.last_fetched_at is None and g1.last_error == "timeout"

    sources.mark_fetched(g1, 'W/"abc"', None)
    assert g1.last_fetched_at is not None and g1.last_error is None
