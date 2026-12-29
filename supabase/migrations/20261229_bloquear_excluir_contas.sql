-- =====================================================================
-- Marketylics — Administração: bloquear e excluir contas
-- =====================================================================
-- COMO RODAR (manual, uma única vez):
--   1. Abra o painel do Supabase do projeto -> SQL Editor -> New query.
--   2. Cole este arquivo inteiro e clique em Run.
--   3. Recarregue a plataforma e abra Administração -> aba Usuários:
--      cada usuário comum ganha as ações Bloquear e Excluir.
--
-- Pré-requisitos: as migrações 20261216_planos_admin.sql e
-- 20261217_conta_criada_em.sql já rodadas (perfis_usuario, eh_admin()
-- e conta_criada_em).
--
-- O que esta migração cria:
--   * perfis_usuario.bloqueado / bloqueado_em: conta bloqueada não
--     entra na plataforma (o app confere no login, na restauração de
--     sessão e periodicamente com a sessão aberta). Os dados ficam.
--   * public.admin_acoes_log: registro de quem bloqueou, desbloqueou
--     ou excluiu quem, e quando.
--   * public.admin_definir_bloqueio(user_id, bloquear): bloqueia ou
--     desbloqueia com as proteções abaixo e grava o log.
--   * public.admin_excluir_usuario(user_id): apaga os dados do
--     usuário (ci_dados, atividades, midias, midias_falhas,
--     uso_eventos, uso_organizacao, perfis_usuario) e a conta em
--     auth.users — definitivo, sem volta. As mídias já enviadas ao
--     armazenamento externo (R2) NÃO são apagadas por esta função;
--     só as linhas do banco que apontam para elas.
--
-- Proteções (valem mesmo chamando direto pela API):
--   * Só admin (is_admin no banco) chama as duas funções.
--   * Admin não bloqueia nem exclui a si mesmo.
--   * Conta de outro admin não é bloqueada nem excluída direto:
--     primeiro remove-se o Admin na planilha da Administração.
--   * Usuário comum não altera o próprio bloqueado (trigger).
--
-- Sem esta migração, a plataforma continua funcionando como antes e
-- a aba Usuários mostra um aviso pedindo para rodar este arquivo;
-- as ações de bloquear/excluir ficam indisponíveis até lá.
-- =====================================================================

alter table public.perfis_usuario
    add column if not exists bloqueado boolean not null default false;
alter table public.perfis_usuario
    add column if not exists bloqueado_em timestamptz;

create table if not exists public.admin_acoes_log (
    id            bigint generated always as identity primary key,
    admin_user_id uuid,
    admin_email   text,
    acao          text not null
                  check (acao in ('bloquear', 'desbloquear', 'excluir')),
    alvo_user_id  uuid,
    alvo_email    text,
    criado_em     timestamptz not null default now()
);

create index if not exists admin_acoes_log_criado_em_idx
    on public.admin_acoes_log (criado_em desc);

alter table public.admin_acoes_log enable row level security;

drop policy if exists "log admin: admin lê" on public.admin_acoes_log;
create policy "log admin: admin lê"
    on public.admin_acoes_log for select to authenticated
    using (public.eh_admin());

grant select on public.admin_acoes_log to authenticated;

-- ---------------------------------------------------------------------
-- Trigger de proteção atualizado: mantém tudo que já existia (plano,
-- is_admin, conta_criada_em) e passa a proteger também bloqueado.
-- ---------------------------------------------------------------------
create or replace function public.proteger_perfis_usuario()
returns trigger
language plpgsql
security definer
set search_path = public
set row_security = off
as $$
declare
    v_plano_padrao text;
    v_conta_criada_em timestamptz;
begin
    if tg_op = 'INSERT' then
        if auth.uid() is not null and not public.eh_admin() then
            select valor into v_plano_padrao
              from public.config_sistema
             where chave = 'plano_padrao_novos_usuarios';
            if v_plano_padrao not in ('free', 'starter', 'pro', 'agencia') then
                v_plano_padrao := 'pro';
            end if;
            new.plano := v_plano_padrao;
            new.is_admin := false;
            new.bloqueado := false;
            new.bloqueado_em := null;
        end if;
        select created_at into v_conta_criada_em
          from auth.users
         where id = new.user_id;
        new.conta_criada_em := coalesce(v_conta_criada_em, new.conta_criada_em, now());
        new.criado_em := coalesce(new.criado_em, now());
        new.atualizado_em := now();
        return new;
    end if;

    -- UPDATE
    if auth.uid() is not null then
        new.conta_criada_em := old.conta_criada_em;
        new.criado_em := old.criado_em;
        if not public.eh_admin() then
            if new.plano is distinct from old.plano
               or new.is_admin is distinct from old.is_admin
               or new.bloqueado is distinct from old.bloqueado
               or new.user_id is distinct from old.user_id then
                raise exception 'Somente administradores podem alterar plano ou permissões.';
            end if;
            new.bloqueado_em := old.bloqueado_em;
        else
            if new.bloqueado and new.user_id = auth.uid() then
                raise exception 'Você não pode bloquear a sua própria conta.';
            end if;
            if new.bloqueado and new.is_admin then
                raise exception 'Conta de administrador não pode ser bloqueada. Remova o Admin antes.';
            end if;
            if new.bloqueado and not old.bloqueado then
                new.bloqueado_em := now();
            elsif not new.bloqueado then
                new.bloqueado_em := null;
            else
                new.bloqueado_em := old.bloqueado_em;
            end if;
        end if;
    end if;
    new.atualizado_em := now();
    return new;
end;
$$;

drop trigger if exists proteger_perfis_usuario on public.perfis_usuario;
create trigger proteger_perfis_usuario
    before insert or update on public.perfis_usuario
    for each row execute function public.proteger_perfis_usuario();

-- ---------------------------------------------------------------------
-- Bloquear / desbloquear (com log). SECURITY DEFINER porque o log não
-- aceita insert direto do cliente; a primeira coisa é exigir admin.
-- ---------------------------------------------------------------------
create or replace function public.admin_definir_bloqueio(
    p_user_id uuid,
    p_bloquear boolean
)
returns jsonb
language plpgsql
security definer
set search_path = public
set row_security = off
as $$
declare
    v_alvo public.perfis_usuario%rowtype;
    v_admin_email text;
begin
    if not public.eh_admin() then
        raise exception 'Somente administradores podem bloquear contas.';
    end if;
    if p_user_id is null or p_user_id = auth.uid() then
        raise exception 'Você não pode bloquear nem desbloquear a sua própria conta.';
    end if;

    select * into v_alvo
      from public.perfis_usuario
     where user_id = p_user_id;
    if not found then
        raise exception 'Usuário não encontrado.';
    end if;
    if v_alvo.is_admin then
        raise exception 'Conta de administrador não pode ser bloqueada. Remova o Admin antes.';
    end if;

    update public.perfis_usuario
       set bloqueado = p_bloquear
     where user_id = p_user_id;

    select email into v_admin_email from auth.users where id = auth.uid();
    insert into public.admin_acoes_log
        (admin_user_id, admin_email, acao, alvo_user_id, alvo_email)
    values
        (auth.uid(), v_admin_email,
         case when p_bloquear then 'bloquear' else 'desbloquear' end,
         p_user_id, v_alvo.email);

    return jsonb_build_object(
        'user_id', p_user_id,
        'email', v_alvo.email,
        'bloqueado', p_bloquear
    );
end;
$$;

revoke all on function public.admin_definir_bloqueio(uuid, boolean) from public;
grant execute on function public.admin_definir_bloqueio(uuid, boolean)
    to authenticated;

-- ---------------------------------------------------------------------
-- Excluir conta e dados (definitivo). Apaga as linhas do usuário nas
-- tabelas conhecidas que existirem e, por último, auth.users (o que
-- também derruba sessões/refresh tokens da conta). Não apaga arquivos
-- já enviados ao R2 — só as referências no banco.
-- ---------------------------------------------------------------------
create or replace function public.admin_excluir_usuario(p_user_id uuid)
returns jsonb
language plpgsql
security definer
set search_path = public
set row_security = off
as $$
declare
    v_alvo public.perfis_usuario%rowtype;
    v_admin_email text;
    v_tabela text;
    v_apagadas bigint;
    v_resumo jsonb := '{}'::jsonb;
begin
    if not public.eh_admin() then
        raise exception 'Somente administradores podem excluir contas.';
    end if;
    if p_user_id is null or p_user_id = auth.uid() then
        raise exception 'Você não pode excluir a sua própria conta.';
    end if;

    select * into v_alvo
      from public.perfis_usuario
     where user_id = p_user_id;
    if not found then
        raise exception 'Usuário não encontrado.';
    end if;
    if v_alvo.is_admin then
        raise exception 'Conta de administrador não pode ser excluída. Remova o Admin antes.';
    end if;

    select email into v_admin_email from auth.users where id = auth.uid();
    insert into public.admin_acoes_log
        (admin_user_id, admin_email, acao, alvo_user_id, alvo_email)
    values
        (auth.uid(), v_admin_email, 'excluir', p_user_id, v_alvo.email);

    foreach v_tabela in array array[
        'ci_dados', 'atividades', 'midias', 'midias_falhas',
        'uso_eventos', 'uso_organizacao'
    ] loop
        if to_regclass('public.' || v_tabela) is not null then
            execute format(
                'delete from public.%I where user_id = $1', v_tabela
            ) using p_user_id;
            get diagnostics v_apagadas = row_count;
            v_resumo := v_resumo || jsonb_build_object(v_tabela, v_apagadas);
        end if;
    end loop;

    delete from public.perfis_usuario where user_id = p_user_id;
    get diagnostics v_apagadas = row_count;
    v_resumo := v_resumo || jsonb_build_object('perfis_usuario', v_apagadas);

    delete from auth.users where id = p_user_id;
    get diagnostics v_apagadas = row_count;
    v_resumo := v_resumo || jsonb_build_object('auth_users', v_apagadas);

    return jsonb_build_object(
        'user_id', p_user_id,
        'email', v_alvo.email,
        'apagadas', v_resumo
    );
end;
$$;

revoke all on function public.admin_excluir_usuario(uuid) from public;
grant execute on function public.admin_excluir_usuario(uuid)
    to authenticated;

-- Conferência opcional depois de rodar:
-- select email, plano, is_admin, bloqueado, bloqueado_em
--   from public.perfis_usuario order by conta_criada_em;
-- select * from public.admin_acoes_log order by criado_em desc limit 20;
