"""Regras de cada jornal. O endereço do feed fica na tabela `sources`."""

# Feeds que misturam assuntos: só entram as notícias cujo caminho começa assim.
SECTIONS: dict[str, str] = {
    "cnn_brasil": "/politica/",
    "o_antagonista": "/brasil/",
}
