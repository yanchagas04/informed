# AGENTS.md

Guia para agentes de código que trabalham neste repositório.

## O projeto

O Informed reúne notícias de política de jornais brasileiros e avisa as pessoas no celular.

1. O coletor lê os feeds RSS dos jornais e grava as notícias novas no PostgreSQL.
2. Para cada notícia nova, um webhook (POST) é enviado à API do Telegram.
3. O bot publica a notícia no canal, e o Telegram notifica os inscritos.
4. O botão "Ver notícia" abre `/noticia/:id` no site do projeto.

**Fora do escopo da v1:** Selenium, fact check, login, filtros por pessoa nas notificações e Redis. Não implemente nem prepare código para esses itens sem pedido.

## Estado atual

O código ainda não existe: `src/informed/` é só o esqueleto gerado pelo `uv`. Marque cada etapa ao concluí-la.

- [ ] 1. Base: estrutura de pastas, `pyproject.toml`, `config.py`, `database.py`
- [ ] 2. Models e migração inicial
- [ ] 3. Coletor RSS
- [ ] 4. Webhook para o Telegram
- [ ] 5. API: controllers, schemas, services, `main.py` e rota de coleta
- [ ] 6. Site em `web/`
- [ ] 7. `Dockerfile`, `compose.yaml`, `vercel.json` e revisão do `.env.example`

Na etapa 1:
- Remova `src/informed/`, o bloco `[build-system]` e o `[project.scripts]`. Use `[tool.uv] package = false`.
- Remova as dependências `selenium` e `webhooks`, que a v1 não usa.
- Configure o pytest com `pythonpath = ["."]`.
- Inclua `.env` no `.gitignore`.

## Estrutura

```
src/
  main.py        cria o app FastAPI e agrega os routers de services/
  config.py      configuração lida de variáveis de ambiente
  database.py    engine e sessão do SQLAlchemy
  models/        tabelas do banco (SQLAlchemy)
  controllers/   classes que acessam o banco
  schemas/       formatos das respostas HTTP (Pydantic)
  services/      rotas da API (APIRouter), um arquivo por assunto
  jobs/          fontes RSS, coletor e webhook; chamados pela rota de coleta ou pelo terminal
migrations/      migrações do Alembic
tests/           todos os testes; amostras de feeds em tests/fixtures/
web/             frontend em React, TypeScript e Vite
```

`src` é o pacote Python: importe com `from src.controllers.article import ArticleController`.

### Responsabilidade das camadas

Neste projeto, **`services/` contém as rotas HTTP**, e não a regra de negócio, como é comum em outros projetos.

```
requisição -> services -> controllers -> models -> banco
                 |
                 +-> schemas -> resposta
```

| Pasta | Faz | Não faz |
|---|---|---|
| `models/` | Define tabelas e relações | Consultas, HTTP |
| `controllers/` | Lê e grava no banco; recebe a sessão no construtor e devolve models | Importar FastAPI ou schemas |
| `schemas/` | Define o formato das respostas | Acessar o banco |
| `services/` | Valida parâmetros, chama o controller, devolve o schema | Escrever consultas SQL |
| `jobs/` | Coleta feeds e envia webhooks, usando os controllers para o banco | Definir rotas |

Todo acesso ao banco passa por um controller, inclusive o dos jobs. Todo router novo precisa ser incluído em `main.py`.

## Stack

- **Backend:** Python 3.12, uv, FastAPI, SQLAlchemy 2, psycopg 3, Alembic, pydantic-settings, httpx e feedparser.
- **Frontend:** React, TypeScript, Vite, React Router e TanStack Query.
- **Infra:** PostgreSQL (Supabase em produção, container no Docker Compose em desenvolvimento e testes), Telegram, Render, Vercel e Docker Compose.
- **Qualidade:** pytest e ruff.

## Comandos

Cada comando passa a funcionar quando a etapa correspondente estiver pronta.

```bash
uv sync                                  # instala as dependências
uv run uvicorn src.main:app --reload     # API em desenvolvimento
uv run python -m src.jobs.collector      # uma rodada de coleta e envio
uv run alembic upgrade head              # aplica as migrações
uv run pytest                            # testes
uv run ruff check . && uv run ruff format .
npm --prefix web run dev                 # site em desenvolvimento
npm --prefix web run build               # checa os tipos e compila
docker compose up --build                # banco e API
```

Antes de dar uma tarefa por concluída, rode os testes e o ruff. Se mexeu em `web/`, rode também o build.

## Banco

- Em produção o banco é o PostgreSQL do Supabase, usado só como Postgres, via `DATABASE_URL`. Não use o SDK do Supabase.
- O Render acessa por IPv4: use a string do *session pooler* (porta 5432), não a conexão direta.
- Os testes nunca apontam para o banco do Supabase.

Tabelas:
- `sources`: slug, nome, `etag`, `last_modified`, última coleta e último erro.
- `articles`: fonte, título, resumo, URL (única), imagem, data de publicação e data de coleta.
- `deliveries`: payload, status, número de tentativas e próxima tentativa.

Regras:
- Mudança de tabela exige migração do Alembic.
- Datas são gravadas em UTC, com fuso.
- As linhas de `deliveries` são gravadas na mesma transação das notícias. Assim, uma queda não perde avisos.

## Fontes RSS

Testadas em 22/12/2026. Ficam em `src/jobs/sources.py`.

| Jornal | URL | Cuidado |
|---|---|---|
| G1 | `https://g1.globo.com/rss/g1/politica/` | Resposta comprimida |
| Estadão | `https://www.estadao.com.br/arc/outboundfeeds/feeds/rss/sections/politica/` | HTML no resumo |
| Folha | `https://feeds.folha.uol.com.br/poder/rss091.xml` | Não é UTF-8. Nos links, remova o prefixo `https://redir.folha.com.br/...*` |
| O Antagonista | `https://oantagonista.com.br/brasil/feed/` | Não use `/feed/`: mistura entretenimento e turismo |

Regras do coletor:
- Envie `If-None-Match` e `If-Modified-Since`. Em resposta 304, não processe nada.
- Passe os bytes da resposta ao feedparser, para que ele detecte a codificação.
- Remova o HTML dos resumos e normalize a URL antes de comparar duplicatas.
- O erro de uma fonte é registrado e não interrompe as outras.
- Guarde só título, resumo, imagem e link. **Nunca copie a matéria completa**, por direitos autorais.

## Webhook e Telegram

O bot não é um processo separado: é um token usado pela API. O envio é um POST para `https://api.telegram.org/bot<TELEGRAM_BOT_TOKEN>/sendMessage`:

```json
{
  "chat_id": "@nome_do_canal",
  "text": "<b>G1</b>\nManchete da notícia",
  "parse_mode": "HTML",
  "reply_markup": {
    "inline_keyboard": [[{"text": "Ver notícia", "url": "https://SITE_URL/noticia/123"}]]
  }
}
```

- Todos recebem as mesmas notícias em um canal público, no qual o bot é administrador. O bot só envia: não use polling nem `setWebhook`.
- Escape `<`, `>` e `&` nos textos vindos dos feeds.
- O token faz parte da URL. Não registre essa URL em logs nem em mensagens de erro; o httpx registra URLs no nível INFO.
- Sem `TELEGRAM_BOT_TOKEN`, registre a mensagem no log em vez de enviar. Para testes manuais, use um canal separado do oficial.
- A primeira coleta de uma fonte não gera notificações.
- Mais de 5 notícias novas em uma rodada viram um único resumo, com link para a lista. O limite é configurável.
- Falhas têm até 5 tentativas, com espera crescente. Depois, o status passa a `failed`. Em erro 429, respeite o `retry_after` da resposta.

## Coleta em produção

Um serviço externo de cron chama `POST /api/jobs/collect` a cada 5 minutos. A chamada dispara a coleta e evita que o Render gratuito durma após 15 minutos sem tráfego.

- A rota exige `Authorization: Bearer <COLLECT_TOKEN>` e compara o token em tempo constante.
- Ela responde 202 e faz a coleta em segundo plano, para não estourar o tempo limite do cron.
- Duas rodadas não podem ocorrer ao mesmo tempo: use um *advisory lock* do PostgreSQL.
- Cada rodada também reenvia as entregas pendentes.

## Hospedagem

| Peça | Onde | Observação |
|---|---|---|
| Site | Vercel | Raiz do projeto em `web/`; `vercel.json` redireciona as rotas para `index.html` |
| API e coletor | Render gratuito | Um único serviço, a partir do `Dockerfile`. As 750 horas mensais não cobrem dois serviços sempre ligados |
| Banco | Supabase | |
| Notificações | Telegram | Nada para hospedar |

- O disco do Render é apagado a cada reinício. Não guarde estado em arquivos.
- O container aplica as migrações antes de iniciar a API.

Variáveis de ambiente:

| Variável | Uso |
|---|---|
| `DATABASE_URL` | Conexão com o PostgreSQL |
| `SITE_URL` | Endereço do site: links das mensagens e origem liberada no CORS |
| `TELEGRAM_BOT_TOKEN` | Token do bot, criado no @BotFather |
| `TELEGRAM_CHAT_ID` | Canal, como `@nome_do_canal` |
| `COLLECT_TOKEN` | Protege a rota de coleta |
| `VITE_API_URL` | Endereço da API, usado pelo site |
| `VITE_TELEGRAM_URL` | Link do canal, usado pelo site |

As variáveis `VITE_` são públicas. Nunca coloque segredos nelas.

## API

| Rota | Retorno |
|---|---|
| `GET /api/articles?source=&q=&cursor=` | Lista com filtro por jornal e palavra-chave |
| `GET /api/articles/{id}` | Uma notícia |
| `GET /api/sources` | Jornais disponíveis |
| `POST /api/jobs/collect` | 202; inicia uma rodada de coleta (exige token) |
| `GET /health` | Situação do serviço |

As respostas `GET` de `/api` levam `Cache-Control: public, max-age=60` e `ETag`.

## Site

- `/`: lista. Os filtros ficam na URL e valem só para o site, não para as notificações.
- `/noticia/:id`: título, resumo, jornal, data e botão para a matéria original. O fact check entrará aqui no futuro.
- `/notificacoes`: convite e link para o canal do Telegram.

O endereço da API vem de `VITE_API_URL`.

## Convenções

- Código, nomes de tabelas e rotas da API em inglês. Textos do site, documentação e rotas do site em português.
- Anotações de tipo em todas as funções Python; TypeScript sem `any`.
- Um arquivo por entidade, com o mesmo nome em cada camada: `models/article.py`, `controllers/article.py`, `schemas/article.py`, `services/article.py`.
- Testes não acessam a internet: use as amostras de `tests/fixtures/`. Os testes de banco usam PostgreSQL, não SQLite.
- Configurações e segredos vêm do ambiente. Nunca grave tokens ou senhas no código; ao criar uma variável, inclua-a em `.env.example`.
- Não faça commit nem push sem pedido.
- Se uma mudança contrariar este arquivo, atualize-o na mesma tarefa.
