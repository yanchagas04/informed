from datetime import UTC, datetime

from supabase import Client

from src.models.source import Source


class SourceController:
    def __init__(self, client: Client) -> None:
        self.client = client

    def list_all(self) -> list[Source]:
        response = self.client.table("sources").select("*").order("name").execute()
        return [Source.model_validate(row) for row in response.data]

    def mark_fetched(self, source_id: int, etag: str | None, last_modified: str | None) -> None:
        """Registra uma coleta bem-sucedida e limpa o último erro."""
        self._update(
            source_id,
            {
                "etag": etag,
                "last_modified": last_modified,
                "last_fetched_at": datetime.now(UTC).isoformat(),
                "last_error": None,
            },
        )

    def mark_error(self, source_id: int, error: str) -> None:
        # Não mexe em last_fetched_at: a primeira coleta bem-sucedida não deve notificar.
        self._update(source_id, {"last_error": error})

    def _update(self, source_id: int, values: dict[str, str | None]) -> None:
        self.client.table("sources").update(values).eq("id", source_id).execute()
