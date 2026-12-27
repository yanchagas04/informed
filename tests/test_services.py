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
from src.services.job import get_collector, run_exclusively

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


def test_sources_are_listed_by_name(db_client: TestClient) -> None:
    sources = db_client.get("/api/sources").json()

    assert [s["slug"] for s in sources] == [
        "cnn_brasil",
        "estadao",
        "folha_de_sao_paulo",
        "g1",
        "o_antagonista",
    ]
    assert sources[3] == {"slug": "g1", "name": "G1"}


def test_empty_list(db_client: TestClient) -> None:
    assert db_client.get("/api/articles").json() == {"items": [], "next_cursor": None}


def test_list_filters_by_source_and_keyword(db_client: TestClient, session: Session) -> None:
    for slug, title, summary in [
        ("g1", "Senado vota reforma", ""),
        ("estadao", "Agenda do dia", "O SENADO se reúne"),
        ("estadao", "Juros sobem 1%", ""),
    ]:
        source = session.exec(select(Source).where(Source.slug == slug)).one()
        article = NewArticle(
            title=title, summary=summary, url=f"https://example.com/{title}", published_at=NOW
        )
        ArticleController(session).save_new(source.id, [article], notify=False)

    def titles(**params: str) -> set[str]:
        return {a["title"] for a in db_client.get("/api/articles", params=params).json()["items"]}

    assert titles(source="estadao") == {"Agenda do dia", "Juros sobem 1%"}
    assert titles(q="senado") == {"Senado vota reforma", "Agenda do dia"}
    assert titles(q="senado", source="g1") == {"Senado vota reforma"}
    assert titles(q="%") == {"Juros sobem 1%"}  # `%` é texto, não curinga
    assert titles(source="inexistente") == set()


@pytest.mark.parametrize(
    "path",
    [
        f"/api/articles?source={'a' * 51}",
        f"/api/articles?q={'a' * 101}",
        f"/api/articles?cursor={'a' * 201}",
        "/api/articles/abc",
        f"/api/articles/{2**63}",
    ],
)
def test_invalid_parameters(db_client: TestClient, path: str) -> None:
    assert db_client.get(path).status_code == 422


def test_collect_is_closed_without_configured_token(client: TestClient) -> None:
    app.dependency_overrides[get_settings] = lambda: Settings(
        database_url=SecretStr("x"), collect_token=None
    )

    assert client.post("/api/jobs/collect", headers=AUTH).status_code == 401


def test_collect_skips_a_concurrent_round(client: TestClient) -> None:
    runs: list[int] = []

    def collect() -> None:
        runs.append(1)
        run_exclusively(lambda: runs.append(2))  # chega enquanto a primeira roda

    app.dependency_overrides[get_collector] = lambda: collect

    client.post("/api/jobs/collect", headers=AUTH)
    client.post("/api/jobs/collect", headers=AUTH)

    assert runs == [1, 1]  # a trava foi liberada para a rodada seguinte


def test_root_is_a_page_linking_to_the_docs(client: TestClient) -> None:
    response = client.get("/")

    assert response.headers["content-type"].startswith("text/html")
    assert 'href="/docs"' in response.text


def test_favicon_is_served_and_linked(client: TestClient) -> None:
    assert 'href="/assets/favicon.ico"' in client.get("/").text
    assert client.get("/assets/favicon.ico").status_code == 200


def test_page_uses_the_shared_palette(client: TestClient) -> None:
    assert 'href="/static/palette.css"' in client.get("/").text
    assert "--acao" in client.get("/static/palette.css").text
