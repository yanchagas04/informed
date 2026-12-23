from enum import StrEnum

from pydantic import AwareDatetime, BaseModel


class DeliveryStatus(StrEnum):
    PENDING = "pending"
    SENT = "sent"
    FAILED = "failed"


class DeliveryPayload(BaseModel):
    article_ids: list[int]


class Delivery(BaseModel):
    """Linha da tabela deliveries."""

    id: int
    payload: DeliveryPayload
    status: DeliveryStatus
    attempts: int
    next_attempt_at: AwareDatetime
    last_error: str | None = None
    created_at: AwareDatetime
    sent_at: AwareDatetime | None = None
