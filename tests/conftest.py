from collections.abc import Callable

import httpx
import pytest
from supabase import Client, ClientOptions, create_client


class FakeSupabase:
    """Cliente real do Supabase com o HTTP interceptado: nada sai para a internet."""

    def __init__(self) -> None:
        self.requests: list[httpx.Request] = []
        self.responses: list[httpx.Response] = []
        http = httpx.Client(transport=httpx.MockTransport(self._handle))
        self.client: Client = create_client(
            "http://supabase.test", "sb_secret_test", ClientOptions(httpx_client=http)
        )

    def _handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return self.responses.pop(0) if self.responses else httpx.Response(200, json=[])


@pytest.fixture
def fake() -> FakeSupabase:
    return FakeSupabase()


@pytest.fixture
def article_row() -> Callable[..., dict[str, object]]:
    def build(**changes: object) -> dict[str, object]:
        row: dict[str, object] = {
            "id": 1,
            "source_id": 1,
            "title": "Título",
            "summary": "",
            "url": "https://example.com/1",
            "image_url": None,
            "published_at": "2026-12-22T12:00:00+00:00",
            "collected_at": "2026-12-22T12:05:00+00:00",
            "source": {"slug": "g1", "name": "G1"},
        }
        return row | changes

    return build
