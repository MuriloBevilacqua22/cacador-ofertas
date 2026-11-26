-- Acesso do site: o navegador só chama estas funções (com a senha do site).
-- As tabelas continuam fechadas pela RLS; as funções rodam como dono (security definer).
create extension if not exists pgcrypto;

create or replace function definir_senha_site(senha text) returns void
language plpgsql security definer set search_path = public, extensions, pg_temp as $$
declare atual text := (select value #>> '{}' from settings where key = 'site_senha');
begin
    if atual is null or crypt(senha, atual) <> atual then
        insert into settings (key, value) values ('site_senha', to_jsonb(crypt(senha, gen_salt('bf'))))
        on conflict (key) do update set value = excluded.value;
    end if;
end $$;

create or replace function _conferir_senha(senha text) returns void
language plpgsql security definer set search_path = public, extensions, pg_temp as $$
declare h text := (select value #>> '{}' from settings where key = 'site_senha');
begin
    if h is null then
        raise exception 'A senha do site ainda não foi configurada (segredo SITE_SENHA).' using errcode = '28000';
    end if;
    if senha is null or crypt(senha, h) <> h then
        perform pg_sleep(1);
        raise exception 'Senha incorreta.' using errcode = '28P01';
    end if;
end $$;

-- Estatísticas de todos os modelos com preço recente ou preço-alvo (mesma regra de coletor/estatisticas.py).
create or replace function _estatisticas(agora timestamptz default now())
returns table (model_id text, nome text, categoria text, condicao text, prioridade text,
               preco numeric, loja text, url text, media_30d numeric, minimo_90d numeric,
               variacao_1d numeric, dias_historico bigint, alvo numeric, alertas boolean)
language sql stable security definer set search_path = public, pg_temp as $$
    with daily as (
        select l.model_id, (p.collected_at at time zone 'America/Sao_Paulo')::date as day,
               min(p.comparable_price) as low
        from prices p join listings l on l.id = p.listing_id
        where l.model_id is not null and p.in_stock and p.collected_at >= agora - interval '92 days'
          and p.collected_at <= agora
        group by 1, 2
    ), today as (select (agora at time zone 'America/Sao_Paulo')::date as d),
    hist as (
        select model_id,
               round(avg(low) filter (where day >= d - 30 and day < d), 2) as avg30,
               min(low) filter (where day >= d - 90 and day < d) as min90,
               min(low) filter (where day = d - 1) as ontem,
               count(*) filter (where day < d) as dias
        from daily, today group by model_id
    ), cur as (
        select distinct on (l.model_id) l.model_id, p.comparable_price as preco, l.store_id, l.url
        from prices p join listings l on l.id = p.listing_id
        where l.model_id is not null and p.in_stock
          and p.collected_at > agora - interval '6 hours' and p.collected_at <= agora
        order by l.model_id, p.comparable_price, p.collected_at desc
    )
    select m.id, m.name, m.category, m.condition, m.priority,
           c.preco, c.store_id, c.url, h.avg30, h.min90,
           case when c.preco is not null and h.ontem > 0
                then round((c.preco - h.ontem) / h.ontem * 100, 1) end,
           coalesce(h.dias, 0), t.target_price, coalesce(t.alerts_enabled, true)
    from models m
    left join cur c on c.model_id = m.id
    left join hist h on h.model_id = m.id
    left join targets t on t.model_id = m.id
    where c.model_id is not null or t.target_price is not null
$$;

create or replace function painel(senha text) returns jsonb
language plpgsql security definer set search_path = public, pg_temp as $$
begin
    perform _conferir_senha(senha);
    return jsonb_build_object(
        'atualizado_em', (select max(finished_at) from runs),
        'lojas', coalesce((select jsonb_agg(to_jsonb(s) order by s.name) from stores s), '[]'),
        'modelos', coalesce((select jsonb_agg(to_jsonb(e)) from _estatisticas() e), '[]'),
        'ajustes', jsonb_build_object(
            'categorias_sem_alerta', coalesce((select value from settings where key = 'categorias_sem_alerta'), '[]'),
            'telegram_ligado', exists (select 1 from settings where key = 'telegram_chat_id')),
        'alertas_recentes', coalesce((
            select jsonb_agg(x) from (
                select a.model_id, m.name as nome, a.sent_at, a.price, a.reason, a.store_id, a.url
                from alerts a join models m on m.id = a.model_id
                order by a.sent_at desc limit 10) x), '[]'));
end $$;

create or replace function historico(senha text, modelo text) returns jsonb
language plpgsql security definer set search_path = public, pg_temp as $$
begin
    perform _conferir_senha(senha);
    return jsonb_build_object(
        'modelo', (select to_jsonb(e) from _estatisticas() e where e.model_id = modelo),
        'info', (select to_jsonb(m) from models m where m.id = modelo),
        'dias', coalesce((
            select jsonb_agg(jsonb_build_object('dia', day, 'menor', low) order by day) from (
                select (p.collected_at at time zone 'America/Sao_Paulo')::date as day, min(p.comparable_price) as low
                from prices p join listings l on l.id = p.listing_id
                where l.model_id = modelo and p.in_stock and p.collected_at >= now() - interval '90 days'
                group by 1) d), '[]'),
        'anuncios', coalesce((
            select jsonb_agg(x order by x.em_estoque desc, x.preco) from (
                select distinct on (l.id) l.store_id as loja, l.title as titulo, l.url, l.seller as vendedor,
                       p.comparable_price as preco, p.price as preco_cheio, p.in_stock as em_estoque,
                       p.collected_at as visto_em
                from listings l join prices p on p.listing_id = l.id
                where l.model_id = modelo and p.collected_at > now() - interval '3 days'
                order by l.id, p.collected_at desc) x), '[]'));
end $$;

create or replace function definir_alvo(senha text, modelo text, preco numeric, ligado boolean default true)
returns void language plpgsql security definer set search_path = public, pg_temp as $$
begin
    perform _conferir_senha(senha);
    if preco is not null and preco <= 0 then
        raise exception 'O preço-alvo precisa ser maior que zero.';
    end if;
    insert into targets (model_id, target_price, alerts_enabled, updated_at)
    values (modelo, preco, coalesce(ligado, true), now())
    on conflict (model_id) do update set target_price = excluded.target_price,
        alerts_enabled = excluded.alerts_enabled, updated_at = now();
end $$;

create or replace function definir_categorias_sem_alerta(senha text, categorias text[])
returns void language plpgsql security definer set search_path = public, pg_temp as $$
begin
    perform _conferir_senha(senha);
    insert into settings (key, value) values ('categorias_sem_alerta', to_jsonb(coalesce(categorias, '{}')))
    on conflict (key) do update set value = excluded.value;
end $$;

-- Só o que o site precisa fica aberto para a chave pública (anon).
revoke execute on function definir_senha_site(text), _conferir_senha(text), _estatisticas(timestamptz),
    painel(text), historico(text, text), definir_alvo(text, text, numeric, boolean),
    definir_categorias_sem_alerta(text, text[]) from public;
-- No Supabase as funções novas já nascem liberadas para anon/authenticated:
-- tirar de todas e devolver só as do site.
do $$
begin
    if exists (select 1 from pg_roles where rolname = 'anon') then
        revoke execute on function definir_senha_site(text), _conferir_senha(text), _estatisticas(timestamptz),
            painel(text), historico(text, text), definir_alvo(text, text, numeric, boolean),
            definir_categorias_sem_alerta(text, text[]) from anon, authenticated;
        grant execute on function painel(text), historico(text, text),
            definir_alvo(text, text, numeric, boolean), definir_categorias_sem_alerta(text, text[]) to anon;
    end if;
end $$;
