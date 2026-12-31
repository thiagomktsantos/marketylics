# Administração — Uso e custos

Página: **Administração → Uso e custos**.

A página usa o cabeçalho padrão do site (título NexaText, subtítulo e
caixa de controles azul-clara com período/fornecedor/usuário) e divide
o conteúdo em abas: Visão geral, Precificação, Mensal e viabilidade,
Gemini, Apify,
RapidAPI, Supabase, Cloudflare R2 e Consulta oficial. A Visão geral
mostra os dados das telas enviadas por Thiago em 17/12/2026, que já
vêm preenchidos nos formulários de snapshot de cada fornecedor.

Os dados das telas enviadas em 17/12/2026 são a foto oficial inicial
(`DADOS_ENVIADOS_20261217` em `uso.py`): aparecem nos cards de Gemini,
Apify e RapidAPI e alimentam as tabelas de cotas do Supabase e do R2
mesmo antes de qualquer snapshot ser salvo. Um snapshot salvo depois
substitui a foto inicial nas tabelas. A foto não entra na medição por
evento, para não duplicar o que a plataforma passar a medir; os cards
"Medido pela plataforma nesta janela" mostram só eventos novos.

## O que é medido pela plataforma

Depois do deploy e da migração, cada operação relevante grava um evento em
`public.uso_eventos`:

- Gemini: seção dedicada tipo console Uso da API Gemini, com janela
  de 7/30/90 dias ou mês atual, tokens de entrada/saída/cache,
  solicitações, taxa de sucesso, erros por tipo, gráficos diários,
  uso por modelo, custo por operação/análise e foto oficial do
  console para o histórico anterior à medição; chamadas, tokens de
  entrada/cache/saída/pensamento/total, duração,
  sucesso/erro/bloqueio e custo estimado pelos tokens.
- Apify: ator, run/dataset, itens retornados, duração, status e
  `usageTotalUsd` retornado pela própria Apify. A seção dedicada
  reproduz a leitura do console Apify: janela de 7/30/90 dias ou mês
  atual, runs, itens/anúncios, custo dos runs, custo por 1.000 itens,
  gráfico diário por ator (Facebook Ad Library Scraper e Google Ads
  Scraper), tabela por ator, tabela de runs recentes e consulta do
  usage oficial da conta contra o limite de crédito configurável em
  `APIFY_LIMITE_CREDITO_USD` (padrão US$ 5).
- RapidAPI/Instagram: cada tentativa HTTP, host/rota lógica, status, bytes,
  duração e headers de quota quando a API os envia. A seção dedicada
  reproduz a leitura do console RapidAPI: janela de 7/30/90 dias ou mês
  atual, API Calls, taxa de erro, latência média/p95, gráfico diário por
  API (Instagram Looter e Instagram Data), tabela por API e por
  operação/rota, limite mensal opcional via
  `RAPIDAPI_LIMITE_CHAMADAS_MES` e registro de foto oficial do console
  para guardar o histórico anterior à medição sem duplicar chamadas.
- Cloudflare R2/mídias: seção dedicada com Bucket Size, Class A/B
  Operations contra as franquias mensais (10 GB, 1M e 10M), custo
  estimado do ciclo, snapshot oficial copiado da tela Usage,
  uploads medidos no mês e inventário por usuário/prefixo
  (incluindo `checkpoints/` e `manifests/`); objetos e bytes
  enviados por usuário; inventário
  atual do bucket sob demanda, no total e por prefixo de usuário.
- OCR/EasyOCR e Whisper: itens, duração, sucesso/erro e custo interno
  opcional por hora de CPU.
- Supabase: tamanho do banco, tabelas/índices/linhas estimadas, usuários
  Auth, atividades e mídias registradas, via função administrativa.
  A seção também mostra as cotas do plano (padrão Free: egress 5 GB,
  banco 500 MB, 50 mil usuários ativos/mês, file storage 1 GB, log
  ingestion 1 GB e log query 100 GB) com percentual e status. O tamanho
  do banco é automático; egress, usuários ativos, file storage e logs
  não são expostos pela API pública, então o painel aceita registrar um
  snapshot oficial com data (valores copiados da tela Usage do Supabase)
  e passa a exibir a última foto salva. Limites podem ser ajustados pelos
  secrets `SUPABASE_LIMITE_EGRESS_GB`, `SUPABASE_LIMITE_BANCO_MB`,
  `SUPABASE_LIMITE_USUARIOS_ATIVOS_MES`,
  `SUPABASE_LIMITE_FILE_STORAGE_GB`,
  `SUPABASE_LIMITE_LOG_INGESTION_GB` e `SUPABASE_LIMITE_LOG_QUERY_GB`.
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
  Usage analytics, Logs e Add-ons. A API pública expõe contagens de API,
  métricas cumulativas do host e add-ons/compute; egress do ciclo e
  fatura oficial não são expostos por ela.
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

## Dados reais e visão mercadológica

Fontes reais por fornecedor: Gemini e RapidAPI são medidos pela
plataforma a cada chamada (as APIs não expõem uso agregado histórico
pela chave do app; o histórico anterior é a foto enviada). A Apify tem
usage oficial da conta consultado automaticamente com o token já
configurado, além do custo real de cada run. Supabase lê banco,
usuários, atividades e mídias do próprio banco; egress oficial exige
token de leitura opcional. R2 usa inventário atual do bucket e uploads
medidos; operações oficiais exigem token de leitura opcional.

Na aba Mensal e viabilidade, a visão mercadológica cruza uso real do
mês por usuário com as cotas dos planos: plano ideal (menor plano que
comporta o uso), distribuição de usuários por plano ideal, custo
médio/p80/máximo, percentis de uso por ação (p50/p80/p95) e, com os
preços informados na tela, margem média e receita potencial por plano.

## Precificação

O objetivo principal da página é saber os usos e custos para, em cima
disso, fazer a precificação da plataforma. A aba **Precificação**
(logo após a Visão geral) faz essa conta direto, no mês de referência
e sem recorte de fornecedor/usuário: custo por usuário no mês (médio,
mediana, p80, p95 e maior, geral e por plano atual), custo por ação
(coleta Meta, coleta Google, coleta de redes, coleta de sites/SEO,
análise de IA e exportação de PDF, mais OCR/transcrição e mídia no R2
como custo associado), custo de cada plano com a cota cheia atual
(faixa mínimo–máximo porque a cota de anúncios é única para
Meta+Google; BUSINESS ilimitado não tem teto) e, com preço por plano,
custo fixo mensal e margem alvo informados na tela, margem simulada,
preço mínimo para a margem alvo e ponto de equilíbrio (assinantes
daquele plano, sozinhos, para pagar o custo fixo). Nenhum preço vem
preenchido. A matemática pura fica em `precificacao.py`, testada em
`tests/test_precificacao.py`, sem SQL novo.

Proveniência separada na própria aba: custo medido pelo fornecedor
(Apify `usageTotalUsd`), custo estimado (tokens do Gemini, requisição
RapidAPI, operação R2, CPU local) e foto oficial de fornecedor fora da
conta, para não duplicar a medição por evento. Coleta de sites/SEO não
gera evento de custo: aparece a contagem de coletas concluídas
(atividades) com custo medido zero. Redes divide o custo RapidAPI pelas
coletas concluídas; se o preço por requisição
(`USO_RAPIDAPI_REQUISICAO_USD`) ou o custo de CPU
(`USO_CPU_LOCAL_HORA_USD`) estiver em zero, a aba avisa que custo zero
medido não significa grátis. Janeiro/2027 mistura os dois preços do
Google Ads Scraper da Apify (antigo até 13/01, novo de 14/01) porque o
custo por coleta é o real medido, run a run. Os preços informados na
aba Precificação são os mesmos usados pela visão mercadológica da aba
Mensal e viabilidade.

## Dados diretos dos fornecedores

Consulta oficial (Fornecedores → Consulta oficial) consulta direto, com cache de 15 minutos: Apify (uso mensal, limites e runs recentes, com o token do app), Gemini (valida a chave/modelos; uso agregado não vem da chave e exige credencial Google Cloud do projeto), RapidAPI (quota oficial dos headers das respostas; não há API de uso da conta pela chave), Supabase e Cloudflare R2 (tokens de leitura opcionais `SUPABASE_MANAGEMENT_TOKEN`/`CLOUDFLARE_API_TOKEN`). Oficial × medido aparece reconciliado lado a lado, sem duplicar custo.
