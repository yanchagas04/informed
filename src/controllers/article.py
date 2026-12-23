from datetime import datetime

from supabase import Client

from src.models.article import Article, NewArticle


def _quote_pattern(term: str) -> str:
    """Monta o valor de um ilike dentro de or=(...), tratando o texto como literal."""
    # O PostgREST converte * em % e não há como escapá-lo, então ele é descartado.
    term = term.replace("*", "")
    pattern = term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    quoted = f"%{pattern}%".replace("\\", "\\\\").replace('"', '\\"')
    return f'"{quoted}"'


class ArticleController:
    def __init__(self, client: Client) -> None:
        self.client = client

    def search(
        self,
        source: str | None = None,
        q: str | None = None,
        cursor: tuple[datetime, int] | None = None,
        limit: int = 20,
    ) -> list[Article]:
        """Notícias mais recentes primeiro.

        `cursor` é o par (published_at, id) da última notícia da página anterior.
        """
        join = "!inner" if source else ""
        query = self.client.table("articles").select(f"*, source:sources{join}(slug, name)")
        if source:
            query = query.eq("source.slug", source)
        if q and q.replace("*", "").strip():
            pattern = _quote_pattern(q.strip())
            query = query.or_(f"title.ilike.{pattern},summary.ilike.{pattern}")
        if cursor:
            published_at, article_id = cursor
            moment = f'"{published_at.isoformat()}"'
            query = query.or_(
                f"published_at.lt.{moment},and(published_at.eq.{moment},id.lt.{int(article_id)})"
            )
        response = (
            query.order("published_at", desc=True).order("id", desc=True).limit(limit).execute()
        )
        return [Article.model_validate(row) for row in response.data]

    def get(self, article_id: int) -> Article | None:
        response = (
            self.client.table("articles")
            .select("*, source:sources(slug, name)")
            .eq("id", article_id)
            .maybe_single()
            .execute()
        )
        return Article.model_validate(response.data) if response else None

    def get_many(self, article_ids: list[int]) -> list[Article]:
        if not article_ids:
            return []
        response = (
            self.client.table("articles")
            .select("*, source:sources(slug, name)")
            .in_("id", article_ids)
            .order("published_at", desc=True)
            .execute()
        )
        return [Article.model_validate(row) for row in response.data]

    def save_new(self, source_id: int, articles: list[NewArticle], notify: bool) -> list[Article]:
        """Grava as notícias ainda desconhecidas e devolve apenas elas.

        A função save_articles cria a entrega na mesma transação, o que a API REST
        do Supabase não permite fazer com duas chamadas separadas.
        """
        if not articles:
            return []
        response = self.client.rpc(
            "save_articles",
            {
                "p_source_id": source_id,
                "p_articles": [article.model_dump(mode="json") for article in articles],
                "p_notify": notify,
            },
        ).execute()
        return [Article.model_validate(row) for row in response.data]
