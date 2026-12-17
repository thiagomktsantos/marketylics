-- =====================================================================
-- Marketylics — data real de criação da conta na Administração
-- =====================================================================
-- COMO RODAR (manual, uma única vez):
--   1. Abra o painel do Supabase do projeto -> SQL Editor -> New query.
--   2. Cole este arquivo inteiro e clique em Run.
--   3. Recarregue a página Administração -> Planos dos usuários.
--
-- Por que existe: perfis_usuario.criado_em é a data em que o perfil de
-- planos foi criado (para contas antigas, a data da migração de planos),
-- não a data em que a conta foi criada. A coluna conta_criada_em guarda
-- auth.users.created_at, que é a data real da conta.
-- =====================================================================

alter table public.perfis_usuario
    add column if not exists conta_criada_em timestamptz;

update public.perfis_usuario as perfil
   set conta_criada_em = usuario.created_at
  from auth.users as usuario
 where usuario.id = perfil.user_id
   and perfil.conta_criada_em is distinct from usuario.created_at;

create index if not exists perfis_usuario_conta_criada_em_idx
    on public.perfis_usuario (conta_criada_em);

-- Mantém a proteção existente e passa a preencher/preservar a data real
-- da conta. Usuário autenticado (inclusive admin pela plataforma) não
-- altera conta_criada_em; correções só pelo SQL Editor/service role.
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
               or new.user_id is distinct from old.user_id then
                raise exception 'Somente administradores podem alterar plano ou permissões.';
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

-- Conferência opcional depois de rodar:
-- select email, conta_criada_em, criado_em, plano, is_admin
--   from public.perfis_usuario
--  order by conta_criada_em;
