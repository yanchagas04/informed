# AGENTS.md

Guia para agentes de código que trabalham neste repositório.

## O projeto

O Informed reúne notícias de política de jornais brasileiros e avisa as pessoas no celular.

1. O coletor lê os feeds RSS dos jornais e grava as notícias novas no PostgreSQL.
2. Para cada notícia nova, um webhook (POST) é enviado a um servidor ntfy próprio.
3. O ntfy entrega a notificação no celular.
4. O toque na notificação abre `/noticia/:id` no site do projeto.

**Fora do escopo da v1:** Selenium, fact check, login, filtros por pessoa nas notificações e Redis. Não implemente nem prepare código para esses itens sem pedido.

## Estado atual

O código ainda não existe: `src/informed/` é só o esqueleto gerado pelo `uv`. Marque cada etapa ao concluí-la.

- [ ] 1. Base: estrutura de pastas, `pyproject.toml`, `config.py`, `database.py`
- [ ] 2. Models e migração inicial
- [ ] 3. Coletor RSS
- [ ] 4. Webhook para o ntfy
- [ ] 5. API: controllers, schemas, services e `main.py`
- [ ] 6. Site em `web/`
- [ ] 7. Dockerfiles, `compose.yaml` e `.env.example`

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
  jobs/          processos fora da API: fontes RSS, coletor e webhook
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
- **Infra:** PostgreSQL, ntfy e Docker Compose.
- **Qualidade:** pytest e ruff.

## Comandos

Cada comando passa a funcionar quando a etapa correspondente estiver pronta.

```bash
uv sync                                  # instala as dependências
uv run uvicorn src.main:app --reload     # API em desenvolvimento
uv run python -m src.jobs.collector      # uma rodada de coleta e envio
uv run python -m src.jobs.collector --loop   # coleta contínua
uv run alembic upgrade head              # aplica as migrações
uv run pytest                            # testes
uv run ruff check . && uv run ruff format .
npm --prefix web run dev                 # site em desenvolvimento
npm --prefix web run build               # checa os tipos e compila
docker compose up --build                # tudo junto
```

Antes de dar uma tarefa por concluída, rode os testes e o ruff. Se mexeu em `web/`, rode também o build.

## Banco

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

## Webhook e ntfy

O envio é um POST em JSON para a raiz do servidor ntfy, com token:

```json
{
  "topic": "politica",
  "title": "G1",
  "message": "Manchete da notícia",
  "click": "https://SITE_URL/noticia/123"
}
```

- Todos assinam o mesmo tópico. A leitura é pública e a publicação exige token.
- A primeira coleta de uma fonte não gera notificações.
- Mais de 5 notícias novas em uma rodada viram um único resumo, com link para a lista. O limite é configurável.
- Falhas têm até 5 tentativas, com espera crescente. Depois, o status passa a `failed`.

## API

| Rota | Retorno |
|---|---|
| `GET /api/articles?source=&q=&cursor=` | Lista com filtro por jornal e palavra-chave |
| `GET /api/articles/{id}` | Uma notícia |
| `GET /api/sources` | Jornais disponíveis |
| `GET /health` | Situação do serviço |

As respostas de `/api` levam `Cache-Control: public, max-age=60` e `ETag`.

## Site

- `/`: lista. Os filtros ficam na URL e valem só para o site, não para as notificações.
- `/noticia/:id`: título, resumo, jornal, data e botão para a matéria original. O fact check entrará aqui no futuro.
- `/notificacoes`: como instalar o ntfy e assinar o tópico.

O endereço da API vem de `VITE_API_URL`.

## Convenções

- Código, nomes de tabelas e rotas da API em inglês. Textos do site, documentação e rotas do site em português.
- Anotações de tipo em todas as funções Python; TypeScript sem `any`.
- Um arquivo por entidade, com o mesmo nome em cada camada: `models/article.py`, `controllers/article.py`, `schemas/article.py`, `services/article.py`.
- Testes não acessam a internet: use as amostras de `tests/fixtures/`. Os testes de banco usam PostgreSQL, não SQLite.
- Configurações e segredos vêm do ambiente. Nunca grave tokens ou senhas no código; ao criar uma variável, inclua-a em `.env.example`.
- Não faça commit nem push sem pedido.
- Se uma mudança contrariar este arquivo, atualize-o na mesma tarefa.
