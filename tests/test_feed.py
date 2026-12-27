from datetime import UTC, datetime
from pathlib import Path

import pytest

from src.jobs.feed import SUMMARY_LIMIT, normalize_url, parse_feed
from src.jobs.sources import SECTIONS
from src.models import NewArticle

FIXTURES = Path(__file__).parent / "fixtures"
NOON = datetime(2026, 12, 22, 12, 0, tzinfo=UTC)


def parse(name: str) -> list[NewArticle]:
    return parse_feed((FIXTURES / f"{name}.xml").read_bytes(), SECTIONS.get(name, "/"))


def rss(item: str) -> bytes:
    return f'<rss version="2.0"><channel><item>{item}</item></channel></rss>'.encode()


def test_g1_uses_the_subtitle_instead_of_the_full_story() -> None:
    [article] = parse("g1")

    assert article.title == "Senado aprova projeto fictício"
    assert article.summary == "Texto segue para a Câmara."
    assert article.image_url == "https://example.com/g1.jpg"
    assert article.published_at == NOON


def test_estadao_gets_a_short_excerpt_without_html_or_caption() -> None:
    [article] = parse("estadao")

    assert article.title == "Ministro fictício toma posse"
    assert article.summary.startswith("BRASÍLIA – O ministro tomou posse. A matéria")
    assert article.summary.endswith("…") and len(article.summary) <= SUMMARY_LIMIT
    assert "Legenda" not in article.summary
    assert article.image_url == "https://example.com/estadao.jpg"


def test_folha_encoding_redirect_and_time_zone() -> None:
    [article] = parse("folha")

    assert article.title == "Eleição fictícia tem novo calendário"
    assert article.summary == "O TSE (Tribunal Superior Eleitoral) divulgou a decisão."
    assert article.url == "https://www1.folha.uol.com.br/poder/2026/12/eleicao.shtml"
    assert article.published_at == datetime(2026, 12, 22, 13, 51, tzinfo=UTC)


def test_antagonista_keeps_only_its_section_and_drops_the_footer() -> None:
    [article] = parse("o_antagonista")

    assert article.title == "Notícia do Brasil"
    assert article.summary == "Resumo da notícia fictícia..."
    assert article.image_url == "https://example.com/wp.jpg"


def test_cnn_keeps_only_politics_and_ignores_related_images() -> None:
    [article] = parse("cnn_brasil")

    assert article.title == "Notícia de política"
    assert article.image_url is None


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("https://WWW.Example.com/a/?utm_source=rss&id=1#topo", "https://www.example.com/a/?id=1"),
        (" https://example.com/a ", "https://example.com/a"),
        ("javascript:alert(1)", None),
        ("/relativa", None),
        ("https://[invalida", None),
    ],
)
def test_normalize_url(url: str, expected: str | None) -> None:
    assert normalize_url(url) == expected


def test_entries_without_title_or_link_are_skipped() -> None:
    assert parse_feed(rss("<title>Sem link</title>")) == []
    assert parse_feed(rss("<link>https://example.com/1</link>")) == []


@pytest.mark.parametrize("date", ["", "<pubDate>Fri, 01 Jan 2100 00:00:00 +0000</pubDate>"])
def test_missing_or_future_date_becomes_the_collection_time(date: str) -> None:
    before = datetime.now(UTC)

    [article] = parse_feed(rss(f"<title>T</title><link>https://example.com/1</link>{date}"))

    assert before <= article.published_at <= datetime.now(UTC)


def test_a_web_page_is_not_a_feed() -> None:
    with pytest.raises(ValueError, match="não é um feed"):
        parse_feed(b"<html><body>Em manutencao</body></html>")
