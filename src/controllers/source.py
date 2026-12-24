from datetime import UTC, datetime

from sqlmodel import Session, select

from src.models import Source


class SourceController:
    def __init__(self, session: Session) -> None:
        self.session = session

    def list_all(self) -> list[Source]:
        return list(self.session.exec(select(Source).order_by(Source.name)).all())

    def mark_fetched(self, source: Source, etag: str | None, last_modified: str | None) -> None:
        """Registra uma coleta bem-sucedida e limpa o último erro."""
        source.etag = etag
        source.last_modified = last_modified
        source.last_fetched_at = datetime.now(UTC)
        source.last_error = None
        self._save(source)

    def mark_error(self, source: Source, error: str) -> None:
        # Não mexe em last_fetched_at: a primeira coleta bem-sucedida não deve notificar.
        source.last_error = error
        self._save(source)

    def _save(self, source: Source) -> None:
        self.session.add(source)
        self.session.commit()
