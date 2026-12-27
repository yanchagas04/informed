"""Converte os bytes de um feed RSS em notícias. Não acessa a rede nem o banco."""

import re
from calendar import timegm
from datetime import UTC, datetime
from html.parser import HTMLParser
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import feedparser

from src.models import NewArticle

SUMMARY_LIMIT = 300  # alguns feeds trazem a matéria inteira, que não pode ser copiada

BLOCKS = {"p", "br", "div", "li", "ul", "ol", "h1", "h2", "h3", "h4", "blockquote", "figure"}
SKIPPED = {"script", "style", "figcaption"}
# Rodapés da Folha ("Leia mais (12/27/2026 - 10h51)") e do WordPress.
FOOTER = re.compile(r"\s*(Leia mais \(\d[^)]*\)|The post .* appeared first on .*)$")
FOLHA_REDIRECT = "https://redir.folha.com.br/"


class _HtmlReader(HTMLParser):
    """Guarda o texto e a primeira imagem de um trecho de HTML."""

    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
        self.image: str | None = None
        self._skipping = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in SKIPPED:
            self._skipping += 1
        elif tag in BLOCKS:
            self.parts.append(" ")
        elif tag == "img" and self.image is None:
            self.image = dict(attrs).get("src")

    def handle_endtag(self, tag: str) -> None:
        if tag in SKIPPED and self._skipping:
            self._skipping -= 1
        elif tag in BLOCKS:
            self.parts.append(" ")

    def handle_data(self, data: str) -> None:
        if not self._skipping:
            self.parts.append(data)


def read_html(html: str) -> tuple[str, str | None]:
    """O texto sem HTML e o endereço da primeira imagem."""
    reader = _HtmlReader()
    reader.feed(html)
    reader.close()
    return " ".join("".join(reader.parts).split()), reader.image


def shorten(text: str, limit: int = SUMMARY_LIMIT) -> str:
    if len(text) <= limit:
        return text
    return text[: limit - 1].rsplit(" ", 1)[0].rstrip(" ,;:–-") + "…"


def normalize_url(url: str) -> str | None:
    """O endereço usado para reconhecer duplicatas; None se não for http(s)."""
    url = url.strip()
    if url.startswith(FOLHA_REDIRECT):
        url = url.partition("*")[2]
    try:
        parts = urlsplit(url)
    except ValueError:
        return None
    if parts.scheme not in {"http", "https"} or not parts.netloc:
        return None

    query = [
        (key, value)
        for key, value in parse_qsl(parts.query, keep_blank_values=True)
        if not key.startswith("utm_")
    ]
    return urlunsplit((parts.scheme, parts.netloc.lower(), parts.path, urlencode(query), ""))


def find_image(entry: feedparser.FeedParserDict, in_text: str | None) -> str | None:
    media = [
        item.get("url")
        for item in entry.get("media_content", [])
        if item.get("medium") == "image" or item.get("type", "").startswith("image/")
    ]
    thumbnails = [item.get("url") for item in entry.get("media_thumbnail", [])]
    enclosures = [
        item.get("href")
        for item in entry.get("enclosures", [])
        if item.get("type", "").startswith("image/")
    ]
    for url in [*media, *thumbnails, *enclosures, in_text]:
        if url and url.startswith(("https://", "http://")):
            return url
    return None


def parse_entry(entry: feedparser.FeedParserDict, now: datetime) -> NewArticle | None:
    title, _ = read_html(entry.get("title", ""))
    url = normalize_url(entry.get("link", ""))
    if not title or not url:
        return None

    summary, image = read_html(entry.get("summary", ""))
    if subtitle := read_html(entry.get("subtitle", ""))[0]:  # G1
        summary = subtitle
    if not summary and entry.get("content"):
        # Estadão: só o texto completo. Nos outros feeds ele não é lido, porque a
        # primeira imagem pode ser de uma matéria relacionada (CNN Brasil).
        summary, image = read_html(entry.content[0].value)

    # O feedparser já converte para UTC. Datas ausentes ou no futuro viram a hora da coleta.
    date = entry.get("published_parsed")
    published_at = min(datetime.fromtimestamp(timegm(date), UTC), now) if date else now

    return NewArticle(
        title=title,
        summary=shorten(FOOTER.sub("", summary)),
        url=url,
        image_url=find_image(entry, image),
        published_at=published_at,
    )


def parse_feed(body: bytes, section: str = "/") -> list[NewArticle]:
    """As notícias do feed cujo caminho começa com `section`."""
    feed = feedparser.parse(body)
    if not feed.version:
        raise ValueError("A resposta não é um feed RSS")

    now = datetime.now(UTC)
    articles = [parse_entry(entry, now) for entry in feed.entries]
    return [a for a in articles if a and urlsplit(a.url).path.startswith(section)]
