"""O comando `uv run informed`.

Fica fora de `main.py`, que já exige a configuração ao ser importado.
"""

import sys

import uvicorn
from pydantic import ValidationError

from src.config import get_settings


def run() -> None:
    """Confere a configuração e sobe o servidor de desenvolvimento."""
    try:
        get_settings()
    except ValidationError as error:
        # Só os nomes: os valores podem ser segredos.
        names = ", ".join(str(item["loc"][0]).upper() for item in error.errors())
        sys.exit(
            f"Configuração ausente ou inválida: {names}\n"
            "Copie .env.example para .env e preencha (cp .env.example .env)."
        )
    uvicorn.run("src.main:app", reload=True, reload_dirs=["src"])
