from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from src.schemas.source import SourceResponse


class ArticleResponse(BaseModel):
    """Uma notícia."""

    model_config = ConfigDict(from_attributes=True)

    id: int = Field(description="Identificador da notícia.", examples=[123])
    title: str = Field(description="Manchete.", examples=["Câmara aprova o projeto"])
    summary: str = Field(
        description="Resumo sem HTML; pode ser vazio.",
        examples=["O texto segue agora para o Senado."],
    )
    url: str = Field(
        description="Endereço da matéria original no jornal.",
        examples=["https://g1.globo.com/politica/noticia/exemplo.ghtml"],
    )
    image_url: str | None = Field(
        description="Imagem da matéria, se o feed tiver.",
        examples=["https://example.com/foto.jpg"],
    )
    published_at: AwareDatetime = Field(
        description="Data de publicação, em UTC.", examples=["2026-12-22T12:00:00Z"]
    )
    source: SourceResponse = Field(description="Jornal que publicou.")


class ArticleListResponse(BaseModel):
    """Uma página de notícias, das mais recentes para as mais antigas."""

    model_config = ConfigDict(from_attributes=True)

    items: list[ArticleResponse] = Field(description="Notícias desta página.")
    next_cursor: str | None = Field(
        default=None,
        description="Envie em `cursor` para a próxima página; nulo na última. Não interprete.",
    )
