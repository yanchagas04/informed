from typing import Literal

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    """Situação do serviço."""

    status: Literal["ok"] = Field(default="ok", description="A API está no ar.")
