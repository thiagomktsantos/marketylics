"""Regras puras de medição de uso/custos do Marketylics.

Este módulo não acessa rede, Streamlit nem banco: ele só normaliza
eventos, estima custos com preços configuráveis e agrega os eventos
para a página Administração → Uso e custos. Isso permite testar a
matemática isoladamente, sem executar o app inteiro.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
import math


# Preços padrão em USD. São apenas estimativas internas e podem ser
# sobrescritos por secrets do app (ver _precos_uso no app.py), porque
# tabela de fornecedor muda sem o código mudar.
PRECOS_PADRAO = {
    # Gemini 2.5 Flash / modelo equivalente roteado: USD por 1M tokens.
    "gemini_entrada_1m_usd": 0.30,
    "gemini_cache_1m_usd": 0.03,
    "gemini_saida_1m_usd": 2.50,
    # RapidAPI: US$ 0,001/requisição, definido por Thiago em
    # 2026-12-31. Hoje ele está no plano gratuito das duas APIs
    # (Instagram Looter 150/mês e Instagram Data 50/mês, Hard Limit,
    # sem excedente); nos planos pagos o custo efetivo fica entre
    # US$ 0,0003 e US$ 0,001/requisição, então 0,001 precifica a
    # coleta de redes de forma realista. O secret
    # USO_RAPIDAPI_REQUISICAO_USD continua podendo sobrescrever.
    "rapidapi_requisicao_usd": 0.001,
    # Cloudflare R2 Standard.
    "r2_gb_mes_usd": 0.015,
    "r2_classe_a_1m_usd": 4.50,
    "r2_classe_b_1m_usd": 0.36,
    # Processamento local não tem fatura por item; fica em 0 por padrão
    # e pode receber um custo interno por hora de CPU se desejado.
    "cpu_local_hora_usd": 0.0,
    # Conversão apenas para exibição aproximada em reais.
    "usd_brl": 5.40,
}

FORNECEDORES = {
    "gemini": "Gemini / IA",
    "apify": "Apify",
    "rapidapi": "RapidAPI / Instagram",
    "supabase": "Supabase",
    "cloudflare_r2": "Cloudflare R2",
    "local": "Processamento local",
    "outro": "Outro",
}


def _numero(valor, padrao=0.0):
    try:
        numero = float(valor)
    except (TypeError, ValueError):
        return float(padrao)
    return numero if math.isfinite(numero) else float(padrao)


def _inteiro(valor, padrao=0):
    return max(0, int(_numero(valor, padrao)))


def precos_com_sobreposicao(sobreposicao=None):
    """Mescla preços configurados sobre os padrões, ignorando inválidos."""
    precos = dict(PRECOS_PADRAO)
    for chave, valor in (sobreposicao or {}).items():
        if chave in precos and valor is not None and str(valor).strip() != "":
            numero = _numero(valor, precos[chave])
            if numero >= 0:
                precos[chave] = numero
    return precos


def custo_gemini_usd(tokens_entrada=0, tokens_saida=0, tokens_cache=0, precos=None):
    """Estimativa do Gemini separando cache da entrada normal."""
    precos = precos_com_sobreposicao(precos)
    entrada = _inteiro(tokens_entrada)
    saida = _inteiro(tokens_saida)
    cache = min(entrada, _inteiro(tokens_cache))
    entrada_normal = entrada - cache
    return (
        entrada_normal * precos["gemini_entrada_1m_usd"]
        + cache * precos["gemini_cache_1m_usd"]
        + saida * precos["gemini_saida_1m_usd"]
    ) / 1_000_000


def custo_r2_armazenamento_usd(bytes_armazenados=0, precos=None, *, aplicar_franquia=True):
    """Estimativa mensal do R2 a partir do tamanho atual do bucket.

    A fatura real usa média do pico diário em GB-month e franquias; aqui
    o painel deixa isso explícito e usa o inventário atual como base.
    """
    precos = precos_com_sobreposicao(precos)
    gb = max(0.0, _numero(bytes_armazenados)) / 1_000_000_000
    if aplicar_franquia:
        gb = max(0.0, gb - 10.0)
    return gb * precos["r2_gb_mes_usd"]


def custo_r2_operacoes_usd(classe_a=0, classe_b=0, precos=None, *, aplicar_franquia=True):
    precos = precos_com_sobreposicao(precos)
    a = _inteiro(classe_a)
    b = _inteiro(classe_b)
    if aplicar_franquia:
        a = max(0, a - 1_000_000)
        b = max(0, b - 10_000_000)
    return (
        a * precos["r2_classe_a_1m_usd"]
        + b * precos["r2_classe_b_1m_usd"]
    ) / 1_000_000


def extrair_tokens_gemini(resposta):
    """Lê usage_metadata de objetos/dicts sem depender do SDK do Google."""
    uso = None
    if isinstance(resposta, dict):
        uso = resposta.get("usage_metadata") or resposta.get("usageMetadata")
    else:
        uso = getattr(resposta, "usage_metadata", None) or getattr(
            resposta, "usageMetadata", None
        )
    if uso is None:
        return {"entrada": 0, "saida": 0, "cache": 0, "pensamento": 0, "total": 0}

    def campo(*nomes):
        for nome in nomes:
            if isinstance(uso, dict) and uso.get(nome) is not None:
                return _inteiro(uso.get(nome))
            valor = getattr(uso, nome, None)
            if valor is not None:
                return _inteiro(valor)
        return 0

    entrada = campo("prompt_token_count", "promptTokenCount", "input_token_count")
    candidatos = campo(
        "candidates_token_count", "candidatesTokenCount", "output_token_count"
    )
    pensamento = campo("thoughts_token_count", "thoughtsTokenCount")
    cache = campo("cached_content_token_count", "cachedContentTokenCount")
    total = campo("total_token_count", "totalTokenCount")
    saida = candidatos + pensamento
    if not total:
        total = entrada + saida
    return {
        "entrada": entrada,
        "saida": saida,
        "cache": cache,
        "pensamento": pensamento,
        "total": total,
    }


def montar_evento(
    *,
    user_id=None,
    fornecedor="outro",
    servico="",
    operacao="",
    quantidade=1,
    unidade="evento",
    tokens_entrada=0,
    tokens_saida=0,
    tokens_cache=0,
    tokens_total=0,
    bytes_quantidade=0,
    duracao_ms=0,
    custo_usd=0,
    custo_fonte="estimado",
    status="sucesso",
    metadados=None,
):
    """Evento pronto para inserir em public.uso_eventos.

    Metadados devem ser seguros: nunca colocar token/chave, prompt,
    resposta completa ou URL assinada aqui.
    """
    fornecedor = str(fornecedor or "outro").strip().lower()
    if fornecedor not in FORNECEDORES:
        fornecedor = "outro"
    entrada = _inteiro(tokens_entrada)
    saida = _inteiro(tokens_saida)
    total = _inteiro(tokens_total) or (entrada + saida)
    return {
        "user_id": str(user_id) if user_id else None,
        "fornecedor": fornecedor,
        "servico": str(servico or "")[:120],
        "operacao": str(operacao or "")[:160],
        "quantidade": max(0.0, _numero(quantidade, 1)),
        "unidade": str(unidade or "evento")[:40],
        "tokens_entrada": entrada,
        "tokens_saida": saida,
        "tokens_cache": min(entrada, _inteiro(tokens_cache)),
        "tokens_total": total,
        "bytes_quantidade": _inteiro(bytes_quantidade),
        "duracao_ms": _inteiro(duracao_ms),
        "custo_usd": round(max(0.0, _numero(custo_usd)), 8),
        "custo_fonte": str(custo_fonte or "estimado")[:40],
        "status": str(status or "sucesso")[:40],
        "metadados": dict(metadados or {}),
    }


def escolher_token_uso(contexto, sessao_user_id, sessao_token, user_id):
    """Token para gravar uso_eventos em nome de ``user_id``.

    Coletas rodam em thread de fundo, sem a sessão do Streamlit: o token
    capturado no início do job (``contexto``) é a credencial do próprio
    usuário e satisfaz o RLS (auth.uid() = user_id) sem enfraquecê-lo.
    Sem contexto, só vale o token da sessão corrente se ela for do mesmo
    usuário — nunca o de outra conta que esteja usando o processo.
    """
    alvo = str(user_id or "")
    if not alvo:
        return None
    if isinstance(contexto, dict):
        if str(contexto.get("user_id") or "") == alvo and contexto.get("access_token"):
            return str(contexto["access_token"])
    if str(sessao_user_id or "") == alvo and sessao_token:
        return str(sessao_token)
    return None


def cabecalhos_uso_rest(chave_anon, access_token):
    """Cabeçalhos do POST em /rest/v1/uso_eventos com o token do usuário."""
    return {
        "apikey": str(chave_anon or ""),
        "Authorization": f"Bearer {access_token}",
        "Content-Type": "application/json",
        "Prefer": "return=minimal",
    }


def _data_evento(evento):
    valor = evento.get("criado_em") or evento.get("created_at") or ""
    if isinstance(valor, datetime):
        return valor.date().isoformat()
    texto = str(valor)
    return texto[:10] if len(texto) >= 10 else "sem-data"


def _novo_resumo():
    return {
        "eventos": 0,
        "quantidade": 0.0,
        "tokens_entrada": 0,
        "tokens_saida": 0,
        "tokens_cache": 0,
        "tokens_total": 0,
        "bytes": 0,
        "duracao_ms": 0,
        "custo_usd": 0.0,
        "sucessos": 0,
        "erros": 0,
        "bloqueados": 0,
    }


def _acumular(resumo, evento):
    resumo["eventos"] += 1
    resumo["quantidade"] += _numero(evento.get("quantidade"), 1)
    resumo["tokens_entrada"] += _inteiro(evento.get("tokens_entrada"))
    resumo["tokens_saida"] += _inteiro(evento.get("tokens_saida"))
    resumo["tokens_cache"] += _inteiro(evento.get("tokens_cache"))
    resumo["tokens_total"] += _inteiro(evento.get("tokens_total"))
    resumo["bytes"] += _inteiro(evento.get("bytes_quantidade"))
    resumo["duracao_ms"] += _inteiro(evento.get("duracao_ms"))
    resumo["custo_usd"] += _numero(evento.get("custo_usd"))
    status = str(evento.get("status") or "sucesso").lower()
    if status in ("erro", "error", "falha", "failed"):
        resumo["erros"] += 1
    elif status in ("bloqueado", "blocked"):
        resumo["bloqueados"] += 1
    else:
        resumo["sucessos"] += 1


def agregar_eventos(eventos):
    """Agrega por total, fornecedor, usuário, operação, dia e mês."""
    total = _novo_resumo()
    por_fornecedor = defaultdict(_novo_resumo)
    por_usuario = defaultdict(_novo_resumo)
    por_operacao = defaultdict(_novo_resumo)
    por_dia = defaultdict(_novo_resumo)
    por_mes = defaultdict(_novo_resumo)
    usuarios_por_mes = defaultdict(set)

    for evento in eventos or []:
        if not isinstance(evento, dict):
            continue
        fornecedor = str(evento.get("fornecedor") or "outro")
        usuario = str(evento.get("user_id") or "sem-usuario")
        operacao = " · ".join(
            parte
            for parte in (
                FORNECEDORES.get(fornecedor, fornecedor),
                str(evento.get("servico") or ""),
                str(evento.get("operacao") or ""),
            )
            if parte
        )
        data_evento = _data_evento(evento)
        mes_evento = data_evento[:7] if len(data_evento) >= 7 else "sem-mes"
        usuarios_por_mes[mes_evento].add(usuario)
        for resumo in (
            total,
            por_fornecedor[fornecedor],
            por_usuario[usuario],
            por_operacao[operacao],
            por_dia[data_evento],
            por_mes[mes_evento],
        ):
            _acumular(resumo, evento)

    def ordenado(mapa, *, por_chave=False):
        itens = [{"chave": chave, **resumo} for chave, resumo in mapa.items()]
        if por_chave:
            return sorted(itens, key=lambda item: item["chave"])
        return sorted(
            itens,
            key=lambda item: (item["custo_usd"], item["tokens_total"], item["eventos"]),
            reverse=True,
        )

    return {
        "total": total,
        "por_fornecedor": ordenado(por_fornecedor),
        "por_usuario": ordenado(por_usuario),
        "por_operacao": ordenado(por_operacao),
        "por_dia": ordenado(por_dia, por_chave=True),
        "por_mes": [
            {**item, "usuarios_ativos": len(usuarios_por_mes[item["chave"]])}
            for item in ordenado(por_mes, por_chave=True)
        ],
    }


def formatar_usd(valor):
    valor = _numero(valor)
    if 0 < abs(valor) < 0.01:
        return f"US$ {valor:.4f}".replace(".", ",")
    return f"US$ {valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def formatar_brl(valor_usd, precos=None):
    precos = precos_com_sobreposicao(precos)
    valor = _numero(valor_usd) * precos["usd_brl"]
    return f"R$ {valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def formatar_bytes(valor):
    tamanho = max(0.0, _numero(valor))
    unidades = ("B", "KB", "MB", "GB", "TB")
    indice = 0
    while tamanho >= 1000 and indice < len(unidades) - 1:
        tamanho /= 1000
        indice += 1
    if indice == 0:
        return f"{int(tamanho)} B"
    return f"{tamanho:.2f} {unidades[indice]}".replace(".", ",")


def formatar_numero(valor):
    return f"{_numero(valor):,.0f}".replace(",", ".")


# Limites do plano Free do Supabase exibidos no painel do fornecedor.
# São configuráveis no app porque plano/limite muda sem o código mudar.
# Dados das telas dos fornecedores enviadas por Thiago em 17/12/2026.
# Eles são a foto oficial inicial do painel: aparecem nos cards/tabelas
# mesmo antes de um snapshot ser salvo, e um snapshot salvo depois
# substitui estes valores. Não entram na medição por evento, para não
# duplicar chamadas/tokens que a plataforma passar a medir.
DADOS_ENVIADOS_20261217 = {
    "gemini": {
        "tokens_entrada": 199338,
        "tokens_saida": 125353,
        "solicitacoes": 45,
        "periodo": "90 dias até 17/12/2026",
        "nivel": "gratuito",
    },
    "apify": {
        "preco_1000_anuncios_usd": 0.75,
        "usage_usd": 0.0,
        "limite_credito_usd": 5.0,
        "periodo": "foto de 17/12/2026",
    },
    "rapidapi": {
        "chamadas": 95,
        "taxa_erro_pct": 37.0,
        "latencia_media_ms": 7920.63,
        "periodo": "últimos 7 dias até 17/12/2026",
    },
    "supabase": {
        "egress_gb": 0.71,
        "banco_mb": 80.0,
        "usuarios_ativos_mes": 1,
        "file_storage_gb": 0.0,
        "log_ingestion_gb": 0.08,
        "log_query_gb": 3.53,
        "ciclo": "dez/2026",
    },
    "cloudflare_r2": {
        "bucket_gb": 1.01,
        "classe_a": 959,
        "classe_b": 39210,
        "periodo": "1 a 17 dez/2026",
    },
}


def snapshot_ou_dados_enviados(fornecedor, snapshot):
    """Snapshot salvo, ou os dados enviados em 17/12/2026 como foto inicial."""
    if snapshot:
        return dict(snapshot), False
    return dict(DADOS_ENVIADOS_20261217.get(fornecedor) or {}), True


LIMITES_SUPABASE_FREE = {
    "egress_gb": 5.0,
    "banco_mb": 500.0,
    "usuarios_ativos_mes": 50000.0,
    "file_storage_gb": 1.0,
    "log_ingestion_gb": 1.0,
    "log_query_gb": 100.0,
}


def percentual_uso(valor, limite):
    limite_numero = _numero(limite)
    if limite_numero <= 0:
        return None
    return max(0.0, _numero(valor)) / limite_numero * 100


def status_quota(percentual):
    if percentual is None:
        return "sem limite"
    if percentual >= 90:
        return "crítico"
    if percentual >= 70:
        return "atenção"
    return "ok"


def extrair_metricas_prometheus(texto, nomes):
    """Soma séries Prometheus selecionadas, ignorando loopback.

    Usado para os contadores de rede/banco do endpoint de métricas do
    Supabase. Contador de rede é cumulativo do host, não é o egress
    oficial do ciclo de faturamento.
    """
    desejadas = set(nomes or [])
    totais = {nome: 0.0 for nome in desejadas}
    encontrados = set()
    for linha in str(texto or "").splitlines():
        linha = linha.strip()
        if not linha or linha.startswith("#"):
            continue
        partes = linha.split()
        if len(partes) < 2:
            continue
        serie, valor_texto = partes[0], partes[1]
        nome = serie.split("{", 1)[0]
        if nome not in desejadas or 'device="lo"' in serie:
            continue
        try:
            valor = float(valor_texto)
        except ValueError:
            continue
        if not math.isfinite(valor):
            continue
        totais[nome] += valor
        encontrados.add(nome)
    return {nome: totais[nome] for nome in encontrados}


ROTULOS_RAPIDAPI = {
    "instagram-looter2.p.rapidapi.com": "Instagram Looter",
    "instagram-data21.p.rapidapi.com": "Instagram Data",
}


def rotulo_rapidapi(servico):
    texto = str(servico or "").strip()
    return ROTULOS_RAPIDAPI.get(texto, texto or "RapidAPI")


def _percentil(valores, percentual):
    ordenados = sorted(_numero(valor) for valor in valores or [])
    if not ordenados:
        return 0.0
    indice = min(
        len(ordenados) - 1,
        max(0, int(round((len(ordenados) - 1) * percentual / 100))),
    )
    return ordenados[indice]


def resumo_rapidapi(eventos, *, fuso_horas=-3):
    """Resumo tipo console RapidAPI a partir dos eventos medidos.

    Agrupa chamadas, erros e latência por API (host), dia local,
    operação/rota e status HTTP. Snapshots oficiais manuais ficam fora
    da conta medida para não duplicar chamadas.
    """
    from datetime import timedelta

    medidos = [
        evento for evento in eventos or []
        if isinstance(evento, dict)
        and str(evento.get("fornecedor") or "") == "rapidapi"
        and str(evento.get("operacao") or "") != "snapshot_oficial"
    ]

    def novo():
        return {
            "chamadas": 0, "erros": 0, "duracoes_ms": [],
            "bytes": 0, "custo_usd": 0.0,
        }

    def acumular(destino, evento):
        destino["chamadas"] += 1
        status = str(evento.get("status") or "sucesso").lower()
        metadados = evento.get("metadados") or {}
        status_http = int(_numero(metadados.get("status_http")))
        if status in ("erro", "error", "falha", "failed") or status_http >= 400:
            destino["erros"] += 1
        destino["duracoes_ms"].append(_numero(evento.get("duracao_ms")))
        destino["bytes"] += _inteiro(evento.get("bytes_quantidade"))
        destino["custo_usd"] += _numero(evento.get("custo_usd"))

    def finalizar(item):
        chamadas = item["chamadas"]
        duracoes = item.pop("duracoes_ms")
        return {
            **item,
            "taxa_erro_pct": (item["erros"] / chamadas * 100) if chamadas else 0.0,
            "latencia_media_ms": (sum(duracoes) / len(duracoes)) if duracoes else 0.0,
            "latencia_p95_ms": _percentil(duracoes, 95),
        }

    total = novo()
    por_api = defaultdict(novo)
    por_dia_api = defaultdict(novo)
    por_operacao = defaultdict(novo)
    quota_por_api = {}
    for evento in medidos:
        api = rotulo_rapidapi(evento.get("servico"))
        metadados = evento.get("metadados") or {}
        rota = str(metadados.get("rota") or "")
        operacao = " · ".join(
            parte for parte in (api, str(evento.get("operacao") or ""), rota) if parte
        )
        criado = str(evento.get("criado_em") or "")
        dia = criado[:10] or "sem-data"
        try:
            instante = datetime.fromisoformat(criado.replace("Z", "+00:00"))
            if instante.tzinfo is None:
                instante = instante.replace(tzinfo=timezone.utc)
            dia = (instante + timedelta(hours=fuso_horas)).date().isoformat()
        except ValueError:
            pass
        for destino in (
            total,
            por_api[api],
            por_dia_api[(dia, api)],
            por_operacao[operacao],
        ):
            acumular(destino, evento)
        quota = metadados.get("quota") or {}
        if quota:
            quota_por_api[api] = {
                "quota": quota,
                "quando": criado,
            }
    return {
        "total": finalizar(total),
        "por_api": [
            {"api": api, **finalizar(item), "quota": quota_por_api.get(api, {})}
            for api, item in sorted(por_api.items())
        ],
        "por_dia_api": [
            {"dia": dia, "api": api, **finalizar(item)}
            for (dia, api), item in sorted(por_dia_api.items())
        ],
        "por_operacao": [
            {"operacao": operacao, **finalizar(item)}
            for operacao, item in sorted(
                por_operacao.items(),
                key=lambda par: par[1]["chamadas"],
                reverse=True,
            )
        ],
    }


ROTULOS_APIFY = {
    "curious_coder~facebook-ads-library-scraper": "Facebook Ad Library Scraper",
    "curious_coder/facebook-ads-library-scraper": "Facebook Ad Library Scraper",
    "automation-lab~google-ads-scraper": "Google Ads Scraper",
    "automation-lab/google-ads-scraper": "Google Ads Scraper",
    "meta_ads": "Facebook Ad Library Scraper",
    "google_ads": "Google Ads Scraper",
}


# Virada de preço do Google Ads Scraper anunciada pela Apify por
# e-mail em 30/12/2026. Fica registrada para leitura e estimativa:
# o preço novo só entra nas contas de coletas/projeções datadas de
# 14/01/2027 em diante, nunca retroativamente. O custo real de cada
# run continua sendo o usageTotalUsd medido no evento; esta tabela
# não sobrescreve custo medido.
DATA_VIRADA_PRECO_GOOGLE_ADS_APIFY = date(2027, 1, 14)
PRECOS_GOOGLE_ADS_APIFY = (
    {
        "vigente_de": None,
        "vigente_ate": date(2027, 1, 13),
        "por_1000_anuncios_usd": 1.30,
        "inicio_execucao_usd": 0.005,
    },
    {
        "vigente_de": DATA_VIRADA_PRECO_GOOGLE_ADS_APIFY,
        "vigente_ate": None,
        "por_1000_anuncios_usd": 1.40,
        "inicio_execucao_usd": 0.00005,
    },
)


def _data_local_uso(quando):
    """Data local (America/Fortaleza, UTC-3) de date/datetime/texto ISO."""
    if quando is None:
        return (datetime.now(timezone.utc) - timedelta(hours=3)).date()
    if isinstance(quando, datetime):
        instante = quando
        if instante.tzinfo is None:
            instante = instante.replace(tzinfo=timezone.utc)
        return (instante - timedelta(hours=3)).date()
    if isinstance(quando, date):
        return quando
    texto = str(quando).strip()
    try:
        instante = datetime.fromisoformat(texto.replace("Z", "+00:00"))
    except ValueError:
        return date.fromisoformat(texto[:10])
    if instante.tzinfo is None:
        # Texto sem fuso já é a data local registrada.
        return instante.date()
    return (instante - timedelta(hours=3)).date()


def preco_google_ads_apify(quando=None):
    """Preço do Google Ads Scraper vigente na data informada.

    Antes de 14/01/2027 vale o preço antigo; no dia da virada e
    depois, o novo. Sem data, usa hoje no fuso local.
    """
    dia = _data_local_uso(quando)
    for preco in PRECOS_GOOGLE_ADS_APIFY:
        if preco["vigente_de"] is not None and dia < preco["vigente_de"]:
            continue
        if preco["vigente_ate"] is not None and dia > preco["vigente_ate"]:
            continue
        return {**preco, "data_consulta": dia}
    return {**PRECOS_GOOGLE_ADS_APIFY[-1], "data_consulta": dia}


def custo_estimado_coleta_google_ads_apify(anuncios, quando=None, execucoes=1):
    """Estimativa de uma coleta do Google pelo preço vigente na data.

    Estimativa apenas: o custo real do run é o medido no evento.
    """
    preco = preco_google_ads_apify(quando)
    total_anuncios = max(0.0, _numero(anuncios))
    total_execucoes = max(0.0, _numero(execucoes))
    return (
        total_anuncios / 1000 * preco["por_1000_anuncios_usd"]
        + total_execucoes * preco["inicio_execucao_usd"]
    )


def estimar_custo_google_ads_apify_periodo(
    anuncios_por_execucao, execucoes_por_dia, inicio, fim_exclusivo
):
    """Estimativa de coletas Google num período, dividindo na virada.

    Cada dia do período usa o preço vigente naquele dia: num período
    que cruza 14/01/2027 (ex.: janeiro/2027), os dias até 13/01 usam
    o preço antigo e os de 14/01 em diante o novo.
    """
    dia = _data_local_uso(inicio)
    fim = _data_local_uso(fim_exclusivo)
    resultado = {
        "custo_total_usd": 0.0,
        "dias_preco_antigo": 0,
        "dias_preco_novo": 0,
        "custo_preco_antigo_usd": 0.0,
        "custo_preco_novo_usd": 0.0,
    }
    while dia < fim:
        custo_dia = custo_estimado_coleta_google_ads_apify(
            max(0.0, _numero(anuncios_por_execucao))
            * max(0.0, _numero(execucoes_por_dia)),
            dia,
            execucoes=max(0.0, _numero(execucoes_por_dia)),
        )
        if dia < DATA_VIRADA_PRECO_GOOGLE_ADS_APIFY:
            resultado["dias_preco_antigo"] += 1
            resultado["custo_preco_antigo_usd"] += custo_dia
        else:
            resultado["dias_preco_novo"] += 1
            resultado["custo_preco_novo_usd"] += custo_dia
        resultado["custo_total_usd"] += custo_dia
        dia += timedelta(days=1)
    return resultado


# Preço do Facebook Ad Library Scraper na foto de 17/12/2026
# (DADOS_ENVIADOS_20261217): a partir de US$ 0,75 por 1.000 anúncios.
# Só serve de estimativa quando o custo medido do run não veio; o
# custo real continua sendo o usageTotalUsd do evento.
PRECO_META_ADS_APIFY_1000_ANUNCIOS_USD = 0.75


def custo_estimado_coleta_meta_ads_apify(anuncios):
    """Estimativa de uma coleta do Meta pelo preço registrado."""
    return (
        max(0.0, _numero(anuncios))
        / 1000
        * PRECO_META_ADS_APIFY_1000_ANUNCIOS_USD
    )


def rotulo_apify(evento):
    metadados = (evento or {}).get("metadados") or {}
    ator = str(metadados.get("ator") or "").strip()
    if ator:
        return ROTULOS_APIFY.get(ator, ator)
    servico = str((evento or {}).get("servico") or "").strip()
    return ROTULOS_APIFY.get(servico, servico or "Apify")


def resumo_apify(eventos, *, fuso_horas=-3):
    """Resumo tipo console Apify a partir dos runs medidos.

    Agrupa runs, itens/anúncios, custo retornado pela Apify e duração
    por ator e por dia local, e devolve os runs recentes para a tabela
    de execuções. Snapshots oficiais manuais ficam fora da conta.
    """
    from datetime import timedelta

    medidos = [
        evento for evento in eventos or []
        if isinstance(evento, dict)
        and str(evento.get("fornecedor") or "") == "apify"
        and str(evento.get("operacao") or "") != "snapshot_oficial"
    ]

    def novo():
        return {
            "runs": 0, "sucessos": 0, "erros": 0, "vazios": 0,
            "itens": 0.0, "custo_usd": 0.0, "duracoes_ms": [],
        }

    def acumular(destino, evento):
        destino["runs"] += 1
        status = str(evento.get("status") or "sucesso").lower()
        if status in ("erro", "error", "falha", "failed"):
            destino["erros"] += 1
        elif status in ("vazio", "empty"):
            destino["vazios"] += 1
        else:
            destino["sucessos"] += 1
        destino["itens"] += _numero(evento.get("quantidade"))
        destino["custo_usd"] += _numero(evento.get("custo_usd"))
        destino["duracoes_ms"].append(_numero(evento.get("duracao_ms")))

    def finalizar(item):
        duracoes = item.pop("duracoes_ms")
        itens = item["itens"]
        return {
            **item,
            "taxa_erro_pct": (item["erros"] / item["runs"] * 100) if item["runs"] else 0.0,
            "duracao_media_s": (sum(duracoes) / len(duracoes) / 1000) if duracoes else 0.0,
            "duracao_p95_s": _percentil(duracoes, 95) / 1000,
            "custo_por_1000_itens_usd": (item["custo_usd"] / itens * 1000) if itens else 0.0,
            "custo_medio_run_usd": (item["custo_usd"] / item["runs"]) if item["runs"] else 0.0,
        }

    total = novo()
    por_ator = defaultdict(novo)
    por_dia_ator = defaultdict(novo)
    runs_recentes = []
    for evento in medidos:
        ator = rotulo_apify(evento)
        metadados = evento.get("metadados") or {}
        criado = str(evento.get("criado_em") or "")
        dia = criado[:10] or "sem-data"
        quando_local = criado[:16].replace("T", " ")
        try:
            instante = datetime.fromisoformat(criado.replace("Z", "+00:00"))
            if instante.tzinfo is None:
                instante = instante.replace(tzinfo=timezone.utc)
            local = instante + timedelta(hours=fuso_horas)
            dia = local.date().isoformat()
            quando_local = local.strftime("%d/%m/%Y %H:%M")
        except ValueError:
            pass
        for destino in (total, por_ator[ator], por_dia_ator[(dia, ator)]):
            acumular(destino, evento)
        runs_recentes.append({
            "quando": quando_local,
            "criado_em": criado,
            "ator": ator,
            "operacao": str(evento.get("operacao") or ""),
            "status": str(evento.get("status") or "sucesso"),
            "itens": _numero(evento.get("quantidade")),
            "duracao_s": _numero(evento.get("duracao_ms")) / 1000,
            "custo_usd": _numero(evento.get("custo_usd")),
            "empresa": str(metadados.get("empresa") or ""),
            "run_id": str(metadados.get("run_id") or ""),
            "limite_solicitado": metadados.get("limite_solicitado"),
            "erro": str(metadados.get("erro") or ""),
        })
    runs_recentes.sort(key=lambda item: item["criado_em"], reverse=True)
    return {
        "total": finalizar(total),
        "por_ator": [
            {"ator": ator, **finalizar(item)}
            for ator, item in sorted(por_ator.items())
        ],
        "por_dia_ator": [
            {"dia": dia, "ator": ator, **finalizar(item)}
            for (dia, ator), item in sorted(por_dia_ator.items())
        ],
        "runs_recentes": runs_recentes,
    }


LIMITES_R2_GRATIS = {
    "armazenamento_gb": 10,
    "classe_a": 1_000_000,
    "classe_b": 10_000_000,
}


def cotas_r2(bucket_bytes=0, classe_a=0, classe_b=0, precos=None):
    """Uso do R2 contra as franquias mensais e custo estimado.

    Storage usa o tamanho atual como aproximação de GB-month; a
    fatura real usa a média do pico diário. Operações usam as
    franquias de 1M Classe A e 10M Classe B.
    """
    precos = precos_com_sobreposicao(precos)
    bucket_bytes = max(0.0, _numero(bucket_bytes))
    classe_a = max(0.0, _numero(classe_a))
    classe_b = max(0.0, _numero(classe_b))
    limite_bytes = LIMITES_R2_GRATIS["armazenamento_gb"] * 1024 ** 3
    custo_storage = custo_r2_armazenamento_usd(bucket_bytes, precos)
    custo_operacoes = custo_r2_operacoes_usd(classe_a, classe_b, precos)
    linhas = [
        {
            "metrica": "Bucket Size",
            "uso": bucket_bytes,
            "limite": limite_bytes,
            "percentual": percentual_uso(bucket_bytes, limite_bytes),
        },
        {
            "metrica": "Class A Operations",
            "uso": classe_a,
            "limite": LIMITES_R2_GRATIS["classe_a"],
            "percentual": percentual_uso(
                classe_a, LIMITES_R2_GRATIS["classe_a"]
            ),
        },
        {
            "metrica": "Class B Operations",
            "uso": classe_b,
            "limite": LIMITES_R2_GRATIS["classe_b"],
            "percentual": percentual_uso(
                classe_b, LIMITES_R2_GRATIS["classe_b"]
            ),
        },
    ]
    for linha in linhas:
        linha["status"] = status_quota(linha["percentual"])
    return {
        "linhas": linhas,
        "custo_storage_usd": custo_storage,
        "custo_operacoes_usd": custo_operacoes,
        "custo_total_usd": custo_storage + custo_operacoes,
    }


def resumo_r2_uploads(eventos):
    """Uploads de mídia medidos pela plataforma no período."""
    medidos = [
        evento for evento in eventos or []
        if isinstance(evento, dict)
        and str(evento.get("fornecedor") or "") == "cloudflare_r2"
        and str(evento.get("operacao") or "") != "snapshot_oficial"
    ]
    objetos = sum(_numero(evento.get("quantidade")) for evento in medidos)
    bytes_total = sum(
        _numero(evento.get("bytes_quantidade")) for evento in medidos
    )
    custo = sum(_numero(evento.get("custo_usd")) for evento in medidos)
    erros = sum(
        1 for evento in medidos
        if str(evento.get("status") or "").lower()
        in ("erro", "error", "falha", "failed")
    )
    return {
        "eventos": len(medidos),
        "objetos": objetos,
        "bytes": bytes_total,
        "custo_usd": custo,
        "erros": erros,
    }


def resumo_gemini(eventos, *, fuso_horas=-3):
    """Resumo tipo console Gemini a partir das chamadas medidas.

    Solicitações contam tentativas reais (sucesso + erro); bloqueios
    por cota/cooldown ficam separados e snapshots oficiais não entram
    na conta medida.
    """
    from datetime import timedelta

    medidos = [
        evento for evento in eventos or []
        if isinstance(evento, dict)
        and str(evento.get("fornecedor") or "") == "gemini"
        and str(evento.get("operacao") or "") != "snapshot_oficial"
    ]

    def novo():
        return {
            "solicitacoes": 0, "sucessos": 0, "erros": 0,
            "bloqueados": 0, "tokens_entrada": 0, "tokens_saida": 0,
            "tokens_cache": 0, "tokens_total": 0, "custo_usd": 0.0,
            "duracoes_ms": [],
        }

    def acumular(destino, evento):
        status = str(evento.get("status") or "sucesso").lower()
        if status == "bloqueado":
            destino["bloqueados"] += 1
            return
        destino["solicitacoes"] += 1
        if status in ("erro", "error", "falha", "failed"):
            destino["erros"] += 1
        else:
            destino["sucessos"] += 1
        destino["tokens_entrada"] += _inteiro(evento.get("tokens_entrada"))
        destino["tokens_saida"] += _inteiro(evento.get("tokens_saida"))
        destino["tokens_cache"] += _inteiro(evento.get("tokens_cache"))
        destino["tokens_total"] += _inteiro(evento.get("tokens_total"))
        destino["custo_usd"] += _numero(evento.get("custo_usd"))
        destino["duracoes_ms"].append(_numero(evento.get("duracao_ms")))

    def finalizar(item):
        duracoes = item.pop("duracoes_ms")
        solicitacoes = item["solicitacoes"]
        return {
            **item,
            "taxa_sucesso_pct": (
                item["sucessos"] / solicitacoes * 100
            ) if solicitacoes else 100.0,
            "taxa_erro_pct": (
                item["erros"] / solicitacoes * 100
            ) if solicitacoes else 0.0,
            "duracao_media_s": (
                sum(duracoes) / len(duracoes) / 1000
            ) if duracoes else 0.0,
            "tokens_por_solicitacao": (
                (item["tokens_entrada"] + item["tokens_saida"])
                / solicitacoes
            ) if solicitacoes else 0.0,
            "custo_medio_solicitacao_usd": (
                item["custo_usd"] / solicitacoes
            ) if solicitacoes else 0.0,
        }

    total = novo()
    por_modelo = defaultdict(novo)
    por_dia = defaultdict(novo)
    por_dia_modelo = defaultdict(novo)
    por_operacao = defaultdict(novo)
    erros_por_tipo = defaultdict(int)
    for evento in medidos:
        modelo = str(evento.get("servico") or "gemini")
        operacao = str(evento.get("operacao") or "analise_ia")
        criado = str(evento.get("criado_em") or "")
        dia = criado[:10] or "sem-data"
        try:
            instante = datetime.fromisoformat(criado.replace("Z", "+00:00"))
            if instante.tzinfo is None:
                instante = instante.replace(tzinfo=timezone.utc)
            dia = (instante + timedelta(hours=fuso_horas)).date().isoformat()
        except ValueError:
            pass
        for destino in (
            total,
            por_modelo[modelo],
            por_dia[dia],
            por_dia_modelo[(dia, modelo)],
            por_operacao[operacao],
        ):
            acumular(destino, evento)
        if str(evento.get("status") or "").lower() in (
            "erro", "error", "falha", "failed"
        ):
            metadados = evento.get("metadados") or {}
            erros_por_tipo[str(metadados.get("erro_tipo") or "erro")] += 1
    return {
        "total": finalizar(total),
        "por_modelo": [
            {"modelo": modelo, **finalizar(item)}
            for modelo, item in sorted(por_modelo.items())
        ],
        "por_dia": [
            {"dia": dia, **finalizar(item)}
            for dia, item in sorted(por_dia.items())
        ],
        "por_dia_modelo": [
            {"dia": dia, "modelo": modelo, **finalizar(item)}
            for (dia, modelo), item in sorted(por_dia_modelo.items())
        ],
        "por_operacao": [
            {"operacao": operacao, **finalizar(item)}
            for operacao, item in sorted(
                por_operacao.items(),
                key=lambda par: par[1]["custo_usd"],
                reverse=True,
            )
        ],
        "erros_por_tipo": [
            {"erro": erro, "quantidade": quantidade}
            for erro, quantidade in sorted(
                erros_por_tipo.items(),
                key=lambda par: par[1],
                reverse=True,
            )
        ],
    }


MESES_PT = (
    "jan", "fev", "mar", "abr", "mai", "jun",
    "jul", "ago", "set", "out", "nov", "dez",
)


def _primeiro_dia_mes(ano, mes):
    return date(int(ano), int(mes), 1)


def _mes_seguinte(inicio):
    if inicio.month == 12:
        return date(inicio.year + 1, 1, 1)
    return date(inicio.year, inicio.month + 1, 1)


def periodo_mes(chave):
    """(inicio, fim_exclusivo) ISO para uma chave mensal ``AAAA-MM``."""
    texto = str(chave or "").strip()
    partes = texto.split("-")
    if len(partes) != 2:
        raise ValueError("Mês inválido; use AAAA-MM.")
    inicio = _primeiro_dia_mes(int(partes[0]), int(partes[1]))
    return inicio.isoformat(), _mes_seguinte(inicio).isoformat()


def rotulo_mes(chave):
    inicio, _fim = periodo_mes(chave)
    ano, mes = inicio[:4], int(inicio[5:7])
    return f"{MESES_PT[mes - 1]}/{ano}"


def meses_recentes(quantidade=12, hoje=None):
    """Últimos meses (mais recente primeiro) para filtros/viabilidade."""
    hoje = hoje or datetime.now(timezone.utc).date()
    quantidade = max(1, min(60, _inteiro(quantidade, 12) or 12))
    cursor = hoje.replace(day=1)
    meses = []
    for _ in range(quantidade):
        chave = cursor.isoformat()[:7]
        inicio, fim = periodo_mes(chave)
        meses.append({
            "chave": chave,
            "rotulo": rotulo_mes(chave),
            "inicio": inicio,
            "fim": fim,
        })
        cursor = cursor.fromordinal(cursor.toordinal() - 1).replace(day=1)
    return meses


def projecao_linear_mes(valor_ate_agora, hoje=None):
    """Projeta o mês atual pela média diária até hoje.

    É uma estimativa simples para viabilidade, não uma previsão: uso
    concentrado no começo/fim do mês e o primeiro mês parcial de
    medição podem distorcer o resultado.
    """
    hoje = hoje or datetime.now(timezone.utc).date()
    inicio = hoje.replace(day=1)
    fim = _mes_seguinte(inicio)
    dias_mes = (fim - inicio).days
    dias_decorridos = hoje.day
    valor = max(0.0, _numero(valor_ate_agora))
    return {
        "valor_ate_agora": valor,
        "projecao": valor * dias_mes / dias_decorridos if dias_decorridos else valor,
        "dias_decorridos": dias_decorridos,
        "dias_mes": dias_mes,
    }


def periodo_datas(nome, hoje=None):
    """Retorna (inicio, fim_exclusivo) em datas ISO para filtros do painel."""
    hoje = hoje or datetime.now(timezone.utc).date()
    nome = str(nome or "mes_atual")
    if nome == "hoje":
        inicio = hoje
        fim = hoje.fromordinal(hoje.toordinal() + 1)
    elif nome == "7_dias":
        inicio = hoje.fromordinal(hoje.toordinal() - 6)
        fim = hoje.fromordinal(hoje.toordinal() + 1)
    elif nome == "30_dias":
        inicio = hoje.fromordinal(hoje.toordinal() - 29)
        fim = hoje.fromordinal(hoje.toordinal() + 1)
    elif nome == "mes_anterior":
        fim = hoje.replace(day=1)
        inicio = fim.fromordinal(fim.toordinal() - 1).replace(day=1)
    else:  # mes_atual
        inicio = hoje.replace(day=1)
        if inicio.month == 12:
            fim = inicio.replace(year=inicio.year + 1, month=1)
        else:
            fim = inicio.replace(month=inicio.month + 1)
    return inicio.isoformat(), fim.isoformat()


def _percentil(valores, percentual):
    ordenados = sorted(_numero(valor) for valor in valores)
    if not ordenados:
        return 0.0
    if len(ordenados) == 1:
        return ordenados[0]
    posicao = (len(ordenados) - 1) * max(0.0, min(100.0, percentual)) / 100
    inferior = int(posicao)
    superior = min(inferior + 1, len(ordenados) - 1)
    fracao = posicao - inferior
    return ordenados[inferior] * (1 - fracao) + ordenados[superior] * fracao


def visao_mercadologica_planos(usuarios, cotas_por_plano, precos_brl=None,
                               usd_brl=5.4):
    """Qual plano cada usuário realmente usa, e quanto isso custa.

    ``usuarios``: dicts com email, plano_atual, coleta_ads, coleta_redes,
    analise_ia e custo_usd do mês. ``cotas_por_plano``: plano -> ação ->
    limite mensal (None = ilimitado), na ordem crescente dos planos.
    O plano ideal é o menor plano cuja cota comporta o uso do mês.
    """
    precos_brl = precos_brl or {}
    planos = list(cotas_por_plano)
    acoes = ("coleta_ads", "coleta_redes", "analise_ia")
    linhas_usuarios = []
    for usuario in usuarios or []:
        uso_usuario = {
            acao: max(0, int(_numero(usuario.get(acao)))) for acao in acoes
        }
        plano_ideal = planos[-1] if planos else ""
        for plano in planos:
            limites = cotas_por_plano.get(plano) or {}
            if all(
                limites.get(acao) is None
                or uso_usuario[acao] <= _numero(limites.get(acao))
                for acao in acoes
            ):
                plano_ideal = plano
                break
        atual = str(usuario.get("plano_atual") or "")
        indice_atual = planos.index(atual) if atual in planos else -1
        indice_ideal = planos.index(plano_ideal) if plano_ideal in planos else -1
        if indice_ideal > indice_atual:
            movimento = "precisa upgrade"
        elif 0 <= indice_ideal < indice_atual:
            movimento = "cabe em plano menor"
        else:
            movimento = "plano certo"
        linhas_usuarios.append({
            "email": usuario.get("email") or "",
            "plano_atual": atual,
            "plano_ideal": plano_ideal,
            "movimento": movimento,
            **uso_usuario,
            "acoes_cota": sum(uso_usuario.values()),
            "custo_usd": _numero(usuario.get("custo_usd")),
        })

    linhas_planos = []
    for plano in planos:
        ideais = [u for u in linhas_usuarios if u["plano_ideal"] == plano]
        custos = [u["custo_usd"] for u in ideais]
        preco = _numero(precos_brl.get(plano))
        custo_medio_brl = (
            sum(custos) / len(custos) * _numero(usd_brl) if custos else 0.0
        )
        linhas_planos.append({
            "plano": plano,
            "usuarios_ideais": len(ideais),
            "participacao_pct": (
                len(ideais) / len(linhas_usuarios) * 100
                if linhas_usuarios else 0.0
            ),
            "custo_medio_usd": sum(custos) / len(custos) if custos else 0.0,
            "custo_p80_usd": _percentil(custos, 80),
            "maior_custo_usd": max(custos) if custos else 0.0,
            "preco_brl": preco,
            "margem_media_brl": preco - custo_medio_brl if preco else None,
            "receita_potencial_brl": preco * len(ideais),
        })

    percentis_uso = {
        acao: {
            "p50": _percentil([u[acao] for u in linhas_usuarios], 50),
            "p80": _percentil([u[acao] for u in linhas_usuarios], 80),
            "p95": _percentil([u[acao] for u in linhas_usuarios], 95),
            "maximo": max((u[acao] for u in linhas_usuarios), default=0),
        }
        for acao in acoes
    }
    custos_todos = [u["custo_usd"] for u in linhas_usuarios]
    return {
        "usuarios": linhas_usuarios,
        "planos": linhas_planos,
        "percentis_uso": percentis_uso,
        "custo_medio_usuario_usd": (
            sum(custos_todos) / len(custos_todos) if custos_todos else 0.0
        ),
        "custo_p80_usuario_usd": _percentil(custos_todos, 80),
        "maior_custo_usuario_usd": max(custos_todos) if custos_todos else 0.0,
        "precisam_upgrade": sum(
            1 for u in linhas_usuarios if u["movimento"] == "precisa upgrade"
        ),
        "cabem_menor": sum(
            1 for u in linhas_usuarios
            if u["movimento"] == "cabe em plano menor"
        ),
    }
