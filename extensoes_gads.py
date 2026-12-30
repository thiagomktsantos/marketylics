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
  nunca viram uma só por palpite;
- o mesmo vale para a palavra curta que o OCR perdeu no início do
  sitelink (``"Sheeran em São Paulo"``) e para o fragmento cortado na
  borda da imagem (``"Ingressos"`` + ``"Shee"``): só viram o título
  inteiro (``"Ed Sheeran em São Paulo"`` / ``"Ingressos Ed Sheeran"``)
  quando esse inteiro foi lido em outro anúncio da amostra;
- contador de sitelinks ocultos da interface do Google no fim do
  título (``"Quero Vender Meu Ingresso +3"``, ``"+1"``) não é texto
  do anúncio e é removido, na leitura e no já salvo; ``"+"`` no meio
  do título (``"Compre 2 + 1 grátis"``) fica.

Também mora aqui a lógica pura da leitura da fileira de botões
(sitelinks em pílulas lado a lado) e da recuperação de texto curto
perdido entre caixas do OCR, para poder ser testada sem EasyOCR:
o vão entre duas pílulas é menor que o ``gap_minimo`` antigo, então a
fileira não era detectada como botões e caía no fallback de vãos, que
quebrava também onde a palavra curta tinha sumido.
"""

import re

_FRAGMENTO_DIA = re.compile(r"(?i)dia\s+\d{1,2}")
_TRAVESSAO_FINAL = re.compile(r"\s*[-–—]\s*$")
_TRAVESSAO_INICIAL = re.compile(r"^\s*[-–—]\s*")
# Separador no meio do título inteiro: hífen/travessão cercado de espaços
# ("BTS - World Tour Arirang", "Iron Maiden – Tour 2026").
_SEPARADOR_MEIO = re.compile(r"\s+[-–—]\s+")
# Contador de sitelinks ocultos no fim do título ("... +3", "... +1"):
# é da interface do Google, não do anúncio. Só no fim e com espaço
# antes, para não tocar "+" legítimo no meio do texto.
_CONTADOR_OCULTOS = re.compile(r"\s+\+\s?\d{1,2}\s*$")


def _texto(valor) -> str:
    return re.sub(r"\s+", " ", str(valor or "")).strip()


def remover_contador_sitelinks_ocultos(titulo) -> str:
    """Título sem o contador ``+N`` de sitelinks ocultos do Google.

    ``"Quero Vender Meu Ingresso +3"`` vira ``"Quero Vender Meu
    Ingresso"``. Título sem contador, ou com ``"+"`` no meio
    (``"Compre 2 + 1 grátis"``), fica como está; título que é só o
    contador vira vazio e some da lista.
    """
    texto = _texto(titulo)
    if re.fullmatch(r"\+\s?\d{1,2}", texto):
        return ""
    sem_contador = _CONTADOR_OCULTOS.sub("", texto).strip()
    return sem_contador if sem_contador != texto else texto


def _titulo_e_descricao(item):
    """(título, descrição) de um sitelink em dict ou texto."""
    if isinstance(item, dict):
        titulo = remover_contador_sitelinks_ocultos(
            item.get("titulo") or item.get("title")
            or item.get("texto") or item.get("text")
        )
        return titulo, _texto(item.get("descricao") or item.get("description"))
    texto = _texto(item)
    if " — " in texto:
        esquerda, _, direita = texto.partition(" — ")
        if not _FRAGMENTO_DIA.fullmatch(esquerda.strip()):
            # Formato legado "título — descrição": vale só o título.
            return (
                remover_contador_sitelinks_ocultos(esquerda),
                direita.strip(),
            )
    return remover_contador_sitelinks_ocultos(texto), ""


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


def _completar_com_inteiros_conhecidos(titulos, conhecidos) -> list:
    """Completa fragmento usando título inteiro lido na amostra.

    Dois casos reais do anúncio BuyTicket Brasil, em que o OCR perdeu
    a palavra curta ``"Ed"`` e cortou o segundo botão na borda da
    imagem: ``"Sheeran em São Paulo"`` (falta o início) e o par
    ``"Ingressos"`` + ``"Shee"`` (fragmento cortado). Só completa
    quando o título inteiro existe na amostra e é o único candidato —
    sem essa evidência, o fragmento fica como foi lido, sem inventar
    texto.
    """
    titulos = list(titulos or [])
    conhecidos_unicos = {}
    for titulo in conhecidos or []:
        texto = _texto(titulo)
        if texto:
            conhecidos_unicos.setdefault(_chave(texto), texto)
    if not conhecidos_unicos:
        return titulos

    mudou = True
    while mudou:
        mudou = False
        # Falta o início: "Sheeran em São Paulo" -> inteiro conhecido
        # que termina exatamente com esse título.
        for indice, titulo in enumerate(titulos):
            chave = _chave(titulo)
            candidatos = [
                inteiro for chave_inteiro, inteiro in conhecidos_unicos.items()
                if chave_inteiro != chave
                and chave_inteiro.endswith(" " + chave)
                and len(inteiro.split()) - len(titulo.split()) <= 2
            ]
            if len(candidatos) != 1:
                continue
            inteiro = candidatos[0]
            if any(_chave(t) == _chave(inteiro) for t in titulos):
                titulos.pop(indice)
            else:
                titulos[indice] = inteiro
            mudou = True
            break
        if mudou:
            continue
        # Par adjacente com fragmento curto cortado: "Ingressos" +
        # "Shee" -> inteiro conhecido que começa com "Ingressos " e
        # tem uma palavra da qual "Shee" é o começo.
        for indice in range(len(titulos) - 1):
            atual, seguinte = titulos[indice], titulos[indice + 1]
            fragmento = _texto(seguinte)
            if " " in fragmento or not 2 <= len(fragmento) <= 4:
                continue
            prefixo = _chave(atual) + " "
            candidatos = []
            for chave_inteiro, inteiro in conhecidos_unicos.items():
                if not chave_inteiro.startswith(prefixo):
                    continue
                resto = inteiro.split()[len(atual.split()):]
                if any(
                    palavra.casefold().startswith(fragmento.casefold())
                    and (
                        palavra.casefold() != fragmento.casefold()
                        or len(resto) > 1
                    )
                    for palavra in resto
                ):
                    candidatos.append(inteiro)
            if len(candidatos) != 1:
                continue
            inteiro = candidatos[0]
            resto_lista = [
                t for i, t in enumerate(titulos)
                if i not in (indice, indice + 1)
            ]
            if any(_chave(t) == _chave(inteiro) for t in resto_lista):
                titulos = resto_lista
            else:
                titulos = (
                    resto_lista[:indice] + [inteiro] + resto_lista[indice:]
                )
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
    listas = [
        [
            titulo
            for titulo in (
                remover_contador_sitelinks_ocultos(t) for t in lista or []
            )
            if titulo
        ]
        for lista in listas_de_titulos or []
    ]
    inteiros = _inteiros_conhecidos(
        titulo for lista in listas for titulo in lista
    )
    conhecidos = [titulo for lista in listas for titulo in lista]
    return [
        _completar_com_inteiros_conhecidos(
            _consolidar_titulos(lista, inteiros), conhecidos
        )
        for lista in listas
    ]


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


# ---------------------------------------------------------------------------
# Leitura da fileira de botões e recuperação de texto curto (lógica pura)
# ---------------------------------------------------------------------------

def gap_minimo_fileira_botoes(altura_banda, altura_tipica_texto=None) -> int:
    """Vão mínimo (px) para separar blocos numa banda de sitelinks.

    Banda bem mais alta que a linha de texto típica é fileira de
    pílulas: a borda da pílula torna as colunas contínuas dentro dela,
    e o vão vazio entre duas pílulas é pequeno (8px num anúncio real
    da BuyTicket Brasil, com pílula de 36px e texto de 14px). Com o
    mínimo antigo (14px ou 0,9× a altura da banda) as pílulas
    fundiam num bloco só e a fileira caía no fallback de vãos, que
    fragmentava o segundo botão. Banda de texto comum mantém o
    mínimo antigo, acima do espaço normal entre palavras.
    """
    altura = max(1, int(altura_banda or 1))
    tipica = int(altura_tipica_texto or 0)
    if tipica > 0 and altura > tipica * 1.6:
        return max(6, round(tipica * 0.35))
    return max(14, int(altura * 0.9))


def grupos_de_colunas(xs_com_pixel, gap_minimo) -> list:
    """Agrupa colunas com pixel em blocos (x_min, x_max).

    Um vão vazio maior que ``gap_minimo`` quebra um bloco do próximo —
    é assim que duas pílulas lado a lado viram dois sitelinks, em vez
    de um texto grudado.
    """
    xs = sorted(int(x) for x in xs_com_pixel or [])
    if not xs:
        return []
    grupos = []
    x_ini = x_ant = xs[0]
    for x in xs[1:]:
        if x - x_ant > gap_minimo:
            grupos.append((x_ini, x_ant))
            x_ini = x
        x_ant = x
    grupos.append((x_ini, x_ant))
    return grupos


def limiar_vaos_relacionados(vaos):
    """Limiar de vão para separar termos relacionados, ou None.

    O separador perdido (``·``) deixa um vão bem mais largo que o
    espaço entre palavras do mesmo termo. Mas palavra curta perdida
    pelo OCR (o ``"Ed"`` de ``"Ingressos Ed Sheeran"``) também deixa
    um vão largo — menor, porém, que o vão entre dois botões. Por
    isso o limiar nunca fica abaixo de 65% do maior vão: no caso
    real (vãos de palavra ~5px, vão do ``"Ed"`` perdido ~28px, vão
    entre botões ~44px) só o vão entre botões separa, e
    ``"Ingressos Shee"`` não fragmenta em dois sitelinks.
    """
    import math

    ordenados = sorted(int(v) for v in vaos or [])
    if not ordenados:
        return None
    melhor_idx = None
    melhor_razao = 1.0
    for i in range(len(ordenados) - 1):
        razao = (ordenados[i + 1] + 1) / max(1, ordenados[i] + 1)
        if razao > melhor_razao:
            melhor_razao = razao
            melhor_idx = i
    if melhor_idx is None:
        return None
    limiar = ordenados[melhor_idx + 1]
    if melhor_razao < 2.0 or limiar < 8:
        return None
    return max(limiar, math.ceil(ordenados[-1] * 0.65))


def selecionar_texto_intervalo(caixas, x_esq, x_dir) -> str:
    """Texto recuperado de um vão entre caixas do OCR.

    ``caixas`` são ``(x_min, x_max, texto)`` da releitura sensível do
    recorte com margem, já nas coordenadas do recorte original. Só
    valem as caixas com centro dentro do vão ``[x_esq, x_dir]`` — a
    margem existe para dar contexto ao OCR, mas pedaço da palavra
    vizinha que vazar para dentro do recorte não pode entrar no
    resultado (era isso que fazia a recuperação do ``"Ed"`` ser
    rejeitada por vir longa demais, misturada com os vizinhos).

    No meio do botão cortado a releitura volta fundida com os dois
    vizinhos (``"os Ed Sh"``, ``"Ed Shee"``, ``"Ingressos Ed Shee"``):
    a caixa inteira é longa demais e o centro dela cai fora do vão,
    então o ``"Ed"`` de ``"Ingressos Ed Shee"`` sumia mesmo estando
    inteiro na imagem — diferente do início da linha, onde a margem
    só encosta num vizinho e a caixa volta limpa. Para caixa com
    várias palavras, a posição de cada palavra é estimada
    proporcionalmente dentro da caixa e só entra a palavra curta
    cujo centro estimado cai dentro do vão; as vizinhas, com centro
    estimado fora, ficam de fora. Nada é inventado: a palavra vem da
    releitura da própria imagem.

    Aceita texto curto, proporcional à largura do vão: ``"Ed"`` num
    vão de palavra e ``"com"`` no vão do domínio truncado.
    """
    largura = max(0, int(x_dir) - int(x_esq))
    if largura < 2:
        return ""
    limite = max(3, largura // 6)
    # (caixa inteira dentro do vão, texto) — caixa que só encosta no
    # vão é pedaço de vizinho; se há caixa inteira dentro, ela manda.
    candidatos = []
    for x_min, x_max, texto in caixas or []:
        texto = _texto(texto)
        if not texto:
            continue
        palavras = texto.split()
        if len(palavras) > 1:
            # Caixa fundida com os vizinhos: estima onde cada palavra
            # está dentro da caixa, proporcional ao tamanho dela.
            total = len(texto)
            posicao = 0
            for palavra in palavras:
                centro_relativo = (posicao + len(palavra) / 2) / total
                centro = float(x_min) + centro_relativo * (
                    float(x_max) - float(x_min)
                )
                if x_esq <= centro <= x_dir and len(palavra) <= limite:
                    candidatos.append((True, palavra))
                posicao += len(palavra) + 1
            continue
        centro = (float(x_min) + float(x_max)) / 2
        if x_esq <= centro <= x_dir:
            inteira_no_vao = x_min >= x_esq - 2 and x_max <= x_dir + 2
            candidatos.append((inteira_no_vao, texto))
    if not candidatos:
        return ""
    inteiras = [texto for inteira, texto in candidatos if inteira]
    textos = inteiras or [texto for _inteira, texto in candidatos]
    texto = textos[0] if len(textos) == 1 else "".join(textos)
    texto = texto.strip("'\"`´,.;:!?()[]{}/\\").strip()
    if not texto or re.match(r"^\d", texto):
        return ""
    return texto if len(texto) <= limite else ""


# ---------------------------------------------------------------------------
# Domínio exibido truncado sem TLD ("www.buyticketbrasil/")
# ---------------------------------------------------------------------------

_DOMINIO_TRUNCADO = re.compile(
    r"^(?P<prefixo>(?:https?://)?www\.)(?P<host>[a-z0-9-]+)/?$",
    re.IGNORECASE,
)
_DOMINIO_COMPLETO = re.compile(
    r"^(?:https?://)?www\.(?P<host>[a-z0-9-]+)"
    r"(?P<tld>(?:\.[a-z]{2,})+)(?:/.*)?$",
    re.IGNORECASE,
)


def completar_dominio_truncado(url, urls_conhecidas) -> str:
    """Completa ``www.host/`` sem TLD usando domínio lido na amostra.

    O OCR às vezes perde o ``".com"`` final do domínio exibido. Como
    ``www.host/`` não é um domínio válido, e outro anúncio da mesma
    amostra leu ``www.host.com/`` inteiro, completar com esse TLD é
    usar evidência coletada, não inventar: se nenhum domínio
    conhecido bate, ou se há mais de um TLD possível para o mesmo
    host, devolve a URL como está.
    """
    texto = _texto(url)
    truncado = _DOMINIO_TRUNCADO.match(texto)
    if not truncado:
        return texto
    host = truncado.group("host").casefold()
    candidatos = {}
    for conhecida in urls_conhecidas or []:
        for linha in str(conhecida or "").splitlines():
            completo = _DOMINIO_COMPLETO.match(_texto(linha))
            if completo and completo.group("host").casefold() == host:
                tld = completo.group("tld").lower()
                candidatos[tld] = (
                    f"{truncado.group('prefixo')}"
                    f"{truncado.group('host')}{tld}/"
                )
    if len(candidatos) == 1:
        return next(iter(candidatos.values()))
    return texto


def consolidar_ocr_amostra(estruturados) -> list:
    """Consolida OCR estruturado de vários anúncios da mesma amostra.

    Aplica, com evidência da própria amostra: sitelinks fragmentados
    ou sem a palavra curta inicial viram o título inteiro lido em
    outro anúncio, e domínio exibido truncado sem TLD ganha o TLD
    lido em outro anúncio. Sem evidência, nada muda. Devolve dicts
    novos, sem alterar os originais.
    """
    itens = [dict(item or {}) for item in estruturados or []]
    listas_titulos = []
    for item in itens:
        listas_titulos.append(titulos_extensoes(item.get("sitelinks")))
    consolidados = consolidar_fragmentos(listas_titulos)
    urls_conhecidas = [item.get("url_exibida") for item in itens]
    for item, titulos in zip(itens, consolidados):
        if titulos:
            descricoes = {}
            for sitelink in normalizar_sitelinks(item.get("sitelinks")):
                descricoes.setdefault(
                    _chave(sitelink["titulo"]), sitelink["descricao"]
                )
            item["sitelinks"] = [
                {"titulo": titulo, "descricao": descricoes.get(_chave(titulo), "")}
                for titulo in titulos
            ]
        linhas = []
        for linha in str(item.get("url_exibida") or "").splitlines():
            linhas.append(
                completar_dominio_truncado(linha, urls_conhecidas)
                if linha.strip() else linha
            )
        if linhas:
            item["url_exibida"] = "\n".join(linhas)
    return itens
