# Informed

Notícias de política dos principais jornais brasileiros em um só lugar, com aviso no celular.

> **Em construção.** O banco, a API, a coleta, o site e as notificações estão prontos; falta a publicação. O andamento está em [AGENTS.md](AGENTS.md#estado-atual).

## Como funciona

```
RSS dos jornais -> coletor -> Supabase   -> webhook -> Telegram -> celular
                                  |                                  | toque
                                  +---> API e site <-----------------+
```

1. O servidor consulta os feeds do G1, Estadão, Folha, O Antagonista e CNN Brasil.
2. As notícias novas são gravadas e enviadas por webhook ao Telegram, onde um bot as publica em um canal público.
3. Quem segue o canal recebe a notificação. O botão "Ver notícia" abre a página no site, com o link para a matéria original.

No site também é possível filtrar as notícias por jornal, por palavra-chave e por período.

## Tecnologias

- **Backend:** Python, FastAPI, SQLModel e PostgreSQL
- **Site:** páginas HTML geradas pelo FastAPI com Jinja2
- **Notificações:** bot e canal do Telegram
- **Hospedagem:** Render (site, API e coletor em um único serviço) e Supabase (banco)
- **Desenvolvimento:** Docker Compose

## Estrutura

| Pasta | Conteúdo |
|---|---|
| `src/models` | Tabelas do banco |
| `src/controllers` | Classes que consultam e gravam no banco |
| `src/schemas` | Formatos das respostas HTTP |
| `src/services` | Rotas da API e das páginas, agregadas em `src/main.py` |
| `src/jobs` | Coleta dos feeds e envio dos webhooks |
| `supabase` | Scripts SQL |
| `tests` | Testes |
| `web` | Templates e CSS do site |

## Como rodar

Hoje rodam os testes, a API e o site (que precisam do `DATABASE_URL` no `.env`):

```bash
uv sync
docker compose up -d --wait db-test   # Postgres descartável dos testes
uv run pytest

uv run python main.py                   # site com notícias reais em um banco local; só envia ao canal de teste
uv run python main.py testes            # sobe o banco e roda pytest e ruff

cp .env.example .env                    # e preencha
uv run informed                         # site em http://localhost:8000, API em /docs
```

O comando abaixo passará a funcionar quando a primeira versão estiver pronta. Será preciso ter o Docker e um projeto no Supabase.

```bash
cp .env.example .env
docker compose up --build        # site e API em http://localhost:8000
```

Para receber as notificações, crie um bot com o [@BotFather](https://t.me/BotFather), adicione-o como administrador de um canal seu e preencha `TELEGRAM_BOT_TOKEN` e `TELEGRAM_CHAT_ID` no `.env`. Sem o token, ou com `SITE_URL` em `localhost`, as mensagens aparecem apenas no log.

## Próximos passos

Depois da primeira versão:
- Agente de fact check na página de cada notícia
- Jornais sem RSS, possivelmente com Selenium

## Para contribuir

As convenções, os comandos de desenvolvimento e as regras do código estão em [AGENTS.md](AGENTS.md).
