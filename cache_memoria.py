"""Limites puros para caches em memória do aplicativo.

Os caches grandes (JSONs de anúncios, checkpoints do Google Ads, backups
de desfazer e legendas do YouTube) vivem em ``st.cache_resource`` e, sem
teto, crescem para sempre: entrada vencida continuava ocupando memória e
cada usuário novo somava mais uma cópia. Estas funções despejam o que
venceu e mantêm um teto de entradas, removendo as mais antigas primeiro
(a ordem de inserção do dict é a ordem de chegada; quem é relido pode ser
movido para o fim por quem chama).

Módulo puro, sem Streamlit, para testar isolado.
"""

from __future__ import annotations


def despejar_vencidos(dados: dict, agora: float, ttl_seg: float,
                      campo_quando: str = "quando") -> int:
    """Remove entradas cujo ``campo_quando`` venceu o TTL. Retorna quantas."""
    if not isinstance(dados, dict) or ttl_seg is None or ttl_seg <= 0:
        return 0
    vencidas = [
        chave for chave, item in list(dados.items())
        if isinstance(item, dict)
        and agora - float(item.get(campo_quando) or 0) >= ttl_seg
    ]
    for chave in vencidas:
        dados.pop(chave, None)
    return len(vencidas)


def limitar_entradas(dados: dict, maximo: int) -> int:
    """Mantém no máximo ``maximo`` entradas, removendo as mais antigas."""
    if not isinstance(dados, dict) or maximo is None or maximo < 0:
        return 0
    removidas = 0
    while len(dados) > maximo:
        dados.pop(next(iter(dados)), None)
        removidas += 1
    return removidas


def registrar_limitado(dados: dict, chave, valor, maximo: int,
                       agora: float | None = None,
                       ttl_seg: float | None = None,
                       campo_quando: str = "quando") -> None:
    """Insere/atualiza ``chave`` como a entrada mais recente e aplica teto.

    Atualizar uma chave existente a move para o fim (mais recente), para o
    despejo por teto remover primeiro quem está parado há mais tempo.
    """
    if not isinstance(dados, dict):
        return
    if agora is not None and ttl_seg:
        despejar_vencidos(dados, agora, ttl_seg, campo_quando)
    dados.pop(chave, None)
    dados[chave] = valor
    limitar_entradas(dados, maximo)


def tocar(dados: dict, chave) -> None:
    """Marca ``chave`` como a mais recente sem mudar o valor."""
    if isinstance(dados, dict) and chave in dados:
        dados[chave] = dados.pop(chave)
