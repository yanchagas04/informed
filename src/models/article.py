from datetime import datetime

from pydantic import AwareDatetime
from sqlalchemy import BigInteger, DateTime, func
from sqlmodel import Field, Relationship, SQLModel

from src.models.source import Source


class NewArticle(SQLModel):
    """Notícia lida do feed, ainda sem id."""

    title: str
    summary: str = ""
    url: str = Field(unique=True)
    image_url: str | None = None
    published_at: AwareDatetime = Field(sa_type=DateTime(timezone=True))


class Article(NewArticle, table=True):
    __tablename__ = "articles"

    id: int | None = Field(default=None, primary_key=True, sa_type=BigInteger)
    source_id: int = Field(foreign_key="sources.id", sa_type=BigInteger)
    collected_at: datetime | None = Field(
        default=None,
        sa_type=DateTime(timezone=True),
        sa_column_kwargs={"server_default": func.now()},
    )

    # "joined": o jornal vem junto na mesma consulta.
    source: Source = Relationship(sa_relationship_kwargs={"lazy": "joined"})
