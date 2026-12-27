from typing import Annotated

from fastapi import APIRouter, Depends
from sqlmodel import Session

from src.controllers.source import SourceController
from src.database import get_session
from src.schemas import SourceResponse

router = APIRouter(prefix="/api/sources", tags=["Jornais"])


def get_source_controller(
    session: Annotated[Session, Depends(get_session)],
) -> SourceController:
    return SourceController(session)


@router.get(
    "",
    response_model=list[SourceResponse],
    summary="Listar jornais",
    response_description="Jornais em ordem alfabética",
)
def list_sources(
    sources: Annotated[SourceController, Depends(get_source_controller)],
) -> list[SourceResponse]:
    """Jornais disponíveis para o filtro `source` das notícias."""
    return [SourceResponse.model_validate(source) for source in sources.list_all()]
