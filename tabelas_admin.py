"""Padrão visual único das tabelas da Administração.

O mesmo desenho da tabela por usuário da aba Uso da plataforma:
cabeçalho escuro (#16283f, texto branco, peso 700), células com
padding 8px 12px, linha horizontal #d9dee7 entre as linhas e
moldura externa #e6eaf0 com cantos arredondados.

Módulo puro (sem Streamlit) para poder ser testado isolado. O
``st.dataframe`` desenha o cabeçalho em canvas e não aceita esse
estilo, então as tabelas da Administração são HTML gerado aqui.
"""

import html

ESTILO_TH = (
    "text-align:left;padding:11px 12px;"
    "background:#16283f;color:#ffffff;font-weight:700;"
    "white-space:nowrap"
)
ESTILO_TD = (
    "padding:8px 12px;white-space:nowrap;color:#1f2937;"
    "border-bottom:1px solid #d9dee7"
)


def _texto_celula(valor):
    """Texto da célula; vazio/None/NaN vira —, nunca célula em branco."""
    if valor is None:
        return "—"
    # NaN (float ou numpy) é o único valor diferente de si mesmo.
    if isinstance(valor, float) and valor != valor:
        return "—"
    texto = str(valor)
    return texto if texto.strip() else "—"


def tabela_html(colunas, linhas, altura_max=None, quebrar_texto=False):
    """HTML da tabela no padrão da Administração.

    ``colunas`` é a lista de títulos e ``linhas`` uma lista de
    sequências de valores na mesma ordem. Todos os valores são
    escapados. ``altura_max`` (px) liga a rolagem vertical própria
    com o cabeçalho fixo, igual à tabela por usuário.
    ``quebrar_texto`` deixa células de texto longo quebrarem de
    linha (Uso e custos) em vez de rolarem na horizontal.
    """
    estilo_th = ESTILO_TH + (";position:sticky;top:0" if altura_max else "")
    estilo_td = ESTILO_TD
    if quebrar_texto:
        estilo_td = estilo_td.replace(
            "white-space:nowrap", "white-space:normal;overflow-wrap:anywhere"
        )
    cabecalho = "".join(
        f'<th style="{estilo_th}">{html.escape(str(coluna))}</th>'
        for coluna in colunas
    )
    corpo = []
    for linha in linhas:
        celulas = "".join(
            f'<td style="{estilo_td}">'
            f"{html.escape(_texto_celula(valor))}</td>"
            for valor in linha
        )
        corpo.append(f"<tr>{celulas}</tr>")
    altura = f"max-height:{int(altura_max)}px;" if altura_max else ""
    return (
        f'<div style="overflow:auto;{altura}border:1px solid #e6eaf0;'
        'border-radius:8px">'
        '<table style="width:100%;border-collapse:collapse;'
        'font-size:14px">'
        f"<thead><tr>{cabecalho}</tr></thead>"
        f"<tbody>{''.join(corpo)}</tbody>"
        "</table></div>"
    )


def colunas_e_linhas(registros):
    """(colunas, linhas) a partir de uma lista de dicts.

    As colunas são a união das chaves, na ordem em que aparecem;
    chave ausente numa linha vira célula vazia (— na exibição).
    """
    colunas = []
    for registro in registros or []:
        for chave in registro:
            if chave not in colunas:
                colunas.append(chave)
    linhas = [
        [registro.get(coluna) for coluna in colunas]
        for registro in registros or []
    ]
    return colunas, linhas
