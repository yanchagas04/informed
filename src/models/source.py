from datetime import datetime

from sqlalchemy import BigInteger, DateTime
from sqlmodel import Field, SQLModel


class Source(SQLModel, table=True):
    __tablename__ = "sources"

    id: int | None = Field(default=None, primary_key=True, sa_type=BigInteger)
    slug: str = Field(unique=True)
    name: str
    url: str
    etag: str | None = None
    last_modified: str | None = None
    last_fetched_at: datetime | None = Field(default=None, sa_type=DateTime(timezone=True))
    last_error: str | None = None
