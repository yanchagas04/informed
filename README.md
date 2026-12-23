# Informed

Notícias de política dos principais jornais brasileiros em um só lugar, com aviso no celular.

> **Em construção.** O projeto está planejado, mas o código ainda não foi escrito. O andamento está em [AGENTS.md](AGENTS.md#estado-atual).

## Como funciona

```
RSS dos jornais -> coletor -> PostgreSQL -> webhook -> ntfy -> celular
                                  |                              | toque
                                  +---> API ---> site <----------+
```

1. O servidor consulta os feeds do G1, Estadão, Folha e O Antagonista.
2. As notícias novas são gravadas e enviadas por webhook ao [ntfy](https://ntfy.sh), um aplicativo gratuito de notificações para Android e iPhone.
3. O toque na notificação abre a notícia no site, com o link para a matéria original.

No site também é possível filtrar as notícias por jornal e por palavra-chave.

## Tecnologias

- **Backend:** Python, FastAPI, SQLAlchemy e PostgreSQL
- **Frontend:** React, TypeScript e Vite
- **Notificações:** ntfy
- **Ambiente:** Docker Compose

## Estrutura

| Pasta | Conteúdo |
|---|---|
| `src/models` | Tabelas do banco |
| `src/controllers` | Classes que consultam e gravam no banco |
| `src/schemas` | Formatos das respostas HTTP |
| `src/services` | Rotas da API, agregadas em `src/main.py` |
| `src/jobs` | Coleta dos feeds e envio dos webhooks |
| `tests` | Testes |
| `web` | Site |

## Como rodar

Estes comandos passarão a funcionar quando a primeira versão estiver pronta. Será preciso ter o Docker instalado.

```bash
cp .env.example .env
docker compose up --build
```

## Próximos passos

Depois da primeira versão:
- Agente de fact check na página de cada notícia
- Jornais sem RSS, como a CNN Brasil, possivelmente com Selenium

## Para contribuir

As convenções, os comandos de desenvolvimento e as regras do código estão em [AGENTS.md](AGENTS.md).
