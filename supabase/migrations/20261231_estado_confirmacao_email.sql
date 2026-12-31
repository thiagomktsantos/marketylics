-- =====================================================================
-- Marketylics — estado de confirmação para a tela de reenvio
-- =====================================================================
-- COMO RODAR (manual, uma única vez):
--   1. Abra o painel do Supabase do projeto -> SQL Editor -> New query.
--   2. Cole este arquivo inteiro e clique em Run.
--   3. Requer a migração 20261231_confirmacao_cadastro_admin.sql
--      (coluna email_confirmado_em e perfil criado já no cadastro).
--
-- Por que existe: conta já verificada não recebe e-mail novo de
-- confirmação (o Supabase responde sucesso igual, por segurança), e a
-- tela dizia que um e-mail seria enviado. A leitura direta de
-- perfis_usuario deslogada é barrada pelo RLS, então esta função
-- restrita responde só o estado do e-mail informado —
-- 'confirmada', 'pendente' ou 'inexistente' — sem expor nenhum outro
-- dado da conta.
-- =====================================================================

create or replace function public.estado_confirmacao_email(p_email text)
returns text
language sql
stable
security definer
set search_path = public
set row_security = off
as $$
    select case
        when perfil.user_id is null then 'inexistente'
        when perfil.email_confirmado_em is not null then 'confirmada'
        else 'pendente'
    end
    from (select 1) as base
    left join public.perfis_usuario as perfil
      on lower(perfil.email) = lower(trim(coalesce(p_email, '')))
    limit 1;
$$;

revoke all on function public.estado_confirmacao_email(text) from public;
grant execute on function public.estado_confirmacao_email(text)
    to anon, authenticated;

-- Conferência opcional depois de rodar:
-- select public.estado_confirmacao_email('seu@email.com');
