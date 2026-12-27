from datetime import datetime

from sqlalchemy import or_, tuple_
from sqlalchemy.dialects.postgresql import distinct_on, insert
from sqlmodel import Session, col, select

from src.models import Article, Delivery, NewArticle, Source


class ArticleController:
    def __init__(self, session: Session) -> None:
        self.session = session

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
        query = select(Article)

        if source:
            query = query.join(Source).where(Source.slug == source)
        if q and q.strip():
            term = q.strip()
            query = query.where(
                or_(
                    col(Article.title).icontains(term, autoescape=True),
                    col(Article.summary).icontains(term, autoescape=True),
                )
            )
        if cursor:
            # Só o que vem depois da última notícia já mostrada.
            query = query.where(tuple_(col(Article.published_at), col(Article.id)) < cursor)

        query = query.order_by(col(Article.published_at).desc(), col(Article.id).desc())
        return list(self.session.exec(query.limit(limit)).all())

    def get(self, article_id: int) -> Article | None:
        return self.session.get(Article, article_id)

    def latest_by_source(self) -> list[Article]:
        """A última notícia de cada jornal, das mais recentes para as mais antigas."""
        query = (
            select(Article)
            .ext(distinct_on(col(Article.source_id)))
            .order_by(
                col(Article.source_id),
                col(Article.published_at).desc(),
                col(Article.id).desc(),
            )
        )
        found = self.session.exec(query).all()
        return sorted(found, key=lambda article: article.published_at, reverse=True)

    def get_many(self, article_ids: list[int]) -> list[Article]:
        query = (
            select(Article)
            .where(col(Article.id).in_(article_ids))
            .order_by(col(Article.published_at).desc())
        )
        return list(self.session.exec(query).all())

    def save_new(self, source_id: int, articles: list[NewArticle], notify: bool) -> list[Article]:
        """Grava as notícias ainda desconhecidas e devolve apenas elas.

        As notícias e o aviso pendente são gravados na mesma transação.
        """
        if not articles:
            return []

        statement = (
            insert(Article)
            .values([article.model_dump() | {"source_id": source_id} for article in articles])
            .on_conflict_do_nothing(index_elements=["url"])
            .returning(Article)
        )
        saved = list(self.session.scalars(statement).all())

        if saved and notify:
            oldest_first = sorted(saved, key=lambda a: (a.published_at, a.id))
            self.session.add(Delivery(payload={"article_ids": [a.id for a in oldest_first]}))

        self.session.commit()
        return saved
