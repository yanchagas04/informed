from pydantic import BaseModel, ConfigDict, Field


class SourceResponse(BaseModel):
    """Jornal disponível."""

    model_config = ConfigDict(from_attributes=True)

    slug: str = Field(
        description="Identificador do jornal, usado no filtro `source`.", examples=["g1"]
    )
    name: str = Field(description="Nome para exibição.", examples=["G1"])
