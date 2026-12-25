from pydantic import BaseModel, Field


class ErrorResponse(BaseModel):
    """Erro no formato do HTTPException do FastAPI."""

    detail: str = Field(description="O que deu errado.", examples=["Notícia não encontrada"])
