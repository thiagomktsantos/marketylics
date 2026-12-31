"""Padrão visual único das tabelas da Administração.

O mesmo desenho refinado da tabela de Usuários refeita (PR #100),
que o Thiago aprovou e mandou aplicar às outras tabelas da seção:
cabeçalho escuro (#16283f, texto branco, peso 700, fonte 14px) com
divisória branca sutil entre as colunas e títulos quebrando em
duas linhas nas tabelas largas (nunca espremidos/cortados), linhas com fonte 12px,
dados centrados verticalmente, altura justa, linha horizontal
#d9dee7 entre as linhas, divisória vertical contínua #e6eaf0
entre as colunas (sem divisória na última coluna nem borda
inferior na última linha: a moldura externa #e6eaf0, com cantos
arredondados, já fecha a tabela).
A tabela vai com margin:0 — sem isso a margem padrão do
Streamlit deixa uma faixa vazia embaixo da última linha,
dentro da moldura (captura do Thiago, 2026-12-31).

Módulo puro (sem Streamlit) para poder ser testado isolado. O
``st.dataframe`` desenha o cabeçalho em canvas e não aceita esse
estilo, então as tabelas da Administração são HTML gerado aqui.
"""

import html

# Divisória branca sutil entre as colunas do cabeçalho escuro;
# sem ela o cabeçalho vira um bloco contínuo e as colunas somem.
DIVISORIA_TH = "border-right:1px solid rgba(255,255,255,0.28)"
_ESTILO_TH_BASE = (
    "text-align:left;padding:11px 12px;"
    "background:#16283f;color:#ffffff;font-weight:700;"
    "font-size:14px;line-height:1.25;vertical-align:middle;"
    "white-space:normal;overflow-wrap:break-word"
)
ESTILO_TH = _ESTILO_TH_BASE + ";" + DIVISORIA_TH
# Última coluna não leva divisória: a moldura externa já fecha a tabela.
ESTILO_TH_ULTIMA = _ESTILO_TH_BASE
# Célula no padrão da tabela de Usuários: fonte 12px (a da tabela),
# dado centrado verticalmente, altura justa e divisória vertical
# contínua #e6eaf0 de cima a baixo da célula. O padding vertical
# é maior que os 2px da tabela de Usuários porque lá quem dá a
# altura da linha são os controles de 28px; aqui é só texto.
_ESTILO_TD_BASE = (
    "padding:5px 8px;white-space:nowrap;color:#1f2937;"
    "font-size:12px;line-height:1.4;vertical-align:middle;"
    "border-bottom:1px solid #d9dee7"
)
ESTILO_TD = _ESTILO_TD_BASE + ";border-right:1px solid #e6eaf0"
# Última coluna sem divisória vertical, igual ao cabeçalho.
ESTILO_TD_ULTIMA = _ESTILO_TD_BASE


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
    fixo = ";position:sticky;top:0" if altura_max else ""
    estilo_th = ESTILO_TH + fixo
    estilo_th_ultima = ESTILO_TH_ULTIMA + fixo
    estilo_td = ESTILO_TD
    estilo_td_ultima = ESTILO_TD_ULTIMA
    if quebrar_texto:
        estilo_td = estilo_td.replace(
            "white-space:nowrap", "white-space:normal;overflow-wrap:anywhere"
        )
        estilo_td_ultima = estilo_td_ultima.replace(
            "white-space:nowrap", "white-space:normal;overflow-wrap:anywhere"
        )
    cabecalho = "".join(
        f'<th style="'
        f'{estilo_th_ultima if indice == len(colunas) - 1 else estilo_th}'
        f'">{html.escape(str(coluna))}</th>'
        for indice, coluna in enumerate(colunas)
    )
    linhas = list(linhas or [])
    corpo = []
    for indice_linha, linha in enumerate(linhas):
        # Última linha sem borda inferior: a moldura já fecha,
        # igual à tabela de Usuários (tbody tr:last-child).
        sem_borda_inferior = (
            ";border-bottom:none"
            if indice_linha == len(linhas) - 1
            else ""
        )
        celulas = "".join(
            f'<td style="'
            f"{estilo_td_ultima if indice == len(linha) - 1 else estilo_td}"
            f'{sem_borda_inferior}">'
            f"{html.escape(_texto_celula(valor))}</td>"
            for indice, valor in enumerate(linha)
        )
        # Zebra leve: linha par com fundo gelo para o olho seguir
        # a linha inteira nas tabelas largas, sem pesar.
        fundo = ' style="background:#f6f9fc"' if indice_linha % 2 else ""
        corpo.append(f"<tr{fundo}>{celulas}</tr>")
    altura = f"max-height:{int(altura_max)}px;" if altura_max else ""
    return (
        f'<div style="overflow:auto;{altura}border:1px solid #e6eaf0;'
        'border-radius:12px;'
        'box-shadow:0 2px 8px rgba(14,42,71,0.05)">'
        '<table style="width:100%;border-collapse:collapse;margin:0;'
        'font-size:12px;color:#1f2937;'
        'font-variant-numeric:tabular-nums">'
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
