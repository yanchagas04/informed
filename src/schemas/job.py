from typing import Literal

from pydantic import BaseModel, Field


class CollectResponse(BaseModel):
    """Pedido de coleta aceito. A coleta segue em segundo plano."""

    status: Literal["accepted"] = Field(
        default="accepted",
        description="O pedido foi aceito; a coleta ainda pode não ter terminado.",
    )
