from datetime import UTC, datetime

from sqlmodel import Session, col, select

from src.models import Delivery, DeliveryStatus


class DeliveryController:
    def __init__(self, session: Session) -> None:
        self.session = session

    def regroup_new(self, limit: int) -> None:
        """Refaz as entregas ainda não tentadas, para cada uma virar uma só mensagem.

        A coleta cria uma entrega por jornal. Até `limit` notícias no total, cada uma ganha
        a sua entrega, e uma falha não repete as já enviadas; acima disso, vão todas juntas.
        """
        query = (
            select(Delivery)
            .where(Delivery.status == DeliveryStatus.PENDING)
            .where(Delivery.attempts == 0)
            .order_by(col(Delivery.id))
        )
        new = self.session.exec(query).all()
        ids = [article_id for delivery in new for article_id in delivery.payload["article_ids"]]
        groups = [ids] if len(ids) > limit else [[article_id] for article_id in ids]
        if groups == [delivery.payload["article_ids"] for delivery in new]:
            return

        for delivery in new:
            self.session.delete(delivery)
        self.session.add_all(Delivery(payload={"article_ids": group}) for group in groups)
        self.session.commit()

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
