-- Corrige as URLs de dois feeds. Rode no SQL Editor do Supabase.
-- O /feed/ de O Antagonista mistura entretenimento e turismo.
begin;

-- etag e last_modified são da URL antiga: O Antagonista repete o etag entre os dois feeds.
update public.sources
    set url = 'https://oantagonista.com.br/brasil/feed/', etag = null, last_modified = null
    where slug = 'o_antagonista';

update public.sources
    set url = 'https://g1.globo.com/rss/g1/politica/', etag = null, last_modified = null
    where slug = 'g1';

commit;
