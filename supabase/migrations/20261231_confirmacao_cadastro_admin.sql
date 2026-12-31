-- =====================================================================
-- Marketylics — conta pendente de confirmação visível na Administração
-- =====================================================================
-- COMO RODAR (manual, uma única vez):
--   1. Abra o painel do Supabase do projeto -> SQL Editor -> New query.
--   2. Cole este arquivo inteiro e clique em Run.
--   3. Recarregue a página Administração -> Planos dos usuários.
--
-- Por que existe: perfis_usuario só era criado no primeiro login, então
-- quem se cadastrava e não confirmava o e-mail não aparecia na
-- Administração — não dava nem para reenviar a confirmação para a
-- pessoa. Esta migração:
--   * cria a coluna email_confirmado_em (auth.users.email_confirmed_at);
--   * cria o perfil de quem já tem conta e ainda não tem perfil,
--     inclusive contas pendentes de confirmação;
--   * passa a criar o perfil já no cadastro (trigger em auth.users) e
--     a manter e-mail/confirmação sincronizados quando a pessoa
--     confirma pelo link.
-- =====================================================================

alter table public.perfis_usuario
    add column if not exists email_confirmado_em timestamptz;

-- Backfill: toda conta existente ganha perfil (pendente ou não) e a
-- data real de confirmação. Plano padrão do sistema para quem entra
-- agora; quem já tem perfil não é alterado aqui.
insert into public.perfis_usuario (
    user_id, email, plano, is_admin, conta_criada_em, email_confirmado_em
)
select
    usuario.id,
    usuario.email,
    coalesce(
        (
            select valor
              from public.config_sistema
             where chave = 'plano_padrao_novos_usuarios'
               and valor in ('free', 'starter', 'pro', 'agencia')
        ),
        'pro'
    ),
    false,
    usuario.created_at,
    usuario.email_confirmed_at
  from auth.users as usuario
on conflict (user_id) do nothing;

update public.perfis_usuario as perfil
   set email_confirmado_em = usuario.email_confirmed_at,
       conta_criada_em = coalesce(perfil.conta_criada_em, usuario.created_at)
  from auth.users as usuario
 where usuario.id = perfil.user_id
   and (
       perfil.email_confirmado_em is distinct from usuario.email_confirmed_at
       or perfil.conta_criada_em is null
   );

-- ---------------------------------------------------------------------
-- Proteção atualizada: mantém tudo que já existia (plano, is_admin,
-- conta_criada_em, bloqueado) e passa a proteger também
-- email_confirmado_em — usuário autenticado não altera a própria
-- confirmação pela plataforma; só o trigger de auth.users e o SQL
-- Editor/service role mexem nela.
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
    v_email_confirmado_em timestamptz;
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
        select created_at, email_confirmed_at
          into v_conta_criada_em, v_email_confirmado_em
          from auth.users
         where id = new.user_id;
        new.conta_criada_em := coalesce(v_conta_criada_em, new.conta_criada_em, now());
        new.email_confirmado_em := v_email_confirmado_em;
        new.criado_em := coalesce(new.criado_em, now());
        new.atualizado_em := now();
        return new;
    end if;

    -- UPDATE
    if auth.uid() is not null then
        new.conta_criada_em := old.conta_criada_em;
        new.email_confirmado_em := old.email_confirmado_em;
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
-- Perfil já no cadastro: trigger em auth.users cria a linha em
-- perfis_usuario assim que a conta nasce (mesmo pendente de
-- confirmação) e sincroniza e-mail/confirmação nas alterações.
-- SECURITY DEFINER porque quem se cadastra ainda não tem sessão nem
-- permissão de insert em nome de outro usuário.
-- ---------------------------------------------------------------------
create or replace function public.sincronizar_perfil_auth()
returns trigger
language plpgsql
security definer
set search_path = public
set row_security = off
as $$
declare
    v_plano_padrao text;
begin
    if tg_op = 'INSERT' then
        select valor into v_plano_padrao
          from public.config_sistema
         where chave = 'plano_padrao_novos_usuarios';
        if v_plano_padrao not in ('free', 'starter', 'pro', 'agencia') then
            v_plano_padrao := 'pro';
        end if;
        insert into public.perfis_usuario (
            user_id, email, plano, is_admin,
            conta_criada_em, email_confirmado_em
        )
        values (
            new.id, new.email, v_plano_padrao, false,
            new.created_at, new.email_confirmed_at
        )
        on conflict (user_id) do nothing;
        return new;
    end if;

    -- UPDATE: confirmação pelo link e troca de e-mail refletem no perfil.
    update public.perfis_usuario
       set email = new.email,
           email_confirmado_em = new.email_confirmed_at
     where user_id = new.id
       and (
           email is distinct from new.email
           or email_confirmado_em is distinct from new.email_confirmed_at
       );
    return new;
end;
$$;

drop trigger if exists sincronizar_perfil_auth_insert on auth.users;
create trigger sincronizar_perfil_auth_insert
    after insert on auth.users
    for each row execute function public.sincronizar_perfil_auth();

drop trigger if exists sincronizar_perfil_auth_update on auth.users;
create trigger sincronizar_perfil_auth_update
    after update of email, email_confirmed_at on auth.users
    for each row execute function public.sincronizar_perfil_auth();

-- Conferência opcional depois de rodar (pendentes primeiro):
-- select email, conta_criada_em, email_confirmado_em, plano
--   from public.perfis_usuario
--  order by email_confirmado_em nulls first, conta_criada_em;
