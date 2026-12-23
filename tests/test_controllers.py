import json
from collections.abc import Callable
from datetime import UTC, datetime

import httpx

from src.controllers import ArticleController, DeliveryController, SourceController
from src.models import Delivery, NewArticle

Row = Callable[..., dict[str, object]]
NOW = datetime(2026, 12, 22, 12, 0, tzinfo=UTC)


def test_search_combines_source_keyword_and_cursor(fake, article_row: Row) -> None:
    fake.responses = [httpx.Response(200, json=[article_row()])]

    result = ArticleController(fake.client).search(source="g1", q="STF", cursor=(NOW, 9), limit=5)

    params = fake.requests[0].url.params
    assert result[0].source is not None and result[0].source.slug == "g1"
    assert "sources!inner" in params["select"]
    assert params["source.slug"] == "eq.g1"
    assert len(params.get_list("or")) == 2
    assert params["order"] == "published_at.desc,id.desc"
    assert params["limit"] == "5"


def test_search_treats_keyword_as_literal_text(fake) -> None:
    ArticleController(fake.client).search(q='50%, "a_b" *')

    condition = fake.requests[0].url.params["or"]
    assert r'title.ilike."%50\\%, \"a\\_b\" %"' in condition


def test_get_returns_none_when_missing(fake) -> None:
    fake.responses = [httpx.Response(200, json=[])]

    assert ArticleController(fake.client).get(99) is None


def test_save_new_calls_the_database_function(fake, article_row: Row) -> None:
    fake.responses = [httpx.Response(200, json=[article_row()])]
    article = NewArticle(title="Título", url="https://example.com/1", published_at=NOW)

    saved = ArticleController(fake.client).save_new(1, [article], notify=True)

    request = fake.requests[0]
    body = json.loads(request.content)
    assert request.url.path == "/rest/v1/rpc/save_articles"
    assert body["p_notify"] is True
    assert body["p_articles"][0]["url"] == "https://example.com/1"
    assert [a.id for a in saved] == [1]


def test_empty_lists_do_not_call_the_api(fake) -> None:
    controller = ArticleController(fake.client)

    assert controller.save_new(1, [], notify=True) == []
    assert controller.get_many([]) == []
    assert fake.requests == []


def test_mark_retry_counts_the_attempt(fake) -> None:
    delivery = Delivery(
        id=3,
        payload={"article_ids": [1]},
        status="pending",
        attempts=1,
        next_attempt_at=NOW,
        created_at=NOW,
    )

    DeliveryController(fake.client).mark_retry(delivery, "429", NOW)

    request = fake.requests[0]
    assert request.method == "PATCH"
    assert request.url.params["id"] == "eq.3"
    assert json.loads(request.content)["attempts"] == 2


def test_mark_error_keeps_last_fetched_at(fake) -> None:
    SourceController(fake.client).mark_error(1, "timeout")

    assert json.loads(fake.requests[0].content) == {"last_error": "timeout"}
