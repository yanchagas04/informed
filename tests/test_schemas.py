from datetime import UTC, datetime

from src.models import Article, Source
from src.schemas import ArticleListResponse, ArticleResponse

NOW = datetime(2026, 12, 22, 12, 0, tzinfo=UTC)


def test_article_response_is_built_from_model_without_internal_fields() -> None:
    source = Source(id=1, slug="g1", name="G1", url="https://example.com/rss", last_error="falhou")
    article = Article(
        id=10,
        source_id=1,
        title="Manchete",
        url="https://example.com/10",
        published_at=NOW,
        collected_at=NOW,
        source=source,
    )

    page = ArticleListResponse(items=[ArticleResponse.model_validate(article)])

    assert page.model_dump(mode="json") == {
        "items": [
            {
                "id": 10,
                "title": "Manchete",
                "summary": "",
                "url": "https://example.com/10",
                "image_url": None,
                "published_at": "2026-12-22T12:00:00Z",
                "source": {"slug": "g1", "name": "G1"},
            }
        ],
        "next_cursor": None,
    }
