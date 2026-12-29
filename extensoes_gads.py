"""Normalização dos títulos de extensões (sitelinks) do Google Ads.

O OCR às vezes salva um sitelink inteiro em dois itens seguidos, quebrando
no travessão: ``"Dia 5"`` + ``"Avenged Sevenfold"`` em vez de
``"Dia 5 – Avenged Sevenfold"``. O card do anúncio já juntava esses
fragmentos na exibição (pós-processamento do OCR), mas a agregação do
Dashboard lia os títulos salvos crus e listava cada metade como uma
extensão separada, inflando também o total.

Aqui cada sitelink volta a ser um item inteiro:

- título que já vem inteiro, com travessão no meio (ex.: ``"Iron Maiden
  – Tour 2026"``), nunca é quebrado;
- fragmento claramente incompleto (``"Dia 5"``, ou título terminando em
  travessão) junta com o item seguinte usando ``" - "``, o mesmo formato
  que o pós-processamento do OCR já usava;
- item em texto no formato legado ``"título — descrição"`` continua
  valendo só o título, exceto quando o lado esquerdo é um fragmento
  ``"Dia N"`` — nesse caso o texto inteiro é o título do sitelink.
"""

import re

_FRAGMENTO_DIA = re.compile(r"(?i)dia\s+\d{1,2}")
_TRAVESSAO_FINAL = re.compile(r"\s*[-–—]\s*$")
_TRAVESSAO_INICIAL = re.compile(r"^\s*[-–—]\s*")


def _texto(valor) -> str:
    return re.sub(r"\s+", " ", str(valor or "")).strip()


def _titulo_e_descricao(item):
    """(título, descrição) de um sitelink em dict ou texto."""
    if isinstance(item, dict):
        titulo = _texto(
            item.get("titulo") or item.get("title")
            or item.get("texto") or item.get("text")
        )
        return titulo, _texto(item.get("descricao") or item.get("description"))
    texto = _texto(item)
    if " — " in texto:
        esquerda, _, direita = texto.partition(" — ")
        if not _FRAGMENTO_DIA.fullmatch(esquerda.strip()):
            # Formato legado "título — descrição": vale só o título.
            return esquerda.strip(), direita.strip()
    return texto, ""


def _fragmento_incompleto(titulo: str) -> bool:
    """True quando o título é só a primeira metade de um sitelink."""
    return bool(
        _FRAGMENTO_DIA.fullmatch(titulo)
        or _TRAVESSAO_FINAL.search(titulo)
    )


def normalizar_sitelinks(sitelinks) -> list:
    """Sitelinks como itens inteiros: [{"titulo": ..., "descricao": ...}]."""
    if isinstance(sitelinks, (str, dict)):
        sitelinks = [sitelinks]
    itens = []
    for item in sitelinks or []:
        titulo, descricao = _titulo_e_descricao(item)
        if titulo:
            itens.append({"titulo": titulo, "descricao": descricao})

    normalizados = []
    indice = 0
    while indice < len(itens):
        atual = itens[indice]
        if indice + 1 < len(itens):
            seguinte = itens[indice + 1]
            titulo_seguinte = _TRAVESSAO_INICIAL.sub("", seguinte["titulo"])
            if (
                _fragmento_incompleto(atual["titulo"])
                and titulo_seguinte
                and not _FRAGMENTO_DIA.fullmatch(titulo_seguinte)
            ):
                base = _TRAVESSAO_FINAL.sub("", atual["titulo"]).strip()
                normalizados.append({
                    "titulo": f"{base} - {titulo_seguinte}",
                    "descricao": atual["descricao"] or seguinte["descricao"],
                })
                indice += 2
                continue
        normalizados.append(atual)
        indice += 1
    return normalizados


def titulos_extensoes(sitelinks) -> list:
    """Títulos inteiros das extensões, na ordem salva, sem quebrar no
    travessão. Duplicatas são preservadas; quem agrega decide deduplicar."""
    return [item["titulo"] for item in normalizar_sitelinks(sitelinks)]
