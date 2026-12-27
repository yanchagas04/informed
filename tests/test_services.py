from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlmodel import Session, select

from src.config import Settings, get_settings
from src.controllers import ArticleController
from src.database import get_session
from src.main import app
from src.models import NewArticle, Source
from src.services.job import get_collector

NOW = datetime(2026, 12, 22, 12, 0, tzinfo=UTC)
AUTH = {"Authorization": "Bearer segredo"}


@pytest.fixture
def client() -> Iterator[TestClient]:
    settings = Settings(database_url=SecretStr("x"), collect_token=SecretStr("segredo"))
    app.dependency_overrides[get_settings] = lambda: settings
    yield TestClient(app)
    app.dependency_overrides.clear()


@pytest.fixture
def db_client(client: TestClient, session: Session) -> TestClient:
    app.dependency_overrides[get_session] = lambda: session
    return client


def save(session: Session, count: int) -> None:
    g1 = session.exec(select(Source).where(Source.slug == "g1")).one()
    batch = [
        NewArticle(
            title=f"Notícia {number}",
            url=f"https://example.com/{number}",
            # Datas repetidas: o cursor precisa desempatar pelo id.
            published_at=NOW + timedelta(hours=number // 2),
        )
        for number in range(count)
    ]
    ArticleController(session).save_new(g1.id, batch, notify=False)


def test_list_is_paginated_without_repeating(db_client: TestClient, session: Session) -> None:
    save(session, 25)

    first = db_client.get("/api/articles").json()
    second = db_client.get("/api/articles", params={"cursor": first["next_cursor"]}).json()

    ids = [a["id"] for a in first["items"] + second["items"]]
    assert len(first["items"]) == 20 and len(second["items"]) == 5
    assert len(set(ids)) == 25 and second["next_cursor"] is None


def test_article_detail_and_not_found(db_client: TestClient, session: Session) -> None:
    save(session, 1)

    assert db_client.get("/api/articles/1").json()["source"] == {"slug": "g1", "name": "G1"}
    assert db_client.get("/api/articles/999").status_code == 404
    assert db_client.get("/api/articles/0").status_code == 422
    assert db_client.get("/api/articles", params={"cursor": "lixo"}).status_code == 400
    assert db_client.get("/api/articles", params={"q": "\x00"}).status_code == 422


def test_reads_are_cached_by_etag(db_client: TestClient) -> None:
    first = db_client.get("/api/sources")
    again = db_client.get(
        "/api/sources",
        headers={"If-None-Match": first.headers["etag"], "Origin": "http://localhost:5173"},
    )

    assert first.headers["cache-control"] == "public, max-age=60"
    assert again.status_code == 304
    assert again.headers["access-control-allow-origin"] == "http://localhost:5173"


def test_health_has_no_cache(client: TestClient) -> None:
    response = client.get("/health")

    assert response.json() == {"status": "ok"}
    assert "etag" not in response.headers


def test_collect_requires_token(client: TestClient) -> None:
    assert client.post("/api/jobs/collect").status_code == 401
    wrong = {"Authorization": "Bearer outro"}
    assert client.post("/api/jobs/collect", headers=wrong).status_code == 401


def test_collect_is_unavailable_without_collector(client: TestClient) -> None:
    assert client.post("/api/jobs/collect", headers=AUTH).status_code == 503


def test_collect_runs_in_background(client: TestClient) -> None:
    runs: list[int] = []
    app.dependency_overrides[get_collector] = lambda: lambda: runs.append(1)

    response = client.post("/api/jobs/collect", headers=AUTH)

    assert response.status_code == 202
    assert response.json() == {"status": "accepted"}
    assert runs == [1]
