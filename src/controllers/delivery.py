from datetime import UTC, datetime

from supabase import Client

from src.models.delivery import Delivery, DeliveryStatus


class DeliveryController:
    def __init__(self, client: Client) -> None:
        self.client = client

    def list_due(self, limit: int = 50) -> list[Delivery]:
        """Entregas pendentes cujo horário de envio já chegou."""
        response = (
            self.client.table("deliveries")
            .select("*")
            .eq("status", DeliveryStatus.PENDING.value)
            .lte("next_attempt_at", datetime.now(UTC).isoformat())
            .order("id")
            .limit(limit)
            .execute()
        )
        return [Delivery.model_validate(row) for row in response.data]

    def mark_sent(self, delivery: Delivery) -> None:
        self._update(
            delivery.id,
            {
                "status": DeliveryStatus.SENT.value,
                "attempts": delivery.attempts + 1,
                "sent_at": datetime.now(UTC).isoformat(),
                "last_error": None,
            },
        )

    def mark_retry(self, delivery: Delivery, error: str, next_attempt_at: datetime) -> None:
        self._update(
            delivery.id,
            {
                "attempts": delivery.attempts + 1,
                "next_attempt_at": next_attempt_at.isoformat(),
                "last_error": error,
            },
        )

    def mark_failed(self, delivery: Delivery, error: str) -> None:
        self._update(
            delivery.id,
            {
                "status": DeliveryStatus.FAILED.value,
                "attempts": delivery.attempts + 1,
                "last_error": error,
            },
        )

    def _update(self, delivery_id: int, values: dict[str, str | int | None]) -> None:
        self.client.table("deliveries").update(values).eq("id", delivery_id).execute()
