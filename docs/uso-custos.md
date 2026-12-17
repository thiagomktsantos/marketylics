# Administração — Uso e custos

Página: **Administração → Uso e custos**.

## O que é medido pela plataforma

Depois do deploy e da migração, cada operação relevante grava um evento em
`public.uso_eventos`:

- Gemini: chamadas, tokens de entrada/cache/saída/pensamento/total, duração,
  sucesso/erro/bloqueio e custo estimado pelos tokens.
- Apify: ator, run/dataset, itens retornados, duração, status e
  `usageTotalUsd` retornado pela própria Apify.
- RapidAPI/Instagram: cada tentativa HTTP, host/rota lógica, status, bytes,
  duração e headers de quota quando a API os envia.
- Cloudflare R2/mídias: objetos e bytes enviados por usuário; inventário
  atual do bucket sob demanda, no total e por prefixo de usuário.
- OCR/EasyOCR e Whisper: itens, duração, sucesso/erro e custo interno
  opcional por hora de CPU.
- Supabase: tamanho do banco, tabelas/índices/linhas estimadas, usuários
  Auth, atividades e mídias registradas, via função administrativa.
- Cotas existentes: contadores mensais de `uso_organizacao`.
- Acompanhamento mensal de viabilidade: últimos 12 meses com custo,
  variação, usuários ativos e custo/usuário ativo; projeção linear do
  mês atual; cotas × custo por usuário no mês de referência; e resumo
  por plano com custo médio/ativo, maior custo individual e usuários
  com alguma cota em 80% ou mais. O filtro de período também permite
  escolher um mês específico dos últimos 12.

O histórico detalhado começa na ativação. Tokens e custo por chamada de
períodos anteriores não foram gravados e não são inventados retroativamente.

## Ativação

1. Faça o merge/deploy desta versão.
2. No Supabase, abra **SQL Editor → New query**.
3. Cole e rode inteiro:
   `supabase/migrations/20261217_uso_custos.sql`.
4. Recarregue a plataforma.
5. Abra **Administração → Uso e custos**.
6. Clique em **Atualizar inventário atual do R2** para ver objetos/bytes.
7. Clique em **Consultar fornecedores agora** para Apify e, se configurados,
   Supabase/Cloudflare oficiais.

Se o worker OCR externo roda em outro serviço, ele precisa receber esta
mesma versão do `ocr_worker.py` no próximo deploy/restart dele.

## Consultas oficiais e secrets opcionais

- Apify: usa o `APIFY_TOKEN` já existente no app.
- Supabase: `SUPABASE_MANAGEMENT_TOKEN`, somente leitura, com permissões de
  Usage analytics e Add-ons. A API pública expõe contagens de API e
  add-ons/compute; egress e fatura oficial não são expostos por ela.
- Cloudflare: `CLOUDFLARE_API_TOKEN` com **Account Analytics Read**, para
  operações, storage e banda oficiais do R2.

Configure valores somente nos secrets do app. Não cole tokens no chat, no
código ou em metadados de eventos.

## Preços estimados configuráveis

Secrets opcionais:

- `USO_GEMINI_ENTRADA_1M_USD`
- `USO_GEMINI_CACHE_1M_USD`
- `USO_GEMINI_SAIDA_1M_USD`
- `USO_RAPIDAPI_REQUISICAO_USD` (padrão 0, porque depende do plano contratado)
- `USO_R2_GB_MES_USD`
- `USO_R2_CLASSE_A_1M_USD`
- `USO_R2_CLASSE_B_1M_USD`
- `USO_CPU_LOCAL_HORA_USD` (padrão 0)
- `USO_USD_BRL`
- `USO_ALERTA_CUSTO_USD`

Estimativas de R2 consideram franquias quando indicado na tela. A fatura
real do R2 usa média do pico diário em GB-month e operações do ciclo.
