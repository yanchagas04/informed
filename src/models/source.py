from datetime import datetime

from pydantic import BaseModel


class Source(BaseModel):
    """Linha da tabela sources."""

    id: int
    slug: str
    name: str
    url: str
    etag: str | None = None
    last_modified: str | None = None
    last_fetched_at: datetime | None = None
    last_error: str | None = None
