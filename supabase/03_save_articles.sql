-- Rode no SQL Editor do Supabase, depois dos scripts das tabelas e das fontes.
begin;

-- Grava as notícias novas e, na mesma transação, a entrega pendente.
create or replace function public.save_articles(
    p_source_id bigint,
    p_articles  jsonb,
    p_notify    boolean
)
returns setof public.articles
language sql
set search_path = ''
as $$
    with inserted as (
        insert into public.articles (source_id, title, summary, url, image_url, published_at)
        select p_source_id, a.title, coalesce(a.summary, ''), a.url, a.image_url, a.published_at
        from jsonb_to_recordset(p_articles) as a(
            title text, summary text, url text, image_url text, published_at timestamptz
        )
        on conflict (url) do nothing
        returning *
    ),
    queued as (
        insert into public.deliveries (payload)
        select jsonb_build_object('article_ids', jsonb_agg(id order by published_at, id))
        from inserted
        where p_notify
        having count(*) > 0
    )
    select * from inserted;
$$;

revoke execute on function public.save_articles(bigint, jsonb, boolean)
    from public, anon, authenticated;
grant execute on function public.save_articles(bigint, jsonb, boolean) to service_role;

-- Acesso do backend às tabelas pela API do Supabase.
grant usage on schema public to service_role;
grant select, insert, update, delete
    on public.sources, public.articles, public.deliveries
    to service_role;

commit;
