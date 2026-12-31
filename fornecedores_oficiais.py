"""Dados diretos dos fornecedores (Uso e custos).

Regra: oficial (API do fornecedor) x medido (eventos da plataforma) x
estimado/foto nunca se misturam num numero so; a reconciliacao mostra
os dois lados e a diferenca, sem duplicar custo.

O que cada chave que o app ja tem permite:
- Apify (APIFY_TOKEN): uso mensal oficial, limites da conta e runs
  recentes, direto da API.
- Gemini (GEMINI_API_KEY): a chave NAO expoe uso agregado; da para
  validar a chave/listar modelos. Uso oficial agregado exige Google
  Cloud (Monitoring/Billing) com credencial propria do projeto.
- RapidAPI (RAPIDAPI_KEY): nao ha API de uso da conta com a chave;
  o sinal oficial disponivel sao os headers de quota que cada
  resposta traz (ja gravados nos eventos medidos).
- Supabase / Cloudflare R2: tokens de leitura opcionais, ja tratados
  no app (SUPABASE_MANAGEMENT_TOKEN / CLOUDFLARE_API_TOKEN).
"""

CACHE_CONSULTA_SEG = 900  # 15 min: nao travar a pagina a cada rerun


def _numero(valor):
    try:
        return float(valor)
    except (TypeError, ValueError):
        return None


def deve_atualizar(consultado_em, agora, ttl_seg=CACHE_CONSULTA_SEG):
    """True se nunca consultou ou o cache venceu."""
    if not consultado_em:
        return True
    return (float(agora) - float(consultado_em)) >= ttl_seg


def apify_total_oficial(dados):
    dados = dados or {}
    for chave in (
        "totalUsageCreditsUsdAfterVolumeDiscount",
        "totalUsageCreditsUsd",
        "monthlyUsageCreditsUsd",
    ):
        valor = _numero(dados.get(chave))
        if valor is not None:
            return valor
    return None


def apify_limite_credito(dados_limites):
    """Limite mensal de uso da conta, quando a API o expoe."""
    dados = dados_limites or {}
    for chave in ("maxMonthlyUsageUsd", "monthlyUsageLimitUsd",
                  "maxMonthlyUsageCreditsUsd"):
        valor = _numero(dados.get(chave))
        if valor is not None and valor > 0:
            return valor
    limites = dados.get("limits") or {}
    if isinstance(limites, dict):
        return apify_limite_credito(limites)
    return None


def _get_json(http_get, url, headers, timeout=8):
    resposta = http_get(url, headers=headers, timeout=timeout)
    dados = resposta.json() if getattr(resposta, "content", None) else {}
    return resposta, dados if isinstance(dados, dict) else {}


def consultar_apify(token, http_get):
    """Uso mensal + limites + runs recentes, direto da Apify."""
    if not token:
        return {"disponivel": False, "erro": "APIFY_TOKEN não configurado."}
    cabecalhos = {"Authorization": f"Bearer {token}"}
    try:
        resposta, dados = _get_json(
            http_get, "https://api.apify.com/v2/users/me/usage/monthly",
            cabecalhos)
        if not resposta.ok:
            return {"disponivel": False,
                    "erro": f"Apify respondeu HTTP {resposta.status_code}.",
                    "dados": dados}
        resultado = {"disponivel": True,
                     "dados": dados.get("data") or dados,
                     "limites": None, "runs_recentes": []}
        resultado["total_usd"] = apify_total_oficial(resultado["dados"])
        # Limites e runs sao complemento: falha neles nao derruba o uso.
        try:
            resp_lim, dados_lim = _get_json(
                http_get, "https://api.apify.com/v2/users/me/limits",
                cabecalhos)
            if resp_lim.ok:
                resultado["limites"] = dados_lim.get("data") or dados_lim
                resultado["limite_credito_usd"] = apify_limite_credito(
                    resultado["limites"])
        except Exception:
            pass
        try:
            resp_runs, dados_runs = _get_json(
                http_get,
                "https://api.apify.com/v2/actor-runs?desc=1&limit=20",
                cabecalhos)
            if resp_runs.ok:
                itens = ((dados_runs.get("data") or {}).get("items")
                         or dados_runs.get("items") or [])
                resultado["runs_recentes"] = [
                    {
                        "run_id": item.get("id"),
                        "ator": item.get("actId"),
                        "status": item.get("status"),
                        "inicio": item.get("startedAt"),
                        "custo_usd": _numero(item.get("usageTotalUsd")),
                    }
                    for item in itens if isinstance(item, dict)
                ]
        except Exception:
            pass
        return resultado
    except Exception as exc:
        return {"disponivel": False, "erro": f"{type(exc).__name__}: {exc}"}


def consultar_gemini(chave, http_get):
    """Valida a chave e lista modelos. Uso agregado NAO vem da chave."""
    if not chave:
        return {"disponivel": False, "erro": "GEMINI_API_KEY não configurada."}
    try:
        resposta, dados = _get_json(
            http_get,
            "https://generativelanguage.googleapis.com/v1beta/models",
            {"x-goog-api-key": chave})
        if not resposta.ok:
            return {"disponivel": False,
                    "erro": f"Google respondeu HTTP {resposta.status_code}.",
                    "dados": dados}
        modelos = [m.get("name") for m in (dados.get("models") or [])
                   if isinstance(m, dict) and m.get("name")]
        return {"disponivel": True, "modelos": modelos,
                "uso_agregado": None}
    except Exception as exc:
        return {"disponivel": False, "erro": f"{type(exc).__name__}: {exc}"}


def rapidapi_quota_recente(eventos):
    """Ultimo header de quota oficial por API, dos eventos medidos."""
    por_host = {}
    for evento in eventos or []:
        if str(evento.get("fornecedor") or "") != "rapidapi":
            continue
        metadados = evento.get("metadados") or {}
        quota = metadados.get("quota") or {}
        if not quota:
            continue
        host = str(evento.get("servico") or "")
        quando = str(evento.get("criado_em") or "")
        atual = por_host.get(host)
        if atual is None or quando >= atual["quando"]:
            por_host[host] = {"host": host, "quando": quando,
                              "quota": quota}
    return [por_host[host] for host in sorted(por_host)]


def reconciliar(oficial_usd, medido_usd):
    """Oficial x medido lado a lado; None = desconhecido, nunca zero."""
    oficial = _numero(oficial_usd)
    medido = _numero(medido_usd)
    if oficial is None or medido is None:
        return {"oficial_usd": oficial, "medido_usd": medido,
                "diferenca_usd": None, "diferenca_pct": None}
    diferenca = oficial - medido
    pct = (diferenca / oficial * 100) if oficial else None
    return {"oficial_usd": oficial, "medido_usd": medido,
            "diferenca_usd": diferenca, "diferenca_pct": pct}
