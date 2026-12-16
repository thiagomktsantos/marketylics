"""Geração do relatório em PDF do Marketylics a partir do texto da análise.

O texto de entrada é o mesmo markdown que hoje é baixado como .txt nas telas
de análise. Este módulo só cuida da apresentação: capa, hierarquia de
títulos, listas, tabelas simples e paginação.

Uso:
    pdf_bytes = gerar_pdf_relatorio("Análise de concorrentes", texto_md,
                                    subtitulo="Meta Ads")

Retorna b"" se o texto estiver vazio ou se o reportlab não estiver
instalado, para o chamador poder cair para o download .txt sem quebrar a
tela. Qualquer outra falha de geração também resulta em b"".
"""

import html
import re
from datetime import date
from io import BytesIO

__all__ = ["gerar_pdf_relatorio"]

# Paleta alinhada à identidade já usada nos cards do app.
_AZUL_ESCURO = "#123252"
_AZUL = "#1d6fb8"
_CINZA_TEXTO = "#374151"
_CINZA_CLARO = "#e5e7eb"
_VERDE = "#145a3b"


def _limpar_texto(texto):
    """Remove HTML embutido e caracteres que a fonte padrão não imprime."""
    texto = str(texto or "")
    # Quebras de linha do HTML viram quebra de linha de verdade.
    texto = re.sub(r"<\s*br\s*/?>", "\n", texto, flags=re.IGNORECASE)
    texto = re.sub(r"</\s*(p|div|li|tr|h[1-6])\s*>", "\n", texto, flags=re.IGNORECASE)
    texto = re.sub(r"<[^>]+>", "", texto)
    texto = html.unescape(texto)
    # Helvetica (fonte padrão do reportlab) cobre latin-1; o que estiver fora
    # (emojis, símbolos) é descartado em vez de virar quadrado ou quebrar.
    texto = texto.encode("latin-1", "ignore").decode("latin-1")
    # Espaços não-quebráveis e tabs atrapalham a quebra de linha.
    texto = texto.replace("\xa0", " ").replace("\t", "    ")
    return texto


def _inline(texto):
    """Converte marcação inline de markdown para o mini-HTML do reportlab."""
    texto = html.escape(texto, quote=False)
    # Links [rótulo](url) -> só o rótulo, com a URL ao lado quando diferente.
    def _link(m):
        rotulo, url = m.group(1).strip(), m.group(2).strip()
        if url and url != rotulo:
            return "%s (%s)" % (rotulo, url)
        return rotulo
    texto = re.sub(r"\[([^\]]*)\]\(([^)]*)\)", _link, texto)
    texto = re.sub(r"`([^`]+)`", r"\1", texto)
    texto = re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", texto)
    texto = re.sub(r"__([^_]+)__", r"<b>\1</b>", texto)
    texto = re.sub(r"(?<!\*)\*([^*\n]+)\*(?!\*)", r"<i>\1</i>", texto)
    texto = re.sub(r"(?<!_)_([^_\n]+)_(?!_)", r"<i>\1</i>", texto)
    return texto.strip()


def _eh_linha_tabela(linha):
    return linha.strip().startswith("|") and linha.strip().endswith("|")


def _eh_separador_tabela(linha):
    return bool(re.match(r"^\s*\|?[\s:|-]+\|?\s*$", linha)) and "-" in linha


def _celulas(linha):
    return [c.strip() for c in linha.strip().strip("|").split("|")]


def gerar_pdf_relatorio(titulo, texto, subtitulo=None):
    """Gera o PDF do relatório e retorna os bytes (b"" em caso de falha)."""
    texto_limpo = _limpar_texto(texto)
    if not texto_limpo.strip():
        return b""
    try:
        return _gerar(titulo, texto_limpo, subtitulo)
    except Exception:
        # Nunca derrubar a tela por causa do PDF: o chamador usa o .txt.
        return b""


def _gerar(titulo, texto, subtitulo):
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_LEFT
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import cm
    from reportlab.platypus import (
        HRFlowable,
        ListFlowable,
        ListItem,
        PageBreak,
        Paragraph,
        SimpleDocTemplate,
        Spacer,
        Table,
        TableStyle,
    )

    titulo = _limpar_texto(titulo).strip() or "Relatório de análise"
    subtitulo = _limpar_texto(subtitulo).strip() if subtitulo else ""

    estilos = {
        "marca": ParagraphStyle(
            "marca", fontName="Helvetica-Bold", fontSize=13, leading=16,
            textColor=colors.HexColor(_AZUL_ESCURO)),
        "capa_titulo": ParagraphStyle(
            "capa_titulo", fontName="Helvetica-Bold", fontSize=26, leading=32,
            textColor=colors.HexColor(_AZUL_ESCURO), spaceAfter=12),
        "capa_sub": ParagraphStyle(
            "capa_sub", fontName="Helvetica", fontSize=14, leading=19,
            textColor=colors.HexColor(_AZUL), spaceAfter=8),
        "capa_data": ParagraphStyle(
            "capa_data", fontName="Helvetica", fontSize=11, leading=15,
            textColor=colors.HexColor(_CINZA_TEXTO)),
        "h1": ParagraphStyle(
            "h1", fontName="Helvetica-Bold", fontSize=17, leading=22,
            textColor=colors.HexColor(_AZUL_ESCURO),
            spaceBefore=18, spaceAfter=8, keepWithNext=1),
        "h2": ParagraphStyle(
            "h2", fontName="Helvetica-Bold", fontSize=14, leading=18,
            textColor=colors.HexColor(_AZUL_ESCURO),
            spaceBefore=14, spaceAfter=6, keepWithNext=1),
        "h3": ParagraphStyle(
            "h3", fontName="Helvetica-Bold", fontSize=12, leading=16,
            textColor=colors.HexColor(_VERDE),
            spaceBefore=10, spaceAfter=4, keepWithNext=1),
        "corpo": ParagraphStyle(
            "corpo", fontName="Helvetica", fontSize=10.5, leading=15.5,
            textColor=colors.HexColor(_CINZA_TEXTO), alignment=TA_LEFT,
            spaceAfter=6),
        "item": ParagraphStyle(
            "item", fontName="Helvetica", fontSize=10.5, leading=15,
            textColor=colors.HexColor(_CINZA_TEXTO), spaceAfter=3),
        "celula": ParagraphStyle(
            "celula", fontName="Helvetica", fontSize=9.5, leading=13,
            textColor=colors.HexColor(_CINZA_TEXTO)),
        "celula_cab": ParagraphStyle(
            "celula_cab", fontName="Helvetica-Bold", fontSize=9.5, leading=13,
            textColor=colors.white),
    }

    fluxo = []

    # ---- Capa ----
    fluxo.append(Spacer(1, 3.2 * cm))
    fluxo.append(Paragraph("Marketylics", estilos["marca"]))
    fluxo.append(HRFlowable(width="100%", thickness=2.5,
                            color=colors.HexColor(_AZUL),
                            spaceBefore=6, spaceAfter=22))
    fluxo.append(Paragraph(_inline(titulo), estilos["capa_titulo"]))
    if subtitulo:
        fluxo.append(Paragraph(_inline(subtitulo), estilos["capa_sub"]))
    fluxo.append(Spacer(1, 0.6 * cm))
    fluxo.append(Paragraph(
        "Relatório gerado em %s" % date.today().strftime("%d/%m/%Y"),
        estilos["capa_data"]))
    fluxo.append(PageBreak())

    # ---- Corpo: markdown -> fluxo ----
    linhas = texto.splitlines()
    i = 0
    paragrafo = []

    def fechar_paragrafo():
        if paragrafo:
            conteudo = _inline(" ".join(paragrafo))
            if conteudo:
                fluxo.append(Paragraph(conteudo, estilos["corpo"]))
            paragrafo.clear()

    while i < len(linhas):
        linha = linhas[i].rstrip()
        despida = linha.strip()

        if not despida:
            fechar_paragrafo()
            i += 1
            continue

        # Tabela markdown simples (cabeçalho + separador + linhas).
        if (_eh_linha_tabela(linha) and i + 1 < len(linhas)
                and _eh_separador_tabela(linhas[i + 1])):
            fechar_paragrafo()
            cabecalho = _celulas(linha)
            corpo_tabela = []
            i += 2
            while i < len(linhas) and _eh_linha_tabela(linhas[i]):
                corpo_tabela.append(_celulas(linhas[i]))
                i += 1
            n_col = max([len(cabecalho)] + [len(l) for l in corpo_tabela])
            dados = [[Paragraph(_inline(c), estilos["celula_cab"])
                      for c in cabecalho + [""] * (n_col - len(cabecalho))]]
            for linha_tab in corpo_tabela:
                dados.append([Paragraph(_inline(c), estilos["celula"])
                              for c in linha_tab + [""] * (n_col - len(linha_tab))])
            largura = (A4[0] - 4 * cm) / n_col
            tabela = Table(dados, colWidths=[largura] * n_col, repeatRows=1)
            tabela.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(_AZUL_ESCURO)),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1),
                 [colors.white, colors.HexColor("#f3f6fa")]),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor(_CINZA_CLARO)),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ("LEFTPADDING", (0, 0), (-1, -1), 7),
                ("RIGHTPADDING", (0, 0), (-1, -1), 7),
            ]))
            fluxo.append(tabela)
            fluxo.append(Spacer(1, 0.35 * cm))
            continue

        m = re.match(r"^(#{1,6})\s+(.*)$", despida)
        if m:
            fechar_paragrafo()
            nivel = min(len(m.group(1)), 3)
            fluxo.append(Paragraph(_inline(m.group(2)),
                                   estilos["h%d" % nivel]))
            i += 1
            continue

        if re.match(r"^(-{3,}|\*{3,}|_{3,})$", despida):
            fechar_paragrafo()
            fluxo.append(HRFlowable(width="100%", thickness=0.7,
                                    color=colors.HexColor(_CINZA_CLARO),
                                    spaceBefore=6, spaceAfter=10))
            i += 1
            continue

        # Listas: agrupa itens consecutivos do mesmo tipo.
        m_item = re.match(r"^[-*+]\s+(.*)$", despida)
        m_num = re.match(r"^\d+[.)]\s+(.*)$", despida)
        if m_item or m_num:
            fechar_paragrafo()
            numerada = bool(m_num)
            itens = []
            while i < len(linhas):
                atual = linhas[i].strip()
                mm = (re.match(r"^\d+[.)]\s+(.*)$", atual) if numerada
                      else re.match(r"^[-*+]\s+(.*)$", atual))
                if not mm:
                    break
                itens.append(ListItem(
                    Paragraph(_inline(mm.group(1)), estilos["item"]),
                    leftIndent=14))
                i += 1
            fluxo.append(ListFlowable(
                itens, bulletType="1" if numerada else "bullet",
                start="1" if numerada else None,
                leftIndent=16, bulletFontSize=10))
            fluxo.append(Spacer(1, 0.2 * cm))
            continue

        # Citação vira parágrafo comum, sem o marcador.
        if despida.startswith(">"):
            despida = despida.lstrip(">").strip()

        paragrafo.append(despida)
        i += 1

    fechar_paragrafo()

    if len(fluxo) <= 7:  # só a capa: texto sem conteúdo aproveitável
        return b""

    def rodape(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 8.5)
        canvas.setFillColor(colors.HexColor("#6b7280"))
        canvas.drawString(2 * cm, 1.3 * cm, "Marketylics")
        canvas.drawRightString(A4[0] - 2 * cm, 1.3 * cm,
                               "página %d" % doc.page)
        canvas.setStrokeColor(colors.HexColor(_CINZA_CLARO))
        canvas.line(2 * cm, 1.6 * cm, A4[0] - 2 * cm, 1.6 * cm)
        canvas.restoreState()

    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer, pagesize=A4,
        leftMargin=2 * cm, rightMargin=2 * cm,
        topMargin=1.8 * cm, bottomMargin=2 * cm,
        title=titulo, author="Marketylics")
    doc.build(fluxo, onFirstPage=rodape, onLaterPages=rodape)
    return buffer.getvalue()
