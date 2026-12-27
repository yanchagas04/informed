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
from src.services.page import clock, day_label, full_date

NOW = datetime(2026, 12, 22, 12, 0, tzinfo=UTC)
TELEGRAM_URL = "https://t.me/canal_de_teste"


def use_settings(telegram_url: str | None) -> None:
    settings = Settings(
        database_url=SecretStr("x"), site_url="https://informed.test/", telegram_url=telegram_url
    )
    app.dependency_overrides[get_settings] = lambda: settings


@pytest.fixture
def client(session: Session) -> Iterator[TestClient]:
    use_settings(TELEGRAM_URL)
    app.dependency_overrides[get_session] = lambda: session
    yield TestClient(app)
    app.dependency_overrides.clear()


def save(session: Session, slug: str = "g1", **fields: object) -> int:
    source = session.exec(select(Source).where(Source.slug == slug)).one()
    data = {"title": "Senado vota", "url": "https://example.com/1", "published_at": NOW} | fields
    [article] = ArticleController(session).save_new(
        source.id, [NewArticle.model_validate(data)], notify=False
    )
    return article.id


def test_home_shows_the_latest_of_each_source(client: TestClient, session: Session) -> None:
    save(session, title="Antiga do G1", url="https://example.com/2")
    save(session, title="Nova do G1", published_at=NOW + timedelta(hours=1))
    save(session, "estadao", title="Do Estadão", url="https://example.com/3")

    page = client.get("/").text

    assert "Nova do G1" in page and "Do Estadão" in page
    assert "Antiga do G1" not in page
    assert 'href="/noticias?source=g1"' in page
    assert page.index("Nova do G1") < page.index("Do Estadão")


def test_home_works_without_articles(client: TestClient) -> None:
    response = client.get("/")

    assert response.status_code == 200
    assert response.text.count("Ainda sem notícias") == 5


def test_every_page_credits_the_author(client: TestClient) -> None:
    for path in ("/", "/noticias", "/notificacoes", "/nada"):
        page = client.get(path).text
        assert 'href="https://github.com/yanchagas04"' in page
        assert "Ainda em desenvolvimento" in page


def test_list_links_to_the_article_page(client: TestClient, session: Session) -> None:
    article_id = save(session, image_url="https://example.com/foto.jpg")

    response = client.get("/noticias")

    assert response.headers["content-type"].startswith("text/html")
    assert f'href="/noticia/{article_id}"' in response.text
    assert 'src="https://example.com/foto.jpg"' in response.text


def test_article_without_image_leaves_no_space_for_it(client: TestClient, session: Session) -> None:
    article_id = save(session)

    for path in ("/noticias", f"/noticia/{article_id}"):
        page = client.get(path).text
        assert "com-foto" not in page
        assert page.count("<img") == 2  # a logo e a foto do autor


def test_list_filters_and_keeps_the_form_filled(client: TestClient, session: Session) -> None:
    save(session, title="Senado vota reforma")
    save(session, "estadao", title="Juros sobem", url="https://example.com/2")

    page = client.get("/noticias", params={"q": "senado", "source": "g1"}).text

    assert "Senado vota reforma" in page and "Juros sobem" not in page
    assert 'value="senado"' in page
    assert '<option value="g1" selected>' in page
    assert "<h1>Notícias com “senado” (G1)</h1>" in page


def test_pagination_link_keeps_the_filters(client: TestClient, session: Session) -> None:
    for number in range(21):
        save(session, title=f"Ação {number}.", url=f"https://example.com/{number}")

    first = client.get("/noticias", params={"q": "ação", "source": ""}).text
    link = first.split('class="botao" href="')[1].split('"')[0].replace("&amp;", "&")
    second = client.get(link).text

    assert link.startswith("/noticias?q=a%C3%A7%C3%A3o&cursor=")
    assert first.count('<li class="noticia') == 20 and second.count('<li class="noticia') == 1
    assert "Ver notícias mais antigas" not in second
    assert 'href="/noticias?q=a%C3%A7%C3%A3o"' in second


def test_empty_lists_say_what_to_do(client: TestClient) -> None:
    assert "Ainda não há notícias" in client.get("/noticias").text
    assert "Nenhuma notícia encontrada" in client.get("/noticias", params={"q": "xyz"}).text


def test_article_page_has_open_graph_and_original_link(
    client: TestClient, session: Session
) -> None:
    article_id = save(session, summary="Resumo.", image_url="https://example.com/foto.jpg")

    page = client.get(f"/noticia/{article_id}").text

    assert '<meta property="og:title" content="Senado vota">' in page
    assert '<meta property="og:description" content="Resumo.">' in page
    assert '<meta property="og:image" content="https://example.com/foto.jpg">' in page
    url = f"https://informed.test/noticia/{article_id}"
    assert f'<meta property="og:url" content="{url}">' in page
    assert 'href="https://example.com/1">Ler a matéria original</a>' in page


@pytest.mark.parametrize("path", ["/", "/noticias", "/notificacoes"])
def test_pages_have_a_link_preview_image(client: TestClient, path: str) -> None:
    page = client.get(path).text

    assert '<meta property="og:image" content="https://informed.test/assets/og.png">' in page
    assert client.get("/assets/og.png").status_code == 200


def test_feed_texts_are_escaped(client: TestClient, session: Session) -> None:
    attack = '"><script>alert(1)</script>'
    article_id = save(session, title=attack, summary=attack)

    for path in ("/", "/noticias", f"/noticia/{article_id}", f"/noticias?q={attack}"):
        assert "<script>" not in client.get(path).text


def test_only_web_urls_become_links(client: TestClient, session: Session) -> None:
    article_id = save(session, url="javascript:alert(1)", image_url="javascript:alert(2)")

    for path in ("/noticias", f"/noticia/{article_id}"):
        assert "javascript:" not in client.get(path).text


@pytest.mark.parametrize(
    ("path", "status"),
    [
        ("/noticia/999", 404),
        ("/noticia/abc", 404),
        ("/nada", 404),
        ("/noticias?cursor=lixo", 400),
        (f"/noticias?q={'a' * 101}", 400),
        ("/noticias?q=%00", 400),
    ],
)
def test_page_errors_are_html(client: TestClient, path: str, status: int) -> None:
    response = client.get(path)

    assert response.status_code == status
    assert response.headers["content-type"].startswith("text/html")
    assert 'href="/noticias">Ver as notícias</a>' in response.text


def test_api_errors_stay_in_json(client: TestClient) -> None:
    assert client.get("/api/articles/999").json() == {"detail": "Notícia não encontrada"}
    assert client.get("/api/nada").json() == {"detail": "Not Found"}
    assert client.get("/api/articles/abc").json()["detail"][0]["type"] == "int_parsing"


def test_notifications_page(client: TestClient) -> None:
    assert f'href="{TELEGRAM_URL}"' in client.get("/notificacoes").text

    use_settings(None)
    assert "ainda não foi aberto" in client.get("/notificacoes").text


def test_pages_share_styles_and_stay_out_of_the_docs(client: TestClient) -> None:
    page = client.get("/noticias").text

    for path in ("/assets/favicon.ico", "/static/palette.css", "/static/site.css"):
        assert f'href="{path}"' in page
        assert client.get(path).status_code == 200
    assert not {"/", "/noticias", "/noticia/{article_id}", "/notificacoes"} & set(
        app.openapi()["paths"]
    )


def test_dates_use_brasilia_time() -> None:
    late = datetime(2026, 1, 2, 1, 5, tzinfo=UTC)  # ainda é dia 1º no Brasil
    now = datetime.now(UTC)

    assert full_date(late) == "1 de janeiro de 2026, 22h05"
    assert clock(late) == "22h05"
    assert day_label(now) == "hoje"
    assert day_label(now - timedelta(days=1)) == "ontem"
    assert day_label(datetime(2020, 12, 25, 15, tzinfo=UTC)) == ("sexta, 25 de dezembro de 2020")
