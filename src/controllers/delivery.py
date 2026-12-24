from datetime import UTC, datetime

from sqlmodel import Session, col, select

from src.models import Delivery, DeliveryStatus


class DeliveryController:
    def __init__(self, session: Session) -> None:
        self.session = session

    def list_due(self, limit: int = 50) -> list[Delivery]:
        """Entregas pendentes cujo horário de envio já chegou."""
        query = (
            select(Delivery)
            .where(Delivery.status == DeliveryStatus.PENDING)
            .where(col(Delivery.next_attempt_at) <= datetime.now(UTC))
            .order_by(col(Delivery.id))
            .limit(limit)
        )
        return list(self.session.exec(query).all())

    def mark_sent(self, delivery: Delivery) -> None:
        delivery.status = DeliveryStatus.SENT
        delivery.sent_at = datetime.now(UTC)
        delivery.last_error = None
        self._save_attempt(delivery)

    def mark_retry(self, delivery: Delivery, error: str, next_attempt_at: datetime) -> None:
        delivery.next_attempt_at = next_attempt_at
        delivery.last_error = error
        self._save_attempt(delivery)

    def mark_failed(self, delivery: Delivery, error: str) -> None:
        delivery.status = DeliveryStatus.FAILED
        delivery.last_error = error
        self._save_attempt(delivery)

    def _save_attempt(self, delivery: Delivery) -> None:
        delivery.attempts += 1
        self.session.add(delivery)
        self.session.commit()
