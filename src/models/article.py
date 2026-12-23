from pydantic import AwareDatetime, BaseModel


class SourceRef(BaseModel):
    slug: str
    name: str


class NewArticle(BaseModel):
    """Notícia lida do feed, ainda sem id."""

    title: str
    summary: str = ""
    url: str
    image_url: str | None = None
    published_at: AwareDatetime


class Article(NewArticle):
    """Linha da tabela articles."""

    id: int
    source_id: int
    collected_at: AwareDatetime
    source: SourceRef | None = None
