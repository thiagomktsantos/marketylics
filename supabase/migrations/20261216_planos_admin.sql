-- =====================================================================
-- Marketylics — sistema de planos + administração
-- =====================================================================
-- COMO RODAR (manual, uma única vez):
--   1. Abra o painel do Supabase do projeto -> SQL Editor -> New query.
--   2. Cole este arquivo inteiro e clique em Run.
--   3. Promova o primeiro admin (troque pelo e-mail que você usa para
--      logar na plataforma) rodando depois, no mesmo SQL Editor:
--
--        update public.perfis_usuario
--           set is_admin = true
--         where lower(email) = lower('SEU-EMAIL-DE-LOGIN@exemplo.com');
--
--      Se o seu usuário ainda não tiver perfil (nunca logou depois da
--      migração), logue uma vez na plataforma e rode o update de novo.
--   4. Nos secrets do app (Streamlit), defina:
--        ADMIN_EMAILS = "seu-email-de-login@exemplo.com"
--      Isso libera o item "Administração" no menu. Quem autoriza ler e
--      alterar os planos de todos é o is_admin = true no banco (passo
--      3) — o secret sozinho não dá acesso aos dados, por desenho.
--
-- Plano de usuário novo: nasce "pro" enquanto durar o teste (chave
-- plano_padrao_novos_usuarios em config_sistema). No lançamento, troque
-- para "free" na página Administração da plataforma (ou por SQL:
--   update public.config_sistema set valor = 'free'
--    where chave = 'plano_padrao_novos_usuarios';)
-- e ajuste também o secret PLANO_PADRAO_NOVOS_USUARIOS do app.
--
-- Segurança (resumo):
--   * RLS ligado nas duas tabelas.
--   * Usuário comum lê só o próprio perfil e não consegue alterar
--     plano/is_admin (nem do próprio perfil): quem barra é o trigger
--     proteger_perfis_usuario, mesmo que ele tente direto pela API.
--   * Admin (is_admin no próprio perfil) lê e atualiza todos.
--   * A função eh_admin() é SECURITY DEFINER para a política de admin
--     não cair em recursão de RLS na própria tabela.
-- =====================================================================

create table if not exists public.perfis_usuario (
    user_id      uuid primary key references auth.users (id) on delete cascade,
    email        text,
    plano        text not null default 'pro'
                 check (plano in ('free', 'starter', 'pro', 'agencia')),
    is_admin     boolean not null default false,
    criado_em    timestamptz not null default now(),
    atualizado_em timestamptz not null default now()
);

create index if not exists perfis_usuario_email_idx
    on public.perfis_usuario (lower(email));

create table if not exists public.config_sistema (
    chave text primary key,
    valor text not null
);

insert into public.config_sistema (chave, valor)
values ('plano_padrao_novos_usuarios', 'pro')
on conflict (chave) do nothing;

-- ---------------------------------------------------------------------
-- eh_admin(): o usuário logado é admin?
-- SECURITY DEFINER + row_security desligado dentro da função evita a
-- recursão infinita que uma política "admin lê todos" teria ao consultar
-- a própria tabela protegida por RLS.
-- ---------------------------------------------------------------------
create or replace function public.eh_admin()
returns boolean
language sql
stable
security definer
set search_path = public
set row_security = off
as $$
    select exists (
        select 1
          from public.perfis_usuario
         where user_id = auth.uid()
           and is_admin
    );
$$;

revoke all on function public.eh_admin() from public;
grant execute on function public.eh_admin() to authenticated;

-- ---------------------------------------------------------------------
-- Trigger de proteção: usuário comum não se autopromove.
--   * INSERT: força is_admin = false e plano = padrão configurado,
--     exceto quando quem insere é admin ou o SQL Editor/service role
--     (auth.uid() nulo).
--   * UPDATE: usuário comum só pode mexer no próprio e-mail; tentar
--     mudar plano, is_admin ou user_id levanta erro.
--   * atualizado_em é sempre renovado.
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
        new.criado_em := coalesce(new.criado_em, now());
        new.atualizado_em := now();
        return new;
    end if;

    -- UPDATE
    if auth.uid() is not null and not public.eh_admin() then
        if new.plano is distinct from old.plano
           or new.is_admin is distinct from old.is_admin
           or new.user_id is distinct from old.user_id then
            raise exception 'Somente administradores podem alterar plano ou permissões.';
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
-- RLS
-- ---------------------------------------------------------------------
alter table public.perfis_usuario enable row level security;
alter table public.config_sistema enable row level security;

drop policy if exists "perfil: ler o próprio" on public.perfis_usuario;
create policy "perfil: ler o próprio"
    on public.perfis_usuario for select to authenticated
    using (auth.uid() = user_id);

drop policy if exists "perfil: admin lê todos" on public.perfis_usuario;
create policy "perfil: admin lê todos"
    on public.perfis_usuario for select to authenticated
    using (public.eh_admin());

drop policy if exists "perfil: criar o próprio" on public.perfis_usuario;
create policy "perfil: criar o próprio"
    on public.perfis_usuario for insert to authenticated
    with check (auth.uid() = user_id);

drop policy if exists "perfil: atualizar o próprio (sem plano/admin)" on public.perfis_usuario;
create policy "perfil: atualizar o próprio (sem plano/admin)"
    on public.perfis_usuario for update to authenticated
    using (auth.uid() = user_id)
    with check (auth.uid() = user_id);

drop policy if exists "perfil: admin atualiza todos" on public.perfis_usuario;
create policy "perfil: admin atualiza todos"
    on public.perfis_usuario for update to authenticated
    using (public.eh_admin())
    with check (public.eh_admin());

drop policy if exists "config: autenticado lê" on public.config_sistema;
create policy "config: autenticado lê"
    on public.config_sistema for select to authenticated
    using (true);

drop policy if exists "config: admin atualiza" on public.config_sistema;
create policy "config: admin atualiza"
    on public.config_sistema for update to authenticated
    using (public.eh_admin())
    with check (public.eh_admin());

grant select, insert, update on public.perfis_usuario to authenticated;
grant select, update on public.config_sistema to authenticated;

-- ---------------------------------------------------------------------
-- Backfill: quem já tem conta ganha perfil agora (plano "pro", período
-- de teste), para já aparecer na página Administração. Quem logar
-- depois é criado pelo app no primeiro login.
-- ---------------------------------------------------------------------
insert into public.perfis_usuario (user_id, email, plano, is_admin)
select id, email, 'pro', false
  from auth.users
on conflict (user_id) do nothing;
