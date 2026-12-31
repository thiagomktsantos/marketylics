-- Administração → Uso da plataforma: o admin precisa LER ci_dados e
-- atividades de todos os usuários para contar Minha Empresa,
-- concorrentes e coletas/análises de cada conta. Sem política de
-- leitura do admin, o RLS devolve só a linha do próprio admin e as
-- outras contas aparecem como "não preencheu" (—), mesmo preenchidas.
-- Mesmo padrão de perfis_usuario/uso_eventos (eh_admin()).
-- Rode o arquivo inteiro no SQL Editor do Supabase.

alter table public.ci_dados enable row level security;
alter table public.atividades enable row level security;

drop policy if exists "ci: admin lê todos" on public.ci_dados;
create policy "ci: admin lê todos"
    on public.ci_dados for select to authenticated
    using (public.eh_admin());

drop policy if exists "atividades: admin lê todas" on public.atividades;
create policy "atividades: admin lê todas"
    on public.atividades for select to authenticated
    using (public.eh_admin());

grant select on public.ci_dados to authenticated;
grant select on public.atividades to authenticated;
