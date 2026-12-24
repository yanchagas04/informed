from datetime import datetime
from enum import StrEnum

from sqlalchemy import BigInteger, DateTime, String, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field, SQLModel


class DeliveryStatus(StrEnum):
    PENDING = "pending"
    SENT = "sent"
    FAILED = "failed"


def _now_column() -> dict[str, object]:
    return {"server_default": func.now()}


class Delivery(SQLModel, table=True):
    """Aviso a enviar. O payload é {"article_ids": [...]}."""

    __tablename__ = "deliveries"

    id: int | None = Field(default=None, primary_key=True, sa_type=BigInteger)
    payload: dict[str, list[int]] = Field(sa_type=JSONB)
    status: DeliveryStatus = Field(default=DeliveryStatus.PENDING, sa_type=String)
    attempts: int = 0
    next_attempt_at: datetime | None = Field(
        default=None, sa_type=DateTime(timezone=True), sa_column_kwargs=_now_column()
    )
    last_error: str | None = None
    created_at: datetime | None = Field(
        default=None, sa_type=DateTime(timezone=True), sa_column_kwargs=_now_column()
    )
    sent_at: datetime | None = Field(default=None, sa_type=DateTime(timezone=True))
