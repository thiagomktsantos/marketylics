"""Regras puras da coleta de redes sociais por período.

A coleta é por período (7/15/30/90 dias): buscar só as 12 publicações
mais recentes não cobre o período de um perfil que posta muito. Este
módulo decide quantas páginas pedir, quando parar de paginar e quando
o limite realmente cortou o período (só aí cabe aviso ao usuário, sem
nome de fornecedor).
"""

import datetime as _dt
import math
import re

POSTS_POR_PAGINA = 12
MAX_PAGINAS_FEED = 30


def paginas_iniciais(periodo_dias):
    """Páginas para a primeira busca, estimando ~1 publicação/dia."""
    try:
        dias = max(1, int(periodo_dias or 30))
    except (TypeError, ValueError):
        dias = 30
    return min(MAX_PAGINAS_FEED, max(2, math.ceil(dias / POSTS_POR_PAGINA) + 1))


def data_post(post):
    """Data (date) de um post normalizado dd/mm/aaaa; None sem data."""
    try:
        return _dt.datetime.strptime(
            str((post or {}).get("date") or "").strip(), "%d/%m/%Y"
        ).date()
    except ValueError:
        return None


def data_item_bruto(item):
    """Data de um item bruto do feed (taken_at em segundos)."""
    bruto = (item or {}).get("taken_at") or (item or {}).get("taken_at_timestamp")
    try:
        return _dt.datetime.fromtimestamp(float(bruto)).date()
    except (TypeError, ValueError, OSError, OverflowError):
        return None


def mais_antiga(datas):
    validas = [d for d in datas if d is not None]
    return min(validas) if validas else None


def cobriu_periodo(datas, limite):
    """True quando já buscou até antes do início do período."""
    antiga = mais_antiga(datas)
    return antiga is not None and antiga <= limite


def proxima_pagina(paginas_pedidas, qtd_posts, datas, limite):
    """Próximo tamanho de busca na fonte que pagina por `pages`.

    None quando já cobriu o período, quando a fonte devolveu menos do
    que uma página cheia por página pedida (acabou o feed) ou quando
    bateu o teto de páginas.
    """
    if cobriu_periodo(datas, limite):
        return None
    if paginas_pedidas >= MAX_PAGINAS_FEED:
        return None
    if qtd_posts < paginas_pedidas * POSTS_POR_PAGINA:
        return None
    return min(MAX_PAGINAS_FEED, paginas_pedidas * 2)


def extrair_cursor(payload):
    """Cursor da próxima página num payload de feed, se a API expuser."""
    if isinstance(payload, dict):
        for chave in ("next_max_id", "max_id", "end_cursor", "next_cursor"):
            valor = payload.get(chave)
            if valor not in (None, "", False):
                return str(valor)
        for chave in ("page_info", "paging", "data", "user", "media",
                      "edge_owner_to_timeline_media",
                      "xdt_api__v1__feed__user_timeline_graphql_connection"):
            cursor = extrair_cursor(payload.get(chave))
            if cursor:
                return cursor
    return ""


def aviso_cobertura(fonte_posts, qtd_buscados, datas, limite, total_posts=0,
                    paginas_feed=0):
    """Aviso ao usuário só quando o limite cortou o período de verdade.

    Sem corte (buscou até antes do início do período, ou o perfil não
    tem mais publicações do que as buscadas) não há aviso. O texto não
    cita fornecedor: detalhe interno não chega ao usuário.
    """
    antiga = mais_antiga(datas)
    if antiga is None or antiga <= limite:
        return ""
    if total_posts and qtd_buscados >= total_posts:
        return ""
    if fonte_posts == "instagram_data":
        if paginas_feed and paginas_feed < MAX_PAGINAS_FEED:
            return ""
        return (
            "Coleta concluída com as publicações mais recentes do "
            "Instagram. Publicações mais antigas do período podem não "
            "entrar na análise."
        )
    return (
        f"Coleta concluída com as {qtd_buscados} publicações mais "
        "recentes do Instagram. Publicações mais antigas do período "
        "podem não entrar na análise."
    )


def chave_segura(texto):
    """Texto seguro para chave de widget/classe CSS (handle tem ponto)."""
    return re.sub(r"[^A-Za-z0-9_]+", "_", str(texto or "")).strip("_") or "perfil"
