from pydantic import BaseModel


class RootResponse(BaseModel):
    """Dados exibidos na página inicial."""

    title: str = "Informed"
    message: str = "A política dos jornais brasileiros em uma só API."
    docs_url: str = "/docs"
