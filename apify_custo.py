"""Leitura do custo final de uma coleta Apify (Meta Ads e Google Ads).

A Apify fecha a conta da coleta com atraso: ``usageTotalUsd`` e
``chargedEventCounts`` continuam sendo apurados por alguns segundos
depois que o run já aparece como ``SUCCEEDED``. Ler só durante a
execução e gravar o último valor pega zero em coleta rápida (foi o
que aconteceu com o Google em 01/01/2027: 8 anúncios, custo R$ 0,0
gravado como medido) e subconta coleta longa.

Aqui ficam as regras puras, sem rede: extrair o custo de uma leitura
do run, reler após o ``SUCCEEDED`` até o custo aparecer e estabilizar
(com teto de espera) e decidir o custo do evento — medido quando a
Apify informou valor; se mesmo após reler vier zero com anúncios
coletados, estimado pela tabela de preços registrada, nunca zero
disfarçado de medido.
"""

from __future__ import annotations

import math
import time

import uso as _uso


# Teto da releitura pós-SUCCEEDED. A coleta roda em segundo plano e o
# registro do evento espera só isso; passado o teto, vale a estimativa
# pela tabela (rotulada), sem travar a coleta.
ESPERA_MAXIMA_CUSTO_SEG = 45
INTERVALO_RELEITURA_SEG = 3


def _numero(valor, padrao=0.0):
    try:
        numero = float(valor)
    except (TypeError, ValueError):
        return float(padrao)
    return numero if math.isfinite(numero) else float(padrao)


def extrair_custo_run(dados):
    """Custo e contadores de cobrança de uma leitura do run da Apify."""
    dados = dados if isinstance(dados, dict) else {}
    return {
        "usage_total_usd": max(0.0, _numero(dados.get("usageTotalUsd"))),
        "usage": dados.get("usage") if isinstance(dados.get("usage"), dict) else {},
        "stats": dados.get("stats") if isinstance(dados.get("stats"), dict) else {},
        "charged_event_counts": (
            dados.get("chargedEventCounts")
            if isinstance(dados.get("chargedEventCounts"), dict)
            else {}
        ),
    }


def atualizar_estado_custo(estado, dados):
    """Mescla uma leitura do run no estado, sem o custo andar para trás.

    Leituras fora de ordem ou ainda apurando podem trazer valor menor
    que o já visto; o custo final é o maior lido.
    """
    leitura = extrair_custo_run(dados)
    estado["usage_total_usd"] = max(
        _numero(estado.get("usage_total_usd")), leitura["usage_total_usd"]
    )
    for chave in ("usage", "stats", "charged_event_counts"):
        if leitura[chave]:
            estado[chave] = leitura[chave]
    return estado


def aguardar_custo_final(
    ler_run,
    estado,
    *,
    espera_maxima_seg=ESPERA_MAXIMA_CUSTO_SEG,
    intervalo_seg=INTERVALO_RELEITURA_SEG,
    dormir=time.sleep,
    agora=time.monotonic,
):
    """Relê o run após o SUCCEEDED até o custo aparecer e estabilizar.

    ``ler_run`` devolve o dict ``data`` do run (ou levanta/retorna
    None em falha de leitura, que é ignorada). Para quando duas
    leituras seguidas trazem o mesmo custo positivo — sinal de que a
    Apify fechou a conta — ou quando o teto de espera acaba. Devolve
    quantas releituras foram feitas.
    """
    limite = agora() + max(0.0, _numero(espera_maxima_seg))
    releituras = 0
    ultimo_lido = None
    falhas_seguidas = 0
    while True:
        try:
            dados = ler_run()
        except Exception:
            dados = None
        if isinstance(dados, dict) and dados:
            falhas_seguidas = 0
            releituras += 1
            atualizar_estado_custo(estado, dados)
            lido = extrair_custo_run(dados)["usage_total_usd"]
            if lido > 0 and ultimo_lido is not None and lido == ultimo_lido:
                break
            ultimo_lido = lido
        else:
            falhas_seguidas += 1
            if falhas_seguidas >= 3:
                break
        restante = limite - agora()
        if restante <= 0:
            break
        dormir(min(max(0.0, _numero(intervalo_seg)), restante))
    estado["releituras_custo"] = releituras
    return releituras


def custo_estimado_coleta_apify(servico, anuncios, quando=None):
    """Estimativa pela tabela registrada, para quando o medido não veio."""
    if str(servico or "").strip().lower() == "google_ads":
        return _uso.custo_estimado_coleta_google_ads_apify(anuncios, quando)
    return _uso.custo_estimado_coleta_meta_ads_apify(anuncios)


def decidir_custo_evento(servico, anuncios, usage_total_usd, *, tem_run=True, quando=None):
    """Custo e fonte do evento de uso de uma coleta Apify.

    Medido (``apify_usage_total_usd``) só quando a Apify informou
    valor positivo. Run executado com custo zero após a releitura e
    anúncios coletados vira estimativa pela tabela
    (``estimado_tabela_apify``), com o medido zero registrado à parte
    nos metadados por quem chama. Sem run (token ausente, erro ao
    iniciar) não houve coleta: custo zero, sem fingir medição.
    """
    medido = max(0.0, _numero(usage_total_usd))
    if medido > 0:
        return medido, "apify_usage_total_usd"
    if tem_run and _numero(anuncios) > 0:
        estimado = custo_estimado_coleta_apify(servico, anuncios, quando)
        if estimado > 0:
            return estimado, "estimado_tabela_apify"
    if tem_run:
        return 0.0, "apify_usage_total_usd"
    return 0.0, "sem_custo"
