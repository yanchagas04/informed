from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from src.schemas import RootResponse

templates = Jinja2Templates(directory=Path(__file__).parents[2] / "web" / "templates")

router = APIRouter()


@router.get("/", response_class=HTMLResponse, include_in_schema=False)
def root(request: Request) -> HTMLResponse:
    """Página inicial, com o link para a documentação da API."""
    return templates.TemplateResponse(request, "root.html", RootResponse().model_dump())
