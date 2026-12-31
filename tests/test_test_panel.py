from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from src.config import get_settings
from src.database import get_session
from src.main import app
from src.services.test_panel import get_telegram_client
from tests.test_telegram import FakeTelegram, make_settings, queue

TEST_CHAT = "@canal_de_teste"


@pytest.fixture
def telegram(session: Session) -> Iterator[FakeTelegram]:
    fake = FakeTelegram()
    app.dependency_overrides[get_session] = lambda: session
    app.dependency_overrides[get_telegram_client] = lambda: fake.client
    yield fake
    app.dependency_overrides.clear()


def client_for(**changes: object) -> TestClient:
    values = {"test_mode": True, "telegram_test_chat_id": TEST_CHAT} | changes
    settings = make_settings(**values)
    app.dependency_overrides[get_settings] = lambda: settings
    return TestClient(app)


def test_panel_only_exists_in_test_mode(telegram: FakeTelegram) -> None:
    client = client_for(test_mode=False)

    assert "painel-teste" not in client.get("/notificacoes").text
    assert client.post("/teste/enviar", data={"kind": "texto", "text": "oi"}).status_code == 404
    assert "painel-teste" in client_for().get("/notificacoes").text
    assert telegram.messages == []


@pytest.mark.parametrize("kind", ["noticia", "texto"])
def test_sends_only_to_the_test_channel(
    telegram: FakeTelegram, session: Session, kind: str
) -> None:
    queue(session, "g1", "a", "b")

    response = client_for().post("/teste/enviar", data={"kind": kind, "text": "<oi>"})

    assert "Enviado" in response.text
    [message] = telegram.messages
    assert message["chat_id"] == TEST_CHAT


def test_local_site_links_to_the_original(telegram: FakeTelegram, session: Session) -> None:
    queue(session, "g1", "a")

    client_for(site_url="http://localhost:8000").post("/teste/enviar", data={"kind": "noticia"})

    [[button]] = telegram.messages[0]["reply_markup"]["inline_keyboard"]
    assert button["url"] == "https://example.com/g1/a"


def test_refuses_the_official_channel_and_other_sites(telegram: FakeTelegram) -> None:
    data = {"kind": "texto", "text": "oi"}

    same = client_for(telegram_test_chat_id="@canal").post("/teste/enviar", data=data)
    cross = client_for().post("/teste/enviar", data=data, headers={"sec-fetch-site": "cross-site"})

    assert "Não foi enviado" in same.text
    assert cross.status_code == 403
    assert telegram.messages == []


def test_script_gets_the_result_as_json(telegram: FakeTelegram) -> None:
    response = client_for().post(
        "/teste/enviar",
        data={"kind": "texto", "text": "oi"},
        headers={"accept": "application/json"},
    )

    assert response.json() == {"error": None, "chat": TEST_CHAT}
