"""ID do anúncio no detalhe de erro de mídia (OCR e afins).

Em 30/12/2026 o detalhe de erro da atividade de OCR mostrava mídia, etapa,
erro, CDN e origem — mas não dizia de qual anúncio era. O ID já estava
embutido na origem (``captura_visual:CR...:<hash>``) e a mídia tem a coluna
``ad_id``; faltava exibir de forma legível ("Anúncio: CR...").

Este módulo concentra a extração, pura e testável: prefere o ``ad_id``
gravado no item de erro e, para erros já salvos sem ele, deriva o ID da
origem ``captura_visual``. Sem evidência, devolve string vazia — nunca
inventa um ID.
"""


def ad_id_do_erro(item) -> str:
    """ID do anúncio de um item de erro de mídia, ou "" se desconhecido."""
    if not isinstance(item, dict):
        return ""
    ad_id = str(item.get("ad_id") or "").strip()
    if ad_id:
        return ad_id
    origem = str(item.get("url_origem") or "").strip()
    prefixo = "captura_visual:"
    if origem.startswith(prefixo):
        resto = origem[len(prefixo):]
        candidato = resto.split(":", 1)[0].strip()
        if candidato:
            return candidato
    return ""


def orientacao_do_erro(item) -> str:
    """O que o usuário pode fazer diante do erro, em linguagem simples.

    O detalhe visível mostra só anúncio, erro e esta orientação; mídia,
    etapa, CDN e origem são detalhe técnico e ficam no log interno.
    """
    etapa = str((item or {}).get("etapa") or "") if isinstance(item, dict) else ""
    erro = str((item or {}).get("erro") or "") if isinstance(item, dict) else ""
    texto = f"{etapa} {erro}".lower()
    if "url_cdn ausente" in texto:
        return (
            "A imagem deste anúncio não foi encontrada. Colete os anúncios "
            "novamente e depois clique em Refazer."
        )
    return (
        "Clique em Refazer para tentar de novo. Se continuar falhando, "
        "aguarde alguns minutos e tente outra vez."
    )
