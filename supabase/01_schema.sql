-- Tabelas. Já aplicado no Supabase; guardado para os testes e para bancos novos.
begin;

create table public.sources (
    id              bigint generated always as identity primary key,
    slug            text not null unique,
    name            text not null,
    etag            text,
    last_modified   text,
    last_fetched_at timestamptz,
    last_error      text
);

create table public.articles (
    id           bigint generated always as identity primary key,
    source_id    bigint not null references public.sources (id),
    title        text not null,
    summary      text not null default '',
    url          text not null unique,
    image_url    text,
    published_at timestamptz not null,
    collected_at timestamptz not null default now()
);

create index articles_published_idx on public.articles (published_at desc, id desc);
create index articles_source_published_idx on public.articles (source_id, published_at desc, id desc);

create table public.deliveries (
    id              bigint generated always as identity primary key,
    payload         jsonb not null,
    status          text not null default 'pending'
                    check (status in ('pending', 'sent', 'failed')),
    attempts        integer not null default 0 check (attempts >= 0),
    next_attempt_at timestamptz not null default now(),
    last_error      text,
    created_at      timestamptz not null default now(),
    sent_at         timestamptz
);

create index deliveries_pending_idx on public.deliveries (next_attempt_at)
    where status = 'pending';

create table public.alembic_version (
    version_num varchar(32) not null,
    constraint alembic_version_pkc primary key (version_num)
);
insert into public.alembic_version (version_num) values ('0001');

-- bloqueia o acesso pela API REST pública do Supabase
alter table public.sources         enable row level security;
alter table public.articles        enable row level security;
alter table public.deliveries      enable row level security;
alter table public.alembic_version enable row level security;

insert into public.sources (slug, name) values
    ('g1', 'G1'),
    ('estadao', 'Estadão'),
    ('folha', 'Folha de S.Paulo'),
    ('antagonista', 'O Antagonista');

commit;
