-- =====================================================================
-- Marketylics — Administração: Uso e custos
-- =====================================================================
-- COMO RODAR (manual, uma única vez):
--   1. Abra o painel do Supabase do projeto -> SQL Editor -> New query.
--   2. Cole este arquivo inteiro e clique em Run.
--   3. Recarregue a plataforma e abra Administração -> Uso e custos.
--
-- Pré-requisito: a migração 20261216_planos_admin.sql já rodada (é ela
-- que cria perfis_usuario e a função eh_admin()).
--
-- O que esta migração cria:
--   * public.uso_eventos: um evento por chamada/operação medida
--     (Gemini/tokens, Apify, RapidAPI, R2/mídias, OCR, Whisper etc.).
--   * public.admin_resumo_supabase(): tamanho do banco, tabelas,
--     linhas estimadas e contagens internas para o painel.
--
-- Segurança:
--   * RLS ligado. Usuário comum só insere evento em nome dele mesmo e
--     não lê o consolidado. Admin lê todos os eventos.
--   * O worker externo com service role continua conseguindo inserir
--     eventos de OCR (service role ignora RLS, como já acontece hoje).
--   * Nenhum segredo deve ser gravado em metadados.
-- =====================================================================

create table if not exists public.uso_eventos (
    id               bigint generated always as identity primary key,
    user_id          uuid references auth.users (id) on delete set null,
    fornecedor       text not null default 'outro'
                     check (fornecedor in (
                         'gemini', 'apify', 'rapidapi', 'supabase',
                         'cloudflare_r2', 'local', 'outro'
                     )),
    servico          text not null default '',
    operacao         text not null default '',
    quantidade       numeric not null default 1 check (quantidade >= 0),
    unidade          text not null default 'evento',
    tokens_entrada   bigint not null default 0 check (tokens_entrada >= 0),
    tokens_saida     bigint not null default 0 check (tokens_saida >= 0),
    tokens_cache     bigint not null default 0 check (tokens_cache >= 0),
    tokens_total     bigint not null default 0 check (tokens_total >= 0),
    bytes_quantidade bigint not null default 0 check (bytes_quantidade >= 0),
    duracao_ms       bigint not null default 0 check (duracao_ms >= 0),
    custo_usd        numeric(14, 8) not null default 0 check (custo_usd >= 0),
    custo_fonte      text not null default 'estimado',
    status           text not null default 'sucesso',
    metadados        jsonb not null default '{}'::jsonb,
    criado_em        timestamptz not null default now()
);

create index if not exists uso_eventos_criado_em_idx
    on public.uso_eventos (criado_em desc);
create index if not exists uso_eventos_usuario_data_idx
    on public.uso_eventos (user_id, criado_em desc);
create index if not exists uso_eventos_fornecedor_data_idx
    on public.uso_eventos (fornecedor, criado_em desc);

alter table public.uso_eventos enable row level security;

drop policy if exists "uso: inserir o próprio" on public.uso_eventos;
create policy "uso: inserir o próprio"
    on public.uso_eventos for insert to authenticated
    with check (auth.uid() = user_id);

drop policy if exists "uso: admin lê todos" on public.uso_eventos;
create policy "uso: admin lê todos"
    on public.uso_eventos for select to authenticated
    using (public.eh_admin());

grant select, insert on public.uso_eventos to authenticated;
grant usage, select on sequence public.uso_eventos_id_seq to authenticated;

-- ---------------------------------------------------------------------
-- Resumo interno do Supabase para o painel.
-- SECURITY DEFINER porque tamanho de banco/tabelas e auth.users não são
-- legíveis pelo usuário comum; a primeira coisa que a função faz é
-- exigir eh_admin(). Retorna só números agregados, sem conteúdo.
-- ---------------------------------------------------------------------
create or replace function public.admin_resumo_supabase()
returns jsonb
language plpgsql
stable
security definer
set search_path = public, pg_catalog
set row_security = off
as $$
declare
    v_tabelas jsonb;
    v_resultado jsonb;
begin
    if not public.eh_admin() then
        raise exception 'Somente administradores podem ver o uso do Supabase.';
    end if;

    select coalesce(jsonb_agg(tabela order by tabela_bytes desc), '[]'::jsonb)
      into v_tabelas
      from (
          select
              c.relname as tabela,
              pg_total_relation_size(c.oid) as tabela_bytes,
              pg_relation_size(c.oid) as dados_bytes,
              pg_indexes_size(c.oid) as indices_bytes,
              greatest(c.reltuples, 0)::bigint as linhas_estimadas
            from pg_class c
            join pg_namespace n on n.oid = c.relnamespace
           where n.nspname = 'public'
             and c.relkind in ('r', 'p')
           order by pg_total_relation_size(c.oid) desc
           limit 30
      ) as tamanhos;

    select jsonb_build_object(
        'banco_bytes', pg_database_size(current_database()),
        'usuarios_auth', (select count(*) from auth.users),
        'perfis', (select count(*) from public.perfis_usuario),
        'atividades', (
            select count(*) from public.atividades
        ),
        'midias', (
            select count(*) from public.midias
        ),
        'midias_bytes', (
            select coalesce(sum(tamanho_bytes), 0) from public.midias
        ),
        'eventos_uso', (select count(*) from public.uso_eventos),
        'tabelas', v_tabelas,
        'gerado_em', now()
    ) into v_resultado;

    return v_resultado;
end;
$$;

revoke all on function public.admin_resumo_supabase() from public;
grant execute on function public.admin_resumo_supabase() to authenticated;
