"""Regras puras de apresentação usadas nas correções do diagnóstico.

Sem Streamlit, rede ou banco: apenas contagens e textos que precisam ser
iguais entre Dashboard, Redes Sociais e Confronto de Sites.
"""

from __future__ import annotations

import re


TIPOS_ANALISES_SITES = ("individual", "geral")


def contagem_analises_sites(analises) -> int:
    """Conta só relatórios visíveis em Confronto de Sites.

    ``analises_salvas`` também guarda insights de Oportunidades; esses itens
    não podem inflar o badge da página de Sites.
    """

    return sum(
        1
        for analise in (analises or [])
        if isinstance(analise, dict)
        and analise.get("tipo") in TIPOS_ANALISES_SITES
    )


def base_engajamento_texto(
    *,
    amostra_posts: int,
    ultima_coleta: str = "",
    estimado: bool = False,
) -> str:
    """Texto curto com fórmula, amostra e referência temporal."""

    try:
        amostra = max(0, int(amostra_posts or 0))
    except (TypeError, ValueError):
        amostra = 0
    coleta = str(ultima_coleta or "").strip()
    referencia = f" Última coleta: {coleta}." if coleta else ""
    if estimado or amostra == 0:
        return (
            "Engajamento estimado sem publicações na amostra coletada; "
            "não compare com valores medidos em outra base." + referencia
        )
    plural = "publicações" if amostra != 1 else "publicação"
    return (
        f"Base: {amostra} {plural} da coleta. "
        "Eng/post = (curtidas + comentários) ÷ publicações; "
        "Engaj.% = eng/post ÷ seguidores × 100." + referencia
    )


def _normalizar_nome(valor) -> str:
    texto = re.sub(r"\s*\(https?://[^)]*\)\s*$", "", str(valor or "").strip(), flags=re.I)
    return " ".join(texto.split()).casefold()


def corrigir_rotulo_titulo_empresa(titulo: str, minha_empresa: str) -> tuple[str, bool]:
    """Corrige título de card que chama a própria empresa de concorrente."""

    texto = " ".join(str(titulo or "").split()).strip()
    principal = _normalizar_nome(minha_empresa)
    if not texto or not principal:
        return texto, texto.casefold().startswith("minha empresa")

    sem_rotulo = re.sub(
        r"^(?:minha empresa|concorrente)\s*[:\-–—]\s*",
        "",
        texto,
        flags=re.I,
    ).strip()
    if _normalizar_nome(sem_rotulo) == principal:
        return f"Minha empresa: {sem_rotulo}", True
    return texto, texto.casefold().startswith("minha empresa")
