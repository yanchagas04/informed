-- URLs dos feeds. Já aplicado no Supabase.
begin;

alter table public.sources add column url text;

update public.sources set slug = 'folha_de_sao_paulo' where slug = 'folha';
update public.sources set slug = 'o_antagonista' where slug = 'antagonista';

insert into public.sources (slug, name, url) values
    ('g1', 'G1', 'https://g1.globo.com/rss/g1/politica'),
    ('estadao', 'Estadão', 'https://www.estadao.com.br/arc/outboundfeeds/feeds/rss/sections/politica/'),
    ('folha_de_sao_paulo', 'Folha de São Paulo', 'https://feeds.folha.uol.com.br/poder/rss091.xml'),
    ('o_antagonista', 'O Antagonista', 'https://oantagonista.com.br/feed/'),
    ('cnn_brasil', 'CNN Brasil', 'https://www.cnnbrasil.com.br/feed/')
on conflict (slug) do update
    set name = excluded.name,
        url  = excluded.url;

alter table public.sources alter column url set not null;

commit;
