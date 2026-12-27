import secrets
import threading
from collections.abc import Callable
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from src.config import Settings, get_settings
from src.schemas import CollectResponse, ErrorResponse

router = APIRouter(prefix="/api/jobs", tags=["Tarefas"])

bearer = HTTPBearer(auto_error=False, description="O valor de `COLLECT_TOKEN`.")
_lock = threading.Lock()


def require_collect_token(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> None:
    expected = settings.collect_token.get_secret_value() if settings.collect_token else ""
    received = credentials.credentials if credentials else ""
    # Sem token configurado, ninguém entra. compare_digest: tempo constante.
    if not expected or not secrets.compare_digest(received.encode(), expected.encode()):
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "Token ausente ou inválido",
            headers={"WWW-Authenticate": "Bearer"},
        )


def get_collector() -> Callable[[], None]:
    """A rodada de coleta. Ligar aqui o coletor quando `src/jobs` existir."""
    raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Coletor ainda não disponível")


def run_exclusively(collect: Callable[[], None]) -> None:
    """Descarta a rodada se outra ainda estiver em andamento."""
    if not _lock.acquire(blocking=False):
        return
    try:
        collect()
    finally:
        _lock.release()


@router.post(
    "/collect",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=CollectResponse,
    summary="Iniciar uma coleta",
    response_description="Pedido aceito",
    dependencies=[Depends(require_collect_token)],
    responses={
        401: {"model": ErrorResponse, "description": "Token ausente ou inválido"},
        503: {"model": ErrorResponse, "description": "Coletor ainda não disponível"},
    },
)
def collect_news(
    background: BackgroundTasks,
    collect: Annotated[Callable[[], None], Depends(get_collector)],
) -> CollectResponse:
    """Agenda uma rodada de coleta e responde sem esperar o fim dela."""
    background.add_task(run_exclusively, collect)
    return CollectResponse()
