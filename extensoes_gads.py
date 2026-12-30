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
  ``"Dia N"`` — nesse caso o texto inteiro é o título do sitelink;
- fragmento genérico (ex.: ``"BTS"`` + ``"World Tour Arirang"``) só é
  tratado como metade quando a extensão inteira
  (``"BTS - World Tour Arirang"``) existe na mesma lista ou em outro
  anúncio da amostra: aí as duas metades do mesmo anúncio viram o item
  inteiro (ou somem, se o inteiro já está na lista). Sem o inteiro
  conhecido, nada é juntado — duas extensões distintas e legítimas
  nunca viram uma só por palpite.
"""

import re

_FRAGMENTO_DIA = re.compile(r"(?i)dia\s+\d{1,2}")
_TRAVESSAO_FINAL = re.compile(r"\s*[-–—]\s*$")
_TRAVESSAO_INICIAL = re.compile(r"^\s*[-–—]\s*")
# Separador no meio do título inteiro: hífen/travessão cercado de espaços
# ("BTS - World Tour Arirang", "Iron Maiden – Tour 2026").
_SEPARADOR_MEIO = re.compile(r"\s+[-–—]\s+")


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


def _chave(titulo: str) -> str:
    return _texto(titulo).casefold()


def _metades(titulo: str):
    """(esquerda, direita) de um título inteiro com separador no meio,
    ou None quando o título não tem separador cercado de espaços."""
    partes = _SEPARADOR_MEIO.split(_texto(titulo), maxsplit=1)
    if len(partes) == 2 and partes[0] and partes[1]:
        return partes[0], partes[1]
    return None


def _inteiros_conhecidos(titulos) -> dict:
    """{(chave_esquerda, chave_direita): título inteiro} dos títulos
    que já vêm inteiros, com separador no meio."""
    inteiros = {}
    for titulo in titulos or []:
        metades = _metades(titulo)
        if metades:
            inteiros.setdefault(
                (_chave(metades[0]), _chave(metades[1])), _texto(titulo)
            )
    return inteiros


def _consolidar_titulos(titulos, inteiros) -> list:
    """Junta as duas metades de um sitelink dentro da lista de um anúncio.

    Só age quando o título inteiro é conhecido (``inteiros``) e as duas
    metades estão na mesma lista: elas viram o item inteiro na posição
    da primeira metade — ou somem, se o inteiro já está na lista.
    Metade sozinha, ou par sem inteiro conhecido, fica como está.
    """
    titulos = list(titulos or [])
    if not inteiros:
        return titulos
    mudou = True
    while mudou:
        mudou = False
        for (chave_esq, chave_dir), inteiro in inteiros.items():
            idx_esq = next(
                (i for i, t in enumerate(titulos) if _chave(t) == chave_esq),
                None,
            )
            idx_dir = next(
                (i for i, t in enumerate(titulos)
                 if i != idx_esq and _chave(t) == chave_dir),
                None,
            )
            if idx_esq is None or idx_dir is None:
                continue
            inteiro_na_lista = any(
                _chave(t) == _chave(inteiro) for t in titulos
            )
            primeiro = min(idx_esq, idx_dir)
            titulos = [
                t for i, t in enumerate(titulos)
                if i not in (idx_esq, idx_dir)
            ]
            if not inteiro_na_lista:
                titulos.insert(primeiro, inteiro)
            mudou = True
            break
    return titulos


def consolidar_fragmentos(listas_de_titulos) -> list:
    """Consolida os títulos de extensões de vários anúncios.

    ``listas_de_titulos`` é uma lista por anúncio. Os títulos inteiros
    de toda a amostra servem de referência: num anúncio que salvou as
    duas metades separadas (``"BTS"`` + ``"World Tour Arirang"``), elas
    viram a extensão inteira que outro anúncio salvou completa
    (``"BTS - World Tour Arirang"``), em vez de contar como duas
    extensões distintas. Sem inteiro conhecido na amostra, nenhuma
    lista muda.
    """
    listas = [list(lista or []) for lista in listas_de_titulos or []]
    inteiros = _inteiros_conhecidos(
        titulo for lista in listas for titulo in lista
    )
    return [_consolidar_titulos(lista, inteiros) for lista in listas]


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

    # Metades genéricas com o inteiro na mesma lista ("BTS" +
    # "World Tour Arirang" + "BTS - World Tour Arirang"): as metades
    # somem e fica só o item inteiro.
    titulos = [item["titulo"] for item in normalizados]
    consolidados = _consolidar_titulos(
        titulos, _inteiros_conhecidos(titulos)
    )
    if consolidados == titulos:
        return normalizados
    restantes = list(normalizados)
    resultado = []
    for titulo in consolidados:
        posicao = next(
            (i for i, item in enumerate(restantes)
             if _chave(item["titulo"]) == _chave(titulo)),
            None,
        )
        if posicao is None:
            resultado.append({"titulo": titulo, "descricao": ""})
        else:
            resultado.append(restantes.pop(posicao))
    return resultado


def titulos_extensoes(sitelinks) -> list:
    """Títulos inteiros das extensões, na ordem salva, sem quebrar no
    travessão. Duplicatas são preservadas; quem agrega decide deduplicar."""
    return [item["titulo"] for item in normalizar_sitelinks(sitelinks)]
