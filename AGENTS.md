# AGENTS.md

Guia para agentes de código que trabalham neste repositório.

## O projeto

O Informed reúne notícias de política de jornais brasileiros e avisa as pessoas no celular.

1. O coletor lê os feeds RSS dos jornais e grava as notícias novas no banco do Supabase.
2. Para cada notícia nova, um webhook (POST) é enviado à API do Telegram.
3. O bot publica a notícia no canal, e o Telegram notifica os inscritos.
4. O botão "Ver notícia" abre `/noticia/:id` no site do projeto.

**Fora do escopo da v1:** Selenium, fact check, login, filtros por pessoa nas notificações e Redis. Não implemente nem prepare código para esses itens sem pedido.

## Estado atual

Marque cada etapa ao concluí-la.

- [x] 1. Base: `pyproject.toml`, `config.py`, `database.py`
- [x] 2. Models e controllers com SQLModel
- [x] 3. Coletor RSS
- [x] 4. Webhook para o Telegram: `jobs/telegram.py`
- [x] 5. API: schemas, services, `main.py` e rota de coleta
- [x] 6. Site com Jinja2: páginas em `services/page.py`, templates e CSS em `web/`
- [ ] 7. `Dockerfile`, `docker-compose.yaml` e revisão do `.env.example`

## Estrutura

```
src/
  main.py        cria o app FastAPI e agrega os routers de services/
  cli.py         comando `uv run informed`
  config.py      configuração lida de variáveis de ambiente
  database.py    engine e sessão do banco
  models/        tabelas do banco (SQLModel)
  controllers/   classes que acessam o banco
  schemas/       formatos das respostas HTTP (Pydantic)
  services/      rotas da API e das páginas (APIRouter), um arquivo por assunto
  jobs/          fontes RSS, coletor e webhook; chamados pela rota de coleta ou pelo terminal
supabase/        scripts SQL
tests/           todos os testes; amostras de feeds em tests/fixtures/
web/
  templates/     páginas HTML (Jinja2)
  assets/        logo e favicon, servidos em /assets
  static/        CSS e JavaScript pontual
```

`src` é o pacote Python: importe com `from src.controllers.article import ArticleController`.

### Responsabilidade das camadas

Neste projeto, **`services/` contém as rotas HTTP**, e não a regra de negócio, como é comum em outros projetos.

```
requisição -> services -> controllers -> models -> banco
                 |
                 +-> schemas -> resposta JSON (API)
                 +-> web/templates -> resposta HTML (site)
```

| Pasta | Faz | Não faz |
|---|---|---|
| `models/` | Define tabelas e relações | Consultas, HTTP |
| `controllers/` | Lê e grava no banco; recebe a sessão no construtor e devolve models | Importar FastAPI ou schemas |
| `schemas/` | Define o formato das respostas | Acessar o banco |
| `services/` | Valida parâmetros, chama o controller, devolve o schema ou a página | Consultar o banco direto |
| `web/templates/` | Exibe os dados recebidos | Regra de negócio, consultas |
| `jobs/` | Coleta feeds e envia webhooks, usando os controllers para o banco | Definir rotas |

Todo acesso ao banco passa por um controller, inclusive o dos jobs. Todo router novo precisa ser incluído em `main.py`.

## Stack

- **Backend:** Python 3.12, uv, FastAPI, SQLModel, psycopg 3, pydantic-settings, httpx2 e feedparser. Use `httpx2`, e não `httpx`.
- **Site:** Jinja2 e CSS puro, servidos pelo próprio FastAPI. Sem React, Node.js nem etapa de build.
- **Infra:** Supabase, Telegram, Render e Docker Compose.
- **Qualidade:** pytest e ruff.

## Comandos

Cada comando passa a funcionar quando a etapa correspondente estiver pronta.

```bash
uv sync                                  # instala as dependências
uv run informed                          # API e site em desenvolvimento
uv run python main.py                    # o mesmo, com banco local e uma coleta; só envia ao canal de teste, com TEST_MODE=true
uv run python main.py testes             # sobe o banco de teste e roda pytest e ruff
uv run python -m src.jobs.collector      # uma rodada de coleta e envio
docker compose up -d --wait db-test      # Postgres dos testes
uv run pytest                            # testes
uv run ruff check . && uv run ruff format .
docker compose up --build                # API e site
```

Antes de dar uma tarefa por concluída, rode os testes e o ruff.

## Banco

O banco é o Postgres do Supabase, acessado **direto, com SQLModel** (SQLAlchemy + psycopg 3), pela string de `DATABASE_URL`. Não use a biblioteca `supabase` nem a API REST.

- No Supabase, use a string do *session pooler* (porta 5432): a conexão direta é IPv6.
- `src.database.get_session()` fornece a sessão, injetada no construtor dos controllers. Quem faz `commit` é o controller.
- O que precisa ser atômico vai na mesma transação, como notícias e entrega em `save_new`.
- Escreva consultas com `select()` e os models, não com SQL em texto.
- O RLS fica ligado e sem políticas, para a API pública do Supabase não acessar nada. A conexão do backend é dona das tabelas e não é afetada.
- Mudança de esquema é um novo script numerado em `supabase/`, rodado no SQL Editor, junto com a mudança no model. Não use `create_all`.
- Datas são gravadas em UTC, com fuso.

Tabelas:
- `sources`: slug, nome, URL do feed, `etag`, `last_modified`, última coleta e último erro.
- `articles`: fonte, título, resumo, URL (única), imagem, data de publicação e data de coleta.
- `deliveries`: `payload` (`{"article_ids": [...]}`), status, tentativas e próxima tentativa. A mensagem é montada no momento do envio.

`supabase/01_schema.sql` e `02_sources.sql` já foram aplicados no Supabase; `03_feed_urls.sql` ainda não. Os testes montam o banco com esses mesmos arquivos.

## Fontes RSS

Testadas em 27/12/2026. A URL de cada feed fica na tabela `sources`; `src/jobs/sources.py` guarda só a seção aceita nos feeds que misturam assuntos.

| Jornal | `slug` | URL | Cuidado |
|---|---|---|---|
| G1 | `g1` | `https://g1.globo.com/rss/g1/politica/` | O resumo traz a matéria inteira: use `atom:subtitle` |
| Estadão | `estadao` | `https://www.estadao.com.br/arc/outboundfeeds/feeds/rss/sections/politica/` | Resumo vazio: use um trecho curto de `content:encoded` |
| Folha | `folha_de_sao_paulo` | `https://feeds.folha.uol.com.br/poder/rss091.xml` | Não é UTF-8 e não traz imagens. Nos links, remova o prefixo `https://redir.folha.com.br/...*` |
| O Antagonista | `o_antagonista` | `https://oantagonista.com.br/brasil/feed/` | Não use `/feed/`: mistura entretenimento e turismo |
| CNN Brasil | `cnn_brasil` | `https://www.cnnbrasil.com.br/feed/` | Mistura assuntos: só entram links de `/politica/`. A imagem no texto pode ser de outra matéria: não use |

Regras do coletor:
- Envie `If-None-Match` e `If-Modified-Since`. Em resposta 304, não processe nada.
- Passe os bytes da resposta ao feedparser, para que ele detecte a codificação.
- Remova o HTML dos resumos e normalize a URL antes de comparar duplicatas.
- O erro de uma fonte é registrado e não interrompe as outras.
- O resumo tem no máximo 300 caracteres (`SUMMARY_LIMIT`).
- Ao trocar a URL de um feed, limpe `etag` e `last_modified`: O Antagonista repete o `etag` em feeds diferentes.
- Guarde só título, resumo, imagem e link. **Nunca copie a matéria completa**, por direitos autorais.

## Webhook e Telegram

O bot não é um processo separado: é um token usado pela API. O envio é um POST para `https://api.telegram.org/bot<TELEGRAM_BOT_TOKEN>/sendRichMessage`:

```json
{
  "chat_id": "@nome_do_canal",
  "rich_message": {"html": "<h2>G1 - Manchete</h2><p>Resumo da notícia.</p>"},
  "reply_markup": {
    "inline_keyboard": [[{"text": "Ver notícia", "url": "https://SITE_URL/noticia/123"}]]
  }
}
```

- Todos recebem as mesmas notícias em um canal público, no qual o bot é administrador. O bot só envia: não use polling nem `setWebhook`.
- Escape `<`, `>` e `&` nos textos vindos dos feeds.
- A mensagem tem a foto em `<img>` no topo (só se houver e for `http` ou `https`), `jornal - título` em `<h2>` e o resumo em `<p>` (omitido se vazio). Se o Telegram recusar com erro 400 uma mensagem com foto, ela é reenviada sem a foto na mesma tentativa. Nas mensagens ricas, `\n` não quebra linha: use tags.
- **Modo de teste** (`TEST_MODE=true`): todo envio vai para `TELEGRAM_TEST_CHAT_ID`, nunca para o canal oficial, inclusive com `SITE_URL` em `localhost` (o botão abre a matéria original). O site mostra um painel flutuante (`services/test_panel.py`) que envia uma notícia ou um texto livre. O painel não tem senha: não ligue o modo em produção. `test_panel.js` envia sem trocar de página e mostra o andamento em um aviso acima do painel; sem JavaScript, o resultado abre em uma página.
- O token faz parte da URL. Não registre essa URL em logs nem em mensagens de erro; o httpx2 registra URLs no nível INFO.
- Sem `TELEGRAM_BOT_TOKEN` ou `TELEGRAM_CHAT_ID`, ou com `SITE_URL` em `localhost`, registre a mensagem no log em vez de enviar, e marque a entrega como enviada. Para testes manuais, use um canal separado do oficial.
- A primeira coleta de uma fonte não gera notificações.
- Cada notícia nova tem a sua entrega e a sua mensagem: não há resumo nem limite por rodada. Se o Telegram responder 429, o resto sai nas rodadas seguintes.
- Falhas têm até 5 tentativas, com espera crescente. Depois, o status passa a `failed`. Em erro 429, respeite o `retry_after` da resposta e deixe as outras entregas para a próxima rodada.

## Coleta em produção

Um serviço externo de cron chama `POST /api/jobs/collect` a cada 2 minutos. A chamada dispara a coleta e evita que o Render gratuito durma após 15 minutos sem tráfego.

- A rota exige `Authorization: Bearer <COLLECT_TOKEN>` e compara o token em tempo constante.
- Ela responde 202 e faz a coleta em segundo plano, para não estourar o tempo limite do cron.
- Duas rodadas não podem ocorrer ao mesmo tempo: use uma trava no próprio processo (há uma única instância).
- Cada rodada também reenvia as entregas pendentes.

## Hospedagem

| Peça | Onde | Observação |
|---|---|---|
| Site, API e coletor | Render gratuito | Um único serviço e um único processo, a partir do `Dockerfile`. As 750 horas mensais não cobrem dois serviços sempre ligados |
| Banco | Supabase | |
| Notificações | Telegram | Nada para hospedar |

- O disco do Render é apagado a cada reinício. Não guarde estado em arquivos.
- Os scripts de `supabase/` são aplicados à mão, antes do deploy.

Variáveis de ambiente:

| Variável | Uso |
|---|---|
| `DATABASE_URL` | String de conexão do Postgres (session pooler) |
| `TEST_DATABASE_URL` | Opcional: Postgres local dos testes |
| `SITE_URL` | Endereço público do serviço no Render, usado nos links das mensagens e nas tags Open Graph. Em desenvolvimento, `http://localhost:8000` |
| `TELEGRAM_BOT_TOKEN` | Token do bot, criado no @BotFather |
| `TELEGRAM_CHAT_ID` | Canal, como `@nome_do_canal` |
| `TEST_MODE` | Opcional: `true` manda todo envio ao canal de teste e mostra o painel no site; o padrão é `false` |
| `TELEGRAM_TEST_CHAT_ID` | Canal de teste, usado com `TEST_MODE` |
| `COLLECT_TOKEN` | Protege a rota de coleta |
| `TELEGRAM_URL` | Link do canal, exibido no site. Sem ele, `/notificacoes` diz que o canal ainda não foi aberto |

## API

| Rota | Retorno |
|---|---|
| `GET /api/articles?source=&q=&since=&until=&cursor=` | Lista com filtro por jornal, palavra-chave e período |
| `GET /api/articles/{id}` | Uma notícia |
| `GET /api/sources` | Jornais disponíveis |
| `POST /api/jobs/collect` | 202; inicia uma rodada de coleta (exige token) |
| `GET /health` | Situação do serviço |

As respostas `GET` de `/api` levam `Cache-Control: public, max-age=60` e `ETag`.

## Site

- `/`: apresentação do projeto, com a última notícia de cada jornal. O que existe e o que está planejado aparece em `home.html`: atualize ao concluir uma etapa.
- `/noticias`: lista, 20 por página, com filtro por jornal, palavra-chave e período. Os filtros ficam na URL e valem só para o site, não para as notificações.
- `/noticia/:id`: título, resumo, jornal, data e botão para a matéria original e, ao lado, botões quadrados do WhatsApp e de compartilhar em outros apps (menu do aparelho; some nos navegadores sem ele). Acima do título, "Voltar". O texto compartilhado leva o título, o link e, com `TELEGRAM_URL`, o convite para o canal. O fact check entrará aqui no futuro.
- `/notificacoes`: convite e link para o canal do Telegram.

O site é HTML gerado no servidor com Jinja2, no mesmo processo e endereço da API:

- As rotas das páginas ficam em `services/page.py`, com `include_in_schema=False`, para não aparecerem no Swagger.
- Elas usam os controllers diretamente. Não faça requisições HTTP à própria API.
- Os templates herdam de `web/templates/base.html`. Os arquivos de `web/static/` são servidos em `/static`. Nos templates, use `static_url('arquivo')`, que põe a versão no endereço e evita CSS ou JavaScript antigo no cache do navegador.
- Os filtros são um formulário `GET`, e a paginação são links numerados com `?page=` (a API usa `cursor`). As páginas funcionam sem JavaScript.
- `since` e `until` são dias (`AAAA-MM-DD`) no horário de Brasília, ambos incluídos, no site e na API.
- Mantenha o escape automático do Jinja2: não use `|safe` em textos dos feeds. Só gere links para URLs `http` ou `https`.
- `/noticia/:id` leva as tags Open Graph (título, resumo e imagem), para a prévia ao compartilhar. Notícia inexistente mostra uma página 404 em HTML.
- Site e API têm a mesma origem, então não há CORS.
- Toda página tem as tags Open Graph, com `web/assets/og.png` como imagem (1200 × 630). Em `/noticia/:id`, vale a foto da notícia, se houver.
- Erros 400 e 404 fora de `/api` são páginas HTML (`error.html`); em `/api`, continuam em JSON. A escolha é feita em `main.py`.
- As datas aparecem no horário de Brasília, pelos filtros Jinja2 de `services/page.py`.
- O rodapé leva o crédito de quem criou o projeto e o aviso de que ele está em desenvolvimento.
- O JavaScript do site é pontual. `home.js` só marca o passo da história que está na tela (`data-passo`); as mudanças visuais ficam em `home.css`. `list.js` abre a prévia da notícia enquanto o dedo está sobre ela em `/noticias`. `share.js` abre o menu de compartilhar em `/noticia/:id` e faz o "Voltar" usar o histórico quando a pessoa veio do próprio site.
- Os filtros ocupam uma linha em telas largas e duas nas demais, nunca mais que isso.
- No celular (até 44rem), o menu do cabeçalho abre por um botão (`popover`, sem JavaScript) e a lista não mostra fotos; a foto aparece na prévia.
- `message.html` é a base das páginas de um só recado (avisos e erros).

### Identidade visual

As cores ficam em `web/static/palette.css`, importado por toda página. Use as variáveis, sem repetir os valores no CSS das páginas.

| Variável | Claro | Escuro | Uso |
|---|---|---|---|
| `--papel` | `#fff` | `#0f1b33` | Fundo |
| `--tinta` | `#0f1b33` | `#eef1f8` | Texto |
| `--fio` | `#d5dbe8` | `#2b3a5e` | Divisórias |
| `--acao` | `#1746a2` | `#8fb0ff` | Links e botões (texto do botão em `--papel`) |
| `--azul` | `#1746a2` | igual | Logo em fundo claro |
| `--azul-vivo` | `#3d72e6` | igual | Logo em fundo escuro; não use em texto pequeno |

- Fonte: Jost (400, 500 e 700), com `"Century Gothic", system-ui, sans-serif` como reserva.
- Os azulejos ficam só na logo. Não os use como decoração nas páginas.
- Fotos das notícias aparecem limpas, à esquerda, sem recorte decorativo. Notícia sem foto não reserva espaço para ela. No celular, a lista não mostra fotos. Na lista, o dia e a hora ficam na ponta direita de cada notícia.
- O CSS das páginas fica em `web/static/site.css`, e o da inicial, em `home.css`. Animações respondem ao mouse ou à rolagem e são desligadas com `prefers-reduced-motion`. O contorno de foco é uma linha de 2px em `--acao`. O amarelo (`#f2b705`) existe só no ponto da logo: não o use na interface. Mantenha o nível AA das WCAG 2.1.
- Logo em `web/assets/`: `logo.svg` em fundo claro, `logo-dark.svg` em fundo escuro e `icon.svg` só com o símbolo. Abaixo de 64 px, use `favicon.svg`.

## Convenções

- Código, nomes de tabelas e rotas da API em inglês. Textos do site, documentação e rotas do site em português.
- Anotações de tipo em todas as funções Python.
- Um arquivo por entidade, com o mesmo nome em cada camada: `models/article.py`, `controllers/article.py`, `schemas/article.py`, `services/article.py`.
- `uv run informed` passa por `cli.py`, que confere a configuração antes de importar o app. Variável obrigatória nova precisa de valor falso em `tests/conftest.py`.
- Testes não acessam a internet: use as amostras de `tests/fixtures/`. Os testes de banco usam um Postgres local (`tests/conftest.py`); eles nunca leem `DATABASE_URL`.
- Configurações e segredos vêm do ambiente. Nunca grave tokens ou senhas no código; ao criar uma variável, inclua-a em `.env.example`.
- Não faça commit nem push sem pedido.
- Se uma mudança contrariar este arquivo, atualize-o na mesma tarefa.
