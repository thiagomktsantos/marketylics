"""Trava das verificações automáticas de fundo para conta nova.

Ao entrar, a plataforma dispara verificações de fundo (manifesto/OCR/CC
do Google Ads, migração de mídias do Meta, transcrições e retentativas).
Numa conta nova, sem empresa e sem concorrentes cadastrados, não há
anúncio nem mídia para verificar — a ação só cria atividade vazia,
consulta o banco à toa e confunde quem acabou de chegar (pedido do
Thiago em 31/12/2026, ao testar a conta nova).

Regra pura, testável isolada: a verificação automática só roda quando
há empresa ou concorrente cadastrado, ou mídia/anúncio já coletado.
Quem já tem dados não muda em nada. Se a consulta que confere isso
falhar, roda como antes (fail-open): a trava nunca pode desligar a
verificação de quem tem dados por causa de uma falha de leitura.
"""


def tem_empresa_ou_concorrente(minha_empresa, concorrentes) -> bool:
    empresa = minha_empresa or {}
    if isinstance(empresa, dict) and str(empresa.get("nome") or "").strip():
        return True
    return any(
        isinstance(c, dict) and str(c.get("nome") or "").strip()
        for c in (concorrentes or [])
    )


def _cache_tem_anuncios(cache) -> bool:
    """Cache de anúncios (Meta) com ao menos um anúncio coletado."""
    if not isinstance(cache, dict):
        return False
    for entrada in cache.values():
        if isinstance(entrada, dict) and (entrada.get("data") or []):
            return True
        if isinstance(entrada, list) and entrada:
            return True
    return False


def deve_rodar_por_dados(dados) -> bool:
    """Decisão pela sessão: empresa/concorrente ou anúncio já coletado."""
    dados = dados or {}
    if tem_empresa_ou_concorrente(
        dados.get("minha_empresa"), dados.get("concorrentes")
    ):
        return True
    return _cache_tem_anuncios(dados.get("ads_cache"))


def decidir(consulta_ok: bool, tem_cadastro: bool, tem_midia: bool) -> bool:
    """Decisão pela consulta ao banco, com fail-open em falha de leitura."""
    if not consulta_ok:
        return True
    return bool(tem_cadastro or tem_midia)
