from fastapi import APIRouter

from src.schemas import HealthResponse

router = APIRouter(tags=["Serviço"])


@router.get(
    "/health",
    response_model=HealthResponse,
    summary="Verificar o serviço",
    response_description="A API está no ar",
)
def check_health() -> HealthResponse:
    """Não consulta o banco: só confirma que a API responde."""
    return HealthResponse()
