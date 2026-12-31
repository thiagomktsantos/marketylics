"""Precificação a partir do uso/custo medido (Administração → Uso e custos).

Módulo puro, sem Streamlit nem banco, no mesmo padrão de uso.py e
planos.py: o app.py busca eventos/perfis/atividades do mês de
referência e entrega aqui; a matemática fica testável isolada.

Objetivo (Thiago, 2026-12-31): saber os usos e custos para, em cima
disso, fazer a precificação da plataforma. Por isso este módulo
responde direto:

- quanto custa um usuário por mês (médio, mediana, p80, p95, maior);
- quanto custa cada ação (coleta Meta, coleta Google, coleta de
  redes, coleta de sites/SEO, análise de IA e exportação de PDF),
  mais o processamento associado (OCR/transcrição e mídia no R2),
  para nenhum custo medido desaparecer da conta;
- quanto custa um usuário de cada plano usando a cota cheia atual
  (FREE/STARTER/PRO; BUSINESS é ilimitado e não tem teto);
- margem simulada com preço editável por plano e preço mínimo para
  uma margem alvo também editável;
- ponto de equilíbrio: quantos assinantes de cada plano, sozinhos,
  pagam o custo fixo mensal informado.

Proveniência nunca é misturada: custo medido pelo fornecedor
(``apify_usage_total_usd``), custo estimado (tokens do Gemini,
requisição RapidAPI, operação R2, CPU local) e foto oficial de
fornecedor (snapshot manual) são separados. A foto oficial fica
FORA das contas de precificação, para não duplicar o que a
plataforma mede por evento. Preço de plano nenhum é inventado:
sem preço informado, margem/equilíbrio aparecem como ``None``.
"""

from __future__ import annotations

import math
from collections import defaultdict

# Ações da precificação, na ordem de exibição. As seis primeiras são
# as que o usuário reconhece; as duas últimas são custo associado às
# coletas, exibidas à parte para a soma fechar com o total medido.
ACOES = (
    ("coleta_meta", "Coleta Meta Ads"),
    ("coleta_google", "Coleta Google Ads"),
    ("coleta_redes", "Coleta redes sociais"),
    ("coleta_sites", "Coleta sites/SEO"),
    ("analise_ia", "Análise de IA"),
    ("exportacao_pdf", "Exportação de PDF"),
    ("processamento_local", "OCR/transcrição (associado)"),
    ("midias_r2", "Mídia no R2 (associado)"),
    ("outros", "Outros eventos medidos"),
)
ROTULOS_ACOES = dict(ACOES)

# Tipo gravado em atividades -> ação de precificação. Serve para
# contar coletas concluídas onde o evento de custo não é a coleta
# (redes: evento é cada requisição RapidAPI; sites: não há evento
# de custo, a coleta é local/SEO).
ACAO_POR_TIPO_ATIVIDADE = {
    "coleta_ads": "coleta_meta",
    "coleta_ads_google": "coleta_google",
    "coleta_redes": "coleta_redes",
    "coleta_seo": "coleta_sites",
    "analise_ia": "analise_ia",
}
STATUS_ATIVIDADE_CONCLUIDA = ("concluido", "concluido_com_erro")


def _numero(valor, padrao=0.0):
    try:
        numero = float(valor)
    except (TypeError, ValueError):
        return float(padrao)
    return numero if math.isfinite(numero) else float(padrao)


def _percentil(valores, percentual):
    ordenados = sorted(_numero(valor) for valor in valores or [])
    if not ordenados:
        return 0.0
    if len(ordenados) == 1:
        return ordenados[0]
    posicao = (len(ordenados) - 1) * max(0.0, min(100.0, percentual)) / 100
    inferior = int(posicao)
    superior = min(inferior + 1, len(ordenados) - 1)
    fracao = posicao - inferior
    return ordenados[inferior] * (1 - fracao) + ordenados[superior] * fracao


def distribuicao(valores):
    """Médio/mediana/p80/p95/maior de uma lista de custos (USD)."""
    numeros = [_numero(valor) for valor in valores or []]
    return {
        "quantidade": len(numeros),
        "total_usd": sum(numeros),
        "medio_usd": sum(numeros) / len(numeros) if numeros else 0.0,
        "mediana_usd": _percentil(numeros, 50),
        "p80_usd": _percentil(numeros, 80),
        "p95_usd": _percentil(numeros, 95),
        "maior_usd": max(numeros) if numeros else 0.0,
    }


def eh_snapshot_oficial(evento):
    """Foto oficial de fornecedor: fora da conta de precificação."""
    return (
        str((evento or {}).get("operacao") or "") == "snapshot_oficial"
        or str((evento or {}).get("custo_fonte") or "")
        == "snapshot_oficial_manual"
    )


def classificar_evento(evento):
    """Ação de precificação de um evento medido (None = foto oficial)."""
    if not isinstance(evento, dict) or eh_snapshot_oficial(evento):
        return None
    fornecedor = str(evento.get("fornecedor") or "").strip().lower()
    servico = str(evento.get("servico") or "").strip().lower()
    operacao = str(evento.get("operacao") or "").strip().lower()
    if fornecedor == "apify":
        if servico == "meta_ads" or operacao == "coleta_meta_ads":
            return "coleta_meta"
        if servico == "google_ads" or operacao == "coleta_google_ads":
            return "coleta_google"
        return "outros"
    if fornecedor == "rapidapi":
        return "coleta_redes"
    if fornecedor == "gemini":
        return "analise_ia"
    if operacao == "exportacao_pdf":
        return "exportacao_pdf"
    if fornecedor == "cloudflare_r2":
        return "midias_r2"
    if fornecedor == "local":
        return "processamento_local"
    return "outros"


def fonte_custo(evento):
    """Proveniência do custo: medido, estimado, sem custo ou foto."""
    if eh_snapshot_oficial(evento):
        return "foto_oficial"
    fonte = str((evento or {}).get("custo_fonte") or "").strip().lower()
    if fonte == "apify_usage_total_usd":
        return "medido_fornecedor"
    if fonte == "sem_custo":
        return "sem_custo"
    if fonte.startswith("estimado"):
        return "estimado"
    return "estimado" if _numero((evento or {}).get("custo_usd")) else "sem_custo"


def contagens_atividades(atividades):
    """Coletas/análises concluídas por ação, a partir de atividades.

    ``atividades=None`` (fonte indisponível) devolve ``None``: a tela
    mostra "?" em vez de zero inventado.
    """
    if atividades is None:
        return None
    contagens = defaultdict(int)
    for atividade in atividades or []:
        if not isinstance(atividade, dict):
            continue
        if str(atividade.get("status") or "") not in STATUS_ATIVIDADE_CONCLUIDA:
            continue
        acao = ACAO_POR_TIPO_ATIVIDADE.get(str(atividade.get("tipo") or ""))
        if acao:
            contagens[acao] += 1
    return dict(contagens)


def custo_por_acao(eventos, contagens=None):
    """Custo total e por ação no mês, com a base de contagem explícita.

    ``contagens``: dict ação -> coletas/análises concluídas (de
    atividades) ou ``None`` se a fonte está indisponível. Onde há
    contagem de atividade, ela é o denominador (coleta de redes gera
    várias requisições; coleta de sites não gera evento de custo).
    Sem contagem, o denominador é o próprio evento medido (run da
    Apify, chamada do Gemini, exportação de PDF), e a base diz isso.
    Análise de IA bloqueada por cota não é ação executada: fica fora
    da contagem e do custo (custo zero), contada à parte.
    """
    acumulado = {
        acao: {
            "acao": acao,
            "rotulo": ROTULOS_ACOES[acao],
            "eventos": 0,
            "bloqueados": 0,
            "erros": 0,
            "quantidade_itens": 0.0,
            "custo_usd": 0.0,
            "custo_medido_usd": 0.0,
            "custo_estimado_usd": 0.0,
        }
        for acao, _rotulo in ACOES
    }
    for evento in eventos or []:
        acao = classificar_evento(evento)
        if acao is None:
            continue
        item = acumulado[acao]
        status = str(evento.get("status") or "sucesso").lower()
        if status in ("bloqueado", "blocked"):
            item["bloqueados"] += 1
            continue
        item["eventos"] += 1
        if status in ("erro", "error", "falha", "failed"):
            item["erros"] += 1
        item["quantidade_itens"] += _numero(evento.get("quantidade"))
        custo = _numero(evento.get("custo_usd"))
        item["custo_usd"] += custo
        if fonte_custo(evento) == "medido_fornecedor":
            item["custo_medido_usd"] += custo
        elif fonte_custo(evento) == "estimado":
            item["custo_estimado_usd"] += custo

    linhas = []
    for acao, _rotulo in ACOES:
        item = acumulado[acao]
        contagem_atividade = (contagens or {}).get(acao)
        if acao == "coleta_sites":
            # Sem evento de custo: denominador só existe via atividade.
            acoes_executadas = contagem_atividade
            base = (
                "coletas concluídas (atividades); sem evento de custo"
                if contagens is not None
                else "fonte de atividades indisponível"
            )
        elif contagem_atividade:
            acoes_executadas = contagem_atividade
            base = "coletas/análises concluídas (atividades)"
        elif acao in ("processamento_local", "midias_r2", "outros"):
            acoes_executadas = item["eventos"]
            base = "eventos associados medidos"
        elif acao == "coleta_redes":
            acoes_executadas = item["eventos"]
            base = "requisições RapidAPI (sem contagem de coletas)"
        else:
            acoes_executadas = item["eventos"]
            base = "eventos medidos (runs/chamadas/exportações)"
        # Sem evento de custo, o custo da ação é desconhecido, não
        # zero: coleta concluída no histórico sem medição não pode
        # virar "custa US$ 0" na precificação. Exceção: sites/SEO,
        # cuja coleta é local e não gera evento de custo por desenho.
        custo_conhecido = item["eventos"] > 0 or (
            acao == "coleta_sites" and bool(acoes_executadas)
        )
        linhas.append({
            **item,
            "acoes_executadas": acoes_executadas,
            "base_contagem": base,
            "custo_conhecido": custo_conhecido,
            "custo_por_acao_usd": (
                item["custo_usd"] / acoes_executadas
                if acoes_executadas and custo_conhecido else None
            ),
            "custo_por_evento_usd": (
                item["custo_usd"] / item["eventos"] if item["eventos"] else None
            ),
            "custo_por_item_usd": (
                item["custo_usd"] / item["quantidade_itens"]
                if item["quantidade_itens"] else None
            ),
        })
    return linhas


def custo_por_usuario(eventos, perfis=None):
    """Distribuição do custo mensal por usuário ativo medido.

    Usuário ativo medido = quem tem evento no mês (foto oficial fora).
    Quem está cadastrado e não usou não entra na média: para
    precificar, o denominador honesto é quem gera custo. O custo por
    plano usa o plano atual do perfil; usuário sem perfil conhecido
    entra no total, fora das linhas por plano.
    """
    plano_por_usuario = {}
    email_por_usuario = {}
    for perfil in perfis or []:
        if not isinstance(perfil, dict):
            continue
        uid = str(perfil.get("user_id") or "")
        if uid:
            plano_por_usuario[uid] = str(perfil.get("plano") or "")
            email_por_usuario[uid] = str(perfil.get("email") or "")
    custo_usuario = defaultdict(float)
    eventos_usuario = defaultdict(int)
    for evento in eventos or []:
        if classificar_evento(evento) is None:
            continue
        uid = str(evento.get("user_id") or "")
        if not uid:
            continue
        custo_usuario[uid] += _numero(evento.get("custo_usd"))
        eventos_usuario[uid] += 1
    usuarios = [
        {
            "user_id": uid,
            "email": email_por_usuario.get(uid, ""),
            "plano": plano_por_usuario.get(uid, ""),
            "custo_usd": custo,
            "eventos": eventos_usuario[uid],
        }
        for uid, custo in sorted(
            custo_usuario.items(), key=lambda par: par[1], reverse=True
        )
    ]
    por_plano = {}
    for plano in sorted({u["plano"] for u in usuarios if u["plano"]}):
        por_plano[plano] = distribuicao(
            [u["custo_usd"] for u in usuarios if u["plano"] == plano]
        )
    return {
        "usuarios": usuarios,
        "geral": distribuicao([u["custo_usd"] for u in usuarios]),
        "por_plano": por_plano,
    }


def resumo_fontes(eventos):
    """Custo do mês separado por proveniência, sem misturar foto."""
    resumo = {
        "medido_fornecedor": {"eventos": 0, "custo_usd": 0.0},
        "estimado": {"eventos": 0, "custo_usd": 0.0},
        "sem_custo": {"eventos": 0, "custo_usd": 0.0},
        "foto_oficial": {"eventos": 0, "custo_usd": 0.0},
    }
    for evento in eventos or []:
        if not isinstance(evento, dict):
            continue
        item = resumo[fonte_custo(evento)]
        item["eventos"] += 1
        item["custo_usd"] += _numero(evento.get("custo_usd"))
    resumo["total_precificacao_usd"] = (
        resumo["medido_fornecedor"]["custo_usd"]
        + resumo["estimado"]["custo_usd"]
        + resumo["sem_custo"]["custo_usd"]
    )
    return resumo


def custo_cota_cheia(custos_acao, cotas_por_plano):
    """Custo mensal de um usuário usando a cota cheia de cada plano.

    ``custos_acao``: ação -> custo por ação em USD (None = sem base
    medida; entra como zero e marca a linha como parcial).
    ``cotas_por_plano``: plano -> {"coleta_ads": limite|None,
    "coleta_redes": ..., "analise_ia": ...} (cotas atuais do app).

    A cota ``coleta_ads`` é única para Meta+Google, então o custo de
    anúncios é uma faixa: tudo na coleta mais barata, tudo na mais
    cara e meio a meio (cenário central). Coleta de sites e PDF não
    consomem cota hoje e ficam fora desta conta, ditos na tela.
    Plano ilimitado (BUSINESS) não tem cota cheia: devolve None.
    """
    def custo(acao):
        valor = (custos_acao or {}).get(acao)
        return None if valor is None else _numero(valor)

    custo_meta = custo("coleta_meta")
    custo_google = custo("coleta_google")
    custo_redes = custo("coleta_redes")
    custo_ia = custo("analise_ia")
    conhecidos_ads = [v for v in (custo_meta, custo_google) if v is not None]
    parcial = any(
        valor is None
        for valor in (custo_meta, custo_google, custo_redes, custo_ia)
    )
    linhas = {}
    for plano, cotas in (cotas_por_plano or {}).items():
        cotas = cotas or {}
        limites = {
            acao: cotas.get(acao)
            for acao in ("coleta_ads", "coleta_redes", "analise_ia")
        }
        if any(limite is None for limite in limites.values()):
            linhas[plano] = {
                "plano": plano,
                "ilimitado": True,
                "parcial": parcial,
                "custo_minimo_usd": None,
                "custo_central_usd": None,
                "custo_maximo_usd": None,
            }
            continue
        if not conhecidos_ads and custo_redes is None and custo_ia is None:
            # Nenhum custo por ação conhecido: cota cheia é
            # desconhecida, nunca uma faixa zerada.
            linhas[plano] = {
                "plano": plano,
                "ilimitado": False,
                "parcial": True,
                "custo_minimo_usd": None,
                "custo_central_usd": None,
                "custo_maximo_usd": None,
            }
            continue
        ads = _numero(limites["coleta_ads"])
        redes = _numero(limites["coleta_redes"]) * (custo_redes or 0.0)
        ia = _numero(limites["analise_ia"]) * (custo_ia or 0.0)
        if conhecidos_ads:
            ads_minimo = ads * min(conhecidos_ads)
            ads_maximo = ads * max(conhecidos_ads)
            ads_central = ads * sum(conhecidos_ads) / len(conhecidos_ads)
        else:
            ads_minimo = ads_maximo = ads_central = 0.0
        linhas[plano] = {
            "plano": plano,
            "ilimitado": False,
            "parcial": parcial,
            "custo_minimo_usd": ads_minimo + redes + ia,
            "custo_central_usd": ads_central + redes + ia,
            "custo_maximo_usd": ads_maximo + redes + ia,
        }
    return linhas


def margem_e_equilibrio(
    *,
    preco_brl,
    custo_variavel_brl,
    custo_fixo_mensal_brl=0.0,
    margem_alvo_pct=0.0,
    custo_variavel_conhecido=True,
):
    """Margem simulada e ponto de equilíbrio de um plano.

    Nada é inventado: sem preço informado (0), margem e equilíbrio
    são ``None``. Equilíbrio = assinantes deste plano, sozinhos,
    para cobrir o custo fixo mensal informado, já descontado o custo
    variável por assinante. Se o preço não passa do custo variável,
    não há equilíbrio (``None`` com ``sem_equilibrio=True``).
    Preço mínimo para a margem alvo: custo / (1 - alvo).
    """
    preco = _numero(preco_brl)
    variavel = max(0.0, _numero(custo_variavel_brl))
    fixo = max(0.0, _numero(custo_fixo_mensal_brl))
    alvo = max(0.0, min(99.0, _numero(margem_alvo_pct)))
    resultado = {
        "preco_brl": preco,
        "custo_variavel_brl": variavel if custo_variavel_conhecido else None,
        "margem_brl": None,
        "margem_pct": None,
        "preco_minimo_margem_alvo_brl": (
            variavel / (1 - alvo / 100) if custo_variavel_conhecido else None
        ),
        "assinantes_equilibrio": None,
        "sem_equilibrio": False,
    }
    if preco <= 0 or not custo_variavel_conhecido:
        # Sem custo variável conhecido não há margem nem preço
        # mínimo: zero aqui seria preço inventado.
        return resultado
    resultado["margem_brl"] = preco - variavel
    resultado["margem_pct"] = (preco - variavel) / preco * 100
    contribuicao = preco - variavel
    if contribuicao <= 0:
        resultado["sem_equilibrio"] = fixo > 0
        return resultado
    resultado["assinantes_equilibrio"] = (
        math.ceil(fixo / contribuicao) if fixo > 0 else 0
    )
    return resultado


def eventos_historicos_ia(atividades, custo_por_analise_usd):
    """Análises de IA do histórico (atividades) como eventos estimados.

    Antes da medição de tokens, cada análise já ficava gravada em
    atividades. Sem evento Gemini medido no mês, a precificação usa
    esse histórico com custo estimado por análise (média da foto
    oficial), rotulado ``estimado_historico`` — mesmo padrão da aba
    Gemini. Quem chama só usa isto quando não há medição, para não
    contar a mesma análise duas vezes.
    """
    custo = _numero(custo_por_analise_usd)
    eventos = []
    for atividade in atividades or []:
        if not isinstance(atividade, dict):
            continue
        if str(atividade.get("tipo") or "") != "analise_ia":
            continue
        if str(atividade.get("status") or "") not in STATUS_ATIVIDADE_CONCLUIDA:
            continue
        eventos.append({
            "user_id": atividade.get("user_id"),
            "fornecedor": "gemini",
            "servico": "gemini-2.5-flash",
            "operacao": "analise_ia (histórico)",
            "quantidade": 1,
            "unidade": "chamada",
            "custo_usd": custo,
            "custo_fonte": "estimado_historico",
            "status": "sucesso",
            "criado_em": atividade.get("criado_em"),
        })
    return eventos


def resumo_estado(eventos, contagens=None):
    """O que existe no mês, para a tela explicar um mês sem medição."""
    medidos = 0
    historicos = 0
    fotos = 0
    for evento in eventos or []:
        if not isinstance(evento, dict):
            continue
        if eh_snapshot_oficial(evento):
            fotos += 1
        elif str(evento.get("custo_fonte") or "") == "estimado_historico":
            historicos += 1
        else:
            medidos += 1
    atividades = sum((contagens or {}).values()) if contagens else 0
    return {
        "eventos_medidos": medidos,
        "eventos_historicos_estimados": historicos,
        "eventos_foto_oficial": fotos,
        "atividades_concluidas": atividades,
        "tem_medicao": medidos > 0,
        "tem_historico": historicos > 0 or atividades > 0,
    }


def montar_precificacao(
    eventos,
    perfis,
    *,
    cotas_por_plano,
    precos_brl=None,
    custo_fixo_mensal_brl=0.0,
    margem_alvo_pct=0.0,
    cenario_custo="cota_cheia",
    usd_brl=5.4,
    contagens=None,
):
    """Conta completa de precificação do mês de referência.

    ``cenario_custo`` escolhe o custo variável por assinante usado na
    margem/equilíbrio: ``cota_cheia`` (cenário central da cota),
    ``medio_observado`` ou ``p80_observado`` (usuários atuais do
    plano). Para plano ilimitado, cota cheia não existe e o cenário
    cai para o observado, dito em ``cenario_usado``.
    """
    precos_brl = precos_brl or {}
    cambio = _numero(usd_brl) or 5.4
    acoes = custo_por_acao(eventos, contagens)
    custo_acao = {
        linha["acao"]: linha["custo_por_acao_usd"] for linha in acoes
    }
    usuarios = custo_por_usuario(eventos, perfis)
    cota_cheia = custo_cota_cheia(custo_acao, cotas_por_plano)
    linhas_planos = []
    for plano in cotas_por_plano or {}:
        observado = usuarios["por_plano"].get(plano) or distribuicao([])
        cheia = cota_cheia.get(plano) or {}
        if cenario_custo == "medio_observado":
            variavel_usd = (
                observado["medio_usd"] if observado["quantidade"] else None
            )
            cenario_usado = "médio observado"
        elif cenario_custo == "p80_observado":
            variavel_usd = (
                observado["p80_usd"] if observado["quantidade"] else None
            )
            cenario_usado = "p80 observado"
        elif cheia.get("custo_central_usd") is not None:
            variavel_usd = cheia["custo_central_usd"]
            cenario_usado = "cota cheia (meio Meta, meio Google)"
            if cheia.get("parcial"):
                cenario_usado += " — parcial, falta custo de alguma ação"
        elif observado["quantidade"]:
            variavel_usd = observado["p80_usd"]
            cenario_usado = (
                "p80 observado (plano ilimitado, sem cota cheia)"
                if cheia.get("ilimitado")
                else "p80 observado (sem cota cheia conhecida)"
            )
        else:
            variavel_usd = None
            cenario_usado = "sem custo conhecido no mês"
        if variavel_usd is None and "sem custo" not in cenario_usado:
            cenario_usado += " (sem usuário medido no mês)"
        margem = margem_e_equilibrio(
            preco_brl=precos_brl.get(plano),
            custo_variavel_brl=(variavel_usd or 0.0) * cambio,
            custo_fixo_mensal_brl=custo_fixo_mensal_brl,
            margem_alvo_pct=margem_alvo_pct,
            custo_variavel_conhecido=variavel_usd is not None,
        )
        linhas_planos.append({
            "plano": plano,
            "usuarios_ativos_medidos": observado["quantidade"],
            "custo_observado": observado,
            "cota_cheia": cheia,
            "cenario_usado": cenario_usado,
            "custo_variavel_usd": variavel_usd,
            **margem,
        })
    return {
        "estado": resumo_estado(eventos, contagens),
        "fontes": resumo_fontes(eventos),
        "acoes": acoes,
        "usuarios": usuarios,
        "planos": linhas_planos,
        "usd_brl": cambio,
    }
