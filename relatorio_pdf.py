"""PDF da análise do Marketylics: a mesma análise da plataforma, formatada.

A ideia deste módulo é fidelidade, não um documento novo: o texto de
entrada é exatamente a análise de IA exibida na tela (o mesmo markdown que
antes era baixado como .txt) e o PDF reproduz esse conteúdo integral, na
mesma ordem, apenas com apresentação de documento — espelhando a leitura
visual da plataforma:

- cabeçalho enxuto com marca, título da análise, seção e data;
- bloco "Empresas analisadas" no topo, como na tela, com a minha empresa
  destacada (quando o chamador informa as empresas);
- cada seção da análise (headings ``##``/``###`` ou títulos em negrito que
  funcionam como seção) vira um bloco com faixa de título colorida, no
  estilo dos cards de seção da plataforma;
- itens de lista em caixas sombreadas individuais, como os cartões em
  grade da tela;
- parágrafos, negrito/itálico, tabelas, citações e links preservados.

Nenhum texto novo é criado além de cabeçalho, bloco de empresas, rodapé e
paginação. Nada é resumido, reordenado ou cortado.

Uso:
    pdf_bytes = gerar_pdf_relatorio(
        "Análise Comparativa — Meta Ads", texto_md, subtitulo="Meta Ads",
        empresas=[("Minha Loja", "Minha empresa"),
                  ("Concorrente A", "Concorrente")])

Retorna b"" se o texto estiver vazio ou se o reportlab não estiver
instalado, para o chamador poder cair para o download .txt sem quebrar a
tela. Qualquer outra falha de geração também resulta em b"".
"""

import html
import re
from datetime import date
from io import BytesIO

__all__ = ["gerar_pdf_relatorio"]

# Paleta da plataforma (cards de seção e contexto de empresas do app).
_AZUL_ESCURO = "#123252"
_AZUL = "#3a9fd6"
_AZUL_TITULO_FUNDO = "#eef3f8"
_CINZA_TEXTO = "#374151"
_CINZA_BORDA = "#dbe3ec"
_CAIXA_FUNDO = "#f8fafc"
_CAIXA_BORDA = "#e2e8f0"
_MINHA_FUNDO = "#e1f5eb"
_MINHA_TEXTO = "#16613f"
_CONCORRENTE_FUNDO = "#edf3fa"
_CONCORRENTE_TEXTO = "#365575"


def _limpar_texto(texto):
    """Remove HTML embutido e caracteres que a fonte padrão não imprime."""
    texto = str(texto or "")
    # Quebras de linha do HTML viram quebra de linha de verdade.
    texto = re.sub(r"<\s*br\s*/?>", "\n", texto, flags=re.IGNORECASE)
    texto = re.sub(r"</\s*(p|div|li|tr|h[1-6])\s*>", "\n", texto, flags=re.IGNORECASE)
    texto = re.sub(r"<[^>]+>", "", texto)
    texto = html.unescape(texto)
    # Pontuação tipográfica comum vira equivalente imprimível, em vez de
    # sumir (ex.: o travessão dos títulos "Análise — Meta Ads — ...").
    for original, substituto in (
            ("\u2014", "-"), ("\u2013", "-"), ("\u201c", '"'),
            ("\u201d", '"'), ("\u2018", "'"), ("\u2019", "'"),
            ("\u2026", "..."), ("\u2022", "-"), ("\u2192", "->")):
        texto = texto.replace(original, substituto)
    # Helvetica (fonte padrão do reportlab) cobre latin-1; o que estiver fora
    # (emojis, símbolos) é descartado em vez de virar quadrado ou quebrar.
    texto = texto.encode("latin-1", "ignore").decode("latin-1")
    # Espaços não-quebráveis e tabs atrapalham a quebra de linha.
    texto = texto.replace("\xa0", " ").replace("\t", "    ")
    return texto


def _inline(texto):
    """Converte marcação inline de markdown para o mini-HTML do reportlab."""
    texto = html.escape(texto, quote=False)

    # Links [rótulo](url): rótulo clicável e URL ao lado quando diferente,
    # para nenhuma informação da análise se perder no papel.
    def _link(m):
        rotulo, url = m.group(1).strip(), m.group(2).strip()
        if not url:
            return rotulo
        url_attr = url.replace('"', "%22")
        if url != rotulo:
            return '<a href="%s" color="#1d6fb8">%s</a> (%s)' % (
                url_attr, rotulo, url)
        return '<a href="%s" color="#1d6fb8">%s</a>' % (url_attr, rotulo)

    texto = re.sub(r"\[([^\]]*)\]\(([^)]*)\)", _link, texto)
    texto = re.sub(r"`([^`]+)`", r'<font face="Courier">\1</font>', texto)
    texto = re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", texto)
    texto = re.sub(r"__([^_]+)__", r"<b>\1</b>", texto)
    texto = re.sub(r"~~([^~]+)~~", r"<strike>\1</strike>", texto)
    texto = re.sub(r"(?<!\*)\*([^*\n]+)\*(?!\*)", r"<i>\1</i>", texto)
    texto = re.sub(r"(?<!_)_([^_\n]+)_(?!_)", r"<i>\1</i>", texto)
    return texto.strip()


def _eh_linha_tabela(linha):
    return linha.strip().startswith("|") and linha.strip().endswith("|")


def _eh_separador_tabela(linha):
    return bool(re.match(r"^\s*\|?[\s:|-]+\|?\s*$", linha)) and "-" in linha


def _celulas(linha):
    return [c.strip() for c in linha.strip().strip("|").split("|")]


def _titulo_secao_negrito(despida):
    """Linha só com negrito que funciona como título de seção na análise.

    Ex.: ``**Pontos fortes**`` ou ``**Oportunidades:**``. Linhas como
    ``**Motivação:** texto...`` são conteúdo, não seção, e não casam aqui.
    """
    m = re.match(r"^\*\*(.+?)\*\*:?$", despida)
    if not m:
        m = re.match(r"^\*\*(.+?):\*\*$", despida)
    if not m:
        return None
    titulo = m.group(1).strip().rstrip(":").strip()
    # Título de seção é curto e não é uma frase completa.
    if not titulo or len(titulo) > 100 or titulo.endswith((".", "!", "?")):
        return None
    return titulo


def _blocos(texto):
    """Quebra o markdown em blocos, na ordem exata em que aparecem."""
    linhas = texto.splitlines()
    blocos = []
    paragrafo = []
    i = 0

    def fechar_paragrafo():
        if paragrafo:
            blocos.append(("paragrafo", " ".join(paragrafo)))
            paragrafo.clear()

    while i < len(linhas):
        linha = linhas[i].rstrip()
        despida = linha.strip()

        if not despida:
            fechar_paragrafo()
            i += 1
            continue

        # Bloco de código cercado: reproduz como está.
        if despida.startswith("```"):
            fechar_paragrafo()
            codigo = []
            i += 1
            while i < len(linhas) and not linhas[i].strip().startswith("```"):
                codigo.append(linhas[i].rstrip())
                i += 1
            i += 1  # cerca de fechamento (ou fim do texto)
            if codigo:
                blocos.append(("codigo", "\n".join(codigo)))
            continue

        # Tabela markdown simples (cabeçalho + separador + linhas).
        if (_eh_linha_tabela(linha) and i + 1 < len(linhas)
                and _eh_separador_tabela(linhas[i + 1])):
            fechar_paragrafo()
            cabecalho = _celulas(linha)
            corpo = []
            i += 2
            while i < len(linhas) and _eh_linha_tabela(linhas[i]):
                corpo.append(_celulas(linhas[i]))
                i += 1
            blocos.append(("tabela", cabecalho, corpo))
            continue

        m = re.match(r"^(#{1,6})\s+(.*)$", despida)
        if m:
            fechar_paragrafo()
            blocos.append(("secao", min(len(m.group(1)), 3),
                           m.group(2).strip().rstrip("#").strip()))
            i += 1
            continue

        titulo_negrito = _titulo_secao_negrito(despida)
        if titulo_negrito:
            fechar_paragrafo()
            blocos.append(("secao", 2, titulo_negrito))
            i += 1
            continue

        if re.match(r"^(-{3,}|\*{3,}|_{3,})$", despida):
            fechar_paragrafo()
            blocos.append(("separador",))
            i += 1
            continue

        # Listas: itens consecutivos; subitens e continuações indentadas
        # ficam dentro da caixa do item pai, sem perder conteúdo.
        m_item = re.match(r"^(\s*)[-*+]\s+(.*)$", linha)
        m_num = re.match(r"^(\s*)\d+[.)]\s+(.*)$", linha)
        if m_item or m_num:
            fechar_paragrafo()
            numerada = bool(m_num)
            itens = []  # cada item: [texto, [sublinhas]]
            while i < len(linhas):
                atual = linhas[i].rstrip()
                mm = (re.match(r"^(\s*)\d+[.)]\s+(.*)$", atual) if numerada
                      else re.match(r"^(\s*)[-*+]\s+(.*)$", atual))
                outro = (re.match(r"^(\s*)[-*+]\s+(.*)$", atual) if numerada
                         else re.match(r"^(\s*)\d+[.)]\s+(.*)$", atual))
                if mm and len(mm.group(1)) < 2:
                    itens.append([mm.group(2).strip(), []])
                    i += 1
                elif (mm or outro) and itens:
                    sub = (mm or outro).group(2).strip()
                    if sub:
                        itens[-1][1].append(sub)
                    i += 1
                elif atual.strip() and atual[:1] in (" ", "\t") and itens:
                    # Continuação indentada do item anterior.
                    itens[-1][1].append(atual.strip())
                    i += 1
                else:
                    break
            blocos.append(("lista", numerada, itens))
            continue

        if despida.startswith(">"):
            fechar_paragrafo()
            citacao = []
            while i < len(linhas) and linhas[i].strip().startswith(">"):
                citacao.append(linhas[i].strip().lstrip(">").strip())
                i += 1
            blocos.append(("citacao", " ".join(c for c in citacao if c)))
            continue

        paragrafo.append(despida)
        i += 1

    fechar_paragrafo()
    return blocos


def _normalizar_empresas(empresas):
    """Aceita [(nome, papel)], [nome] ou [{'nome':..., 'papel':...}]."""
    normalizadas = []
    for empresa in empresas or []:
        if isinstance(empresa, dict):
            nome = empresa.get("nome") or empresa.get("name") or ""
            papel = empresa.get("papel") or empresa.get("role") or ""
            if not papel and empresa.get("minha"):
                papel = "Minha empresa"
        elif isinstance(empresa, (list, tuple)):
            nome = empresa[0] if empresa else ""
            papel = empresa[1] if len(empresa) > 1 else ""
        else:
            nome, papel = empresa, ""
        nome = _limpar_texto(nome).strip()
        papel = _limpar_texto(papel).strip()
        if nome:
            normalizadas.append((nome, papel))
    return normalizadas


def gerar_pdf_relatorio(titulo, texto, subtitulo=None, empresas=None):
    """Gera o PDF da análise e retorna os bytes (b"" em caso de falha).

    ``empresas`` é opcional: lista de (nome, papel) na ordem da tela
    (minha empresa primeiro), renderizada como o bloco "Empresas
    analisadas" da plataforma. Sem empresas, o PDF é só a análise.
    """
    texto_limpo = _limpar_texto(texto)
    if not texto_limpo.strip():
        return b""
    try:
        return _gerar(titulo, texto_limpo, subtitulo,
                      _normalizar_empresas(empresas))
    except Exception:
        # Nunca derrubar a tela por causa do PDF: o chamador usa o .txt.
        return b""


def _gerar(titulo, texto, subtitulo, empresas):
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_LEFT
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import cm
    from reportlab.platypus import (
        HRFlowable,
        KeepTogether,
        Paragraph,
        Preformatted,
        SimpleDocTemplate,
        Spacer,
        Table,
        TableStyle,
    )

    titulo = _limpar_texto(titulo).strip() or "Relatório de análise"
    subtitulo = _limpar_texto(subtitulo).strip() if subtitulo else ""
    largura_util = A4[0] - 3.2 * cm

    estilos = {
        "marca": ParagraphStyle(
            "marca", fontName="Helvetica-Bold", fontSize=13, leading=16,
            textColor=colors.white),
        "marca_secao": ParagraphStyle(
            "marca_secao", fontName="Helvetica", fontSize=9.5, leading=13,
            textColor=colors.HexColor("#bcd7ee"), alignment=2),
        "titulo": ParagraphStyle(
            "titulo", fontName="Helvetica-Bold", fontSize=19, leading=24,
            textColor=colors.HexColor(_AZUL_ESCURO), spaceAfter=4),
        "meta": ParagraphStyle(
            "meta", fontName="Helvetica", fontSize=10, leading=14,
            textColor=colors.HexColor("#64748b")),
        "empresas_rotulo": ParagraphStyle(
            "empresas_rotulo", fontName="Helvetica-Bold", fontSize=8.5,
            leading=11, textColor=colors.HexColor("#173653")),
        "empresa": ParagraphStyle(
            "empresa", fontName="Helvetica", fontSize=9.5, leading=13),
        "secao1": ParagraphStyle(
            "secao1", fontName="Helvetica-Bold", fontSize=12.5, leading=16,
            textColor=colors.white),
        "secao2": ParagraphStyle(
            "secao2", fontName="Helvetica-Bold", fontSize=11, leading=14,
            textColor=colors.HexColor(_AZUL_ESCURO)),
        "secao3": ParagraphStyle(
            "secao3", fontName="Helvetica-Bold", fontSize=10, leading=13,
            textColor=colors.HexColor("#245b91")),
        "corpo": ParagraphStyle(
            "corpo", fontName="Helvetica", fontSize=10.5, leading=15.5,
            textColor=colors.HexColor(_CINZA_TEXTO), alignment=TA_LEFT,
            spaceAfter=7),
        "item": ParagraphStyle(
            "item", fontName="Helvetica", fontSize=10, leading=14.5,
            textColor=colors.HexColor(_CINZA_TEXTO)),
        "citacao": ParagraphStyle(
            "citacao", fontName="Helvetica-Oblique", fontSize=10.5,
            leading=15.5, textColor=colors.HexColor("#475569")),
        "codigo": ParagraphStyle(
            "codigo", fontName="Courier", fontSize=8.5, leading=11.5,
            textColor=colors.HexColor(_CINZA_TEXTO)),
        "celula": ParagraphStyle(
            "celula", fontName="Helvetica", fontSize=9.5, leading=13,
            textColor=colors.HexColor(_CINZA_TEXTO)),
        "celula_cab": ParagraphStyle(
            "celula_cab", fontName="Helvetica-Bold", fontSize=9.5, leading=13,
            textColor=colors.white),
    }

    fluxo = []

    # ---- Cabeçalho enxuto (sem página de capa separada) ----
    cabecalho = Table(
        [[Paragraph("Marketylics", estilos["marca"]),
          Paragraph(_inline(subtitulo), estilos["marca_secao"])]],
        colWidths=[largura_util * 0.55, largura_util * 0.45])
    cabecalho.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor(_AZUL_ESCURO)),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 9),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 9),
        ("LEFTPADDING", (0, 0), (-1, -1), 14),
        ("RIGHTPADDING", (0, 0), (-1, -1), 14),
        ("ROUNDEDCORNERS", [6, 6, 6, 6]),
    ]))
    fluxo.append(cabecalho)
    fluxo.append(Spacer(1, 0.45 * cm))
    fluxo.append(Paragraph(_inline(titulo), estilos["titulo"]))
    meta = " · ".join(filter(None, [
        subtitulo, "gerado em %s" % date.today().strftime("%d/%m/%Y")]))
    fluxo.append(Paragraph(_inline(meta), estilos["meta"]))
    fluxo.append(HRFlowable(width="100%", thickness=2.2,
                            color=colors.HexColor(_AZUL),
                            spaceBefore=8, spaceAfter=14))

    # ---- Empresas analisadas, como no topo da análise na tela ----
    if len(empresas) >= 2:
        fluxo.append(Paragraph("EMPRESAS ANALISADAS",
                               estilos["empresas_rotulo"]))
        fluxo.append(Spacer(1, 0.18 * cm))
        colunas = min(len(empresas), 3)
        largura_chip = (largura_util - (colunas - 1) * 8) / colunas
        celulas, fundos = [], []
        for nome, papel in empresas:
            minha = papel.casefold().startswith("minha")
            cor = _MINHA_TEXTO if minha else _CONCORRENTE_TEXTO
            rotulo = "<b>%s</b>" % _inline(nome)
            if papel:
                rotulo += " · %s" % _inline(papel)
            estilo = ParagraphStyle(
                "empresa_%s" % cor, parent=estilos["empresa"],
                textColor=colors.HexColor(cor))
            celulas.append(Paragraph(rotulo, estilo))
            fundos.append(_MINHA_FUNDO if minha else _CONCORRENTE_FUNDO)
        linhas_chip = [celulas[i:i + colunas]
                       for i in range(0, len(celulas), colunas)]
        tabela_empresas = Table(
            linhas_chip,
            colWidths=[largura_chip] * colunas, hAlign="LEFT")
        estilo_tabela = [
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("TOPPADDING", (0, 0), (-1, -1), 7),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
            ("LEFTPADDING", (0, 0), (-1, -1), 10),
            ("RIGHTPADDING", (0, 0), (-1, -1), 10),
            ("ROUNDEDCORNERS", [6, 6, 6, 6]),
        ]
        for pos, fundo in enumerate(fundos):
            lin, col = divmod(pos, colunas)
            estilo_tabela.append(
                ("BACKGROUND", (col, lin), (col, lin),
                 colors.HexColor(fundo)))
        tabela_empresas.setStyle(TableStyle(estilo_tabela))
        fluxo.append(tabela_empresas)
        fluxo.append(Spacer(1, 0.55 * cm))

    # ---- A análise integral, na mesma ordem da tela ----
    def faixa_secao(nivel, texto_secao):
        """Faixa de título do card de seção, no estilo da plataforma."""
        rotulo = _inline(texto_secao).upper()
        if nivel == 1:
            faixa = Table(
                [[Paragraph(rotulo, estilos["secao1"])]],
                colWidths=[largura_util])
            faixa.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, -1),
                 colors.HexColor(_AZUL_ESCURO)),
                ("TOPPADDING", (0, 0), (-1, -1), 9),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 9),
                ("LEFTPADDING", (0, 0), (-1, -1), 14),
                ("RIGHTPADDING", (0, 0), (-1, -1), 14),
                ("ROUNDEDCORNERS", [6, 6, 6, 6]),
            ]))
        else:
            faixa = Table(
                [["", Paragraph(rotulo, estilos["secao%d" % nivel])]],
                colWidths=[0.16 * cm, largura_util - 0.16 * cm])
            faixa.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (0, 0), colors.HexColor(_AZUL)),
                ("BACKGROUND", (1, 0), (1, 0),
                 colors.HexColor(_AZUL_TITULO_FUNDO)),
                ("BOX", (0, 0), (-1, -1), 0.6,
                 colors.HexColor(_CINZA_BORDA)),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 8),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
                ("LEFTPADDING", (1, 0), (1, 0), 12),
                ("RIGHTPADDING", (1, 0), (1, 0), 12),
                ("ROUNDEDCORNERS", [6, 6, 6, 6]),
            ]))
        faixa.keepWithNext = 1
        return faixa

    def caixas_lista(numerada, itens):
        """Itens em caixas sombreadas, como os cartões em grade da tela."""
        textos = []
        for pos, (item, subitens) in enumerate(itens, start=1):
            marcador = ("%d." % pos) if numerada else "•"
            conteudo = ('<font color="%s"><b>%s</b></font>&nbsp;&nbsp;%s'
                        % (_AZUL, marcador, _inline(item)))
            for sub in subitens:
                conteudo += ('<br/>&nbsp;&nbsp;&nbsp;&nbsp;'
                             '<font color="#64748b">– %s</font>'
                             % _inline(sub))
            textos.append(Paragraph(conteudo, estilos["item"]))
        # Grade de duas colunas só para itens curtos, como na tela; itens
        # longos ficam em caixas de largura inteira para não apertar.
        tamanhos = [len(item) + sum(len(s) for s in subs)
                    for item, subs in itens]
        duas_colunas = (len(itens) >= 2 and max(tamanhos) <= 170
                        and sum(tamanhos) / len(tamanhos) <= 110)
        colunas = 2 if duas_colunas else 1
        largura_caixa = (largura_util - (colunas - 1) * 8) / colunas
        linhas_caixa = [textos[i:i + colunas]
                        for i in range(0, len(textos), colunas)]
        tabela = Table(linhas_caixa,
                       colWidths=[largura_caixa] * colunas, hAlign="LEFT")
        estilo_caixas = [
            ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor(_CAIXA_FUNDO)),
            ("BOX", (0, 0), (-1, -1), 0.6, colors.HexColor(_CAIXA_BORDA)),
            ("INNERGRID", (0, 0), (-1, -1), 0.6,
             colors.HexColor(_CAIXA_BORDA)),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("TOPPADDING", (0, 0), (-1, -1), 8),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
            ("LEFTPADDING", (0, 0), (-1, -1), 11),
            ("RIGHTPADDING", (0, 0), (-1, -1), 11),
            ("ROUNDEDCORNERS", [6, 6, 6, 6]),
        ]
        if colunas == 2 and len(textos) % 2 == 1:
            estilo_caixas.append(
                ("SPAN", (0, -1), (1, -1)))
        tabela.setStyle(TableStyle(estilo_caixas))
        return tabela

    def tabela_markdown(cabecalho_tab, corpo_tab):
        n_col = max([len(cabecalho_tab)] + [len(l) for l in corpo_tab])
        dados = [[Paragraph(_inline(c), estilos["celula_cab"])
                  for c in cabecalho_tab + [""] * (n_col - len(cabecalho_tab))]]
        for linha_tab in corpo_tab:
            dados.append([Paragraph(_inline(c), estilos["celula"])
                          for c in linha_tab + [""] * (n_col - len(linha_tab))])
        tabela = Table(dados, colWidths=[largura_util / n_col] * n_col,
                       repeatRows=1)
        tabela.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(_AZUL_ESCURO)),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1),
             [colors.white, colors.HexColor("#f3f6fa")]),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor(_CINZA_BORDA)),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ("LEFTPADDING", (0, 0), (-1, -1), 7),
            ("RIGHTPADDING", (0, 0), (-1, -1), 7),
        ]))
        return tabela

    conteudo = 0
    for bloco in _blocos(texto):
        tipo = bloco[0]
        if tipo == "secao":
            fluxo.append(Spacer(1, 0.5 * cm))
            fluxo.append(faixa_secao(bloco[1], bloco[2]))
            fluxo.append(Spacer(1, 0.32 * cm))
            conteudo += 1
        elif tipo == "paragrafo":
            conteudo_par = _inline(bloco[1])
            if conteudo_par:
                fluxo.append(Paragraph(conteudo_par, estilos["corpo"]))
                conteudo += 1
        elif tipo == "lista":
            fluxo.append(caixas_lista(bloco[1], bloco[2]))
            fluxo.append(Spacer(1, 0.3 * cm))
            conteudo += 1
        elif tipo == "tabela":
            fluxo.append(tabela_markdown(bloco[1], bloco[2]))
            fluxo.append(Spacer(1, 0.35 * cm))
            conteudo += 1
        elif tipo == "citacao":
            citacao = Table(
                [["", Paragraph(_inline(bloco[1]), estilos["citacao"])]],
                colWidths=[0.14 * cm, largura_util - 0.14 * cm])
            citacao.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (0, 0), colors.HexColor(_AZUL)),
                ("BACKGROUND", (1, 0), (1, 0),
                 colors.HexColor(_CAIXA_FUNDO)),
                ("TOPPADDING", (0, 0), (-1, -1), 8),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
                ("LEFTPADDING", (1, 0), (1, 0), 12),
                ("RIGHTPADDING", (1, 0), (1, 0), 12),
            ]))
            fluxo.append(citacao)
            fluxo.append(Spacer(1, 0.3 * cm))
            conteudo += 1
        elif tipo == "codigo":
            codigo = Table(
                [[Preformatted(html.escape(bloco[1]), estilos["codigo"])]],
                colWidths=[largura_util])
            codigo.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, -1),
                 colors.HexColor(_CAIXA_FUNDO)),
                ("BOX", (0, 0), (-1, -1), 0.6,
                 colors.HexColor(_CAIXA_BORDA)),
                ("TOPPADDING", (0, 0), (-1, -1), 8),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
                ("LEFTPADDING", (0, 0), (-1, -1), 11),
                ("RIGHTPADDING", (0, 0), (-1, -1), 11),
            ]))
            fluxo.append(codigo)
            fluxo.append(Spacer(1, 0.3 * cm))
            conteudo += 1
        elif tipo == "separador":
            fluxo.append(HRFlowable(
                width="100%", thickness=0.7,
                color=colors.HexColor(_CINZA_BORDA),
                spaceBefore=4, spaceAfter=10))

    if not conteudo:  # texto sem conteúdo aproveitável
        return b""

    def rodape(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 8.5)
        canvas.setFillColor(colors.HexColor("#6b7280"))
        canvas.drawString(1.6 * cm, 1.15 * cm, "Marketylics")
        canvas.drawRightString(A4[0] - 1.6 * cm, 1.15 * cm,
                               "página %d" % doc.page)
        canvas.setStrokeColor(colors.HexColor(_CINZA_BORDA))
        canvas.line(1.6 * cm, 1.45 * cm, A4[0] - 1.6 * cm, 1.45 * cm)
        canvas.restoreState()

    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer, pagesize=A4,
        leftMargin=1.6 * cm, rightMargin=1.6 * cm,
        topMargin=1.5 * cm, bottomMargin=1.9 * cm,
        title=titulo, author="Marketylics")
    doc.build(fluxo, onFirstPage=rodape, onLaterPages=rodape)
    return buffer.getvalue()
