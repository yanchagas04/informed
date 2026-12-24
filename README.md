# Informed

Notícias de política dos principais jornais brasileiros em um só lugar, com aviso no celular.

> **Em construção.** Os models e controllers estão prontos; coleta, API e site ainda não. O andamento está em [AGENTS.md](AGENTS.md#estado-atual).

## Como funciona

```
RSS dos jornais -> coletor -> Supabase   -> webhook -> Telegram -> celular
                                  |                                  | toque
                                  +---> API ---> site <--------------+
```

1. O servidor consulta os feeds do G1, Estadão, Folha e O Antagonista.
2. As notícias novas são gravadas e enviadas por webhook ao Telegram, onde um bot as publica em um canal público.
3. Quem segue o canal recebe a notificação. O botão "Ver notícia" abre a página no site, com o link para a matéria original.

No site também é possível filtrar as notícias por jornal e por palavra-chave.

## Tecnologias

- **Backend:** Python, FastAPI, SQLModel e PostgreSQL
- **Frontend:** React, TypeScript e Vite
- **Notificações:** bot e canal do Telegram
- **Hospedagem:** Vercel (site), Render (API e coletor) e Supabase (banco)
- **Desenvolvimento:** Docker Compose

## Estrutura

| Pasta | Conteúdo |
|---|---|
| `src/models` | Tabelas do banco |
| `src/controllers` | Classes que consultam e gravam no banco |
| `src/schemas` | Formatos das respostas HTTP |
| `src/services` | Rotas da API, agregadas em `src/main.py` |
| `src/jobs` | Coleta dos feeds e envio dos webhooks |
| `supabase` | Scripts SQL |
| `tests` | Testes |
| `web` | Site |

## Como rodar

Hoje só os testes rodam:

```bash
uv sync
docker compose up -d --wait db-test   # Postgres descartável dos testes
uv run pytest
```

Os comandos abaixo passarão a funcionar quando a primeira versão estiver pronta. Será preciso ter o Docker, o Node.js e um projeto no Supabase.

```bash
cp .env.example .env
docker compose up --build        # API

# em outro terminal
npm --prefix web install
npm --prefix web run dev         # site
```

Para receber as notificações, crie um bot com o [@BotFather](https://t.me/BotFather), adicione-o como administrador de um canal seu e preencha `TELEGRAM_BOT_TOKEN` e `TELEGRAM_CHAT_ID` no `.env`. Sem o token, as mensagens aparecem apenas no log.

## Próximos passos

Depois da primeira versão:
- Agente de fact check na página de cada notícia
- Jornais sem RSS, como a CNN Brasil, possivelmente com Selenium

## Para contribuir

As convenções, os comandos de desenvolvimento e as regras do código estão em [AGENTS.md](AGENTS.md).
