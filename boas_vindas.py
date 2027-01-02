"""Modal de boas-vindas por etapa: regras puras, testáveis isoladas.

A cada login, o modal mostra a etapa pendente atual (solução do
Thiago, 2026-12-31):

- 01 sem dados da empresa: preencher os dados da empresa;
- 02 sem dados dos concorrentes: quase lá, preencher o concorrente;
- 03 sem coletas: hora de coletar os dados;
- 04 sem análises: hora de saber como está com os concorrentes.

Quem completou tudo não vê. A etapa pendente aparece a cada login
até ser concluída (decisão do Thiago, 2027-01-01): fechar no X, em
"Ver depois" ou pelo botão principal só fecha naquela sessão, sem
gravar dispensa da etapa. Dispensas antigas gravadas nos metadados
do usuário são ignoradas.

Visual (pedidos do Thiago, 2026-12-31 e 2027-01-01): modal branco
com as 4 etapas na horizontal (1-Empresa, 2-Concorrência,
3-Coleta, 4-Análise), para deixar claro que é fácil — atual
destacada com o texto dela, concluídas com ✓ e pendentes apagadas.
Sem contagem "Etapa 0X de 04": a faixa abaixo do topo explica que
em poucos passos dá para obter as análises, e o X de fechar é
preto dentro de um círculo branco, em destaque.

Coleta/análise feita = atividade concluída (mesmos tipos e status do
funil de uso). Sem leitura das atividades (``None``), as etapas 03/04
não são cobradas — nunca afirmar pendência sem prova.
"""

# Faixa gelo abaixo do topo do modal (sem contagem de etapas).
TEXTO_POUCOS_PASSOS = (
    "Em poucos passos você cadastra, coleta e já obtém as suas "
    "análises competitivas."
)

ETAPAS = (
    {
        "numero": 1,
        "rotulo": "01",
        "nome": "Empresa",
        "titulo": "Bem-vindo ao Marketylics",
        "chamada": "Primeiro, preencha os dados da sua empresa.",
        "descricao": (
            "Ela é a referência de todas as coletas e análises "
            "competitivas."
        ),
        "pagina": "home",
        "botao": "Preencher dados da empresa",
    },
    {
        "numero": 2,
        "rotulo": "02",
        "nome": "Concorrência",
        "titulo": "Quase lá",
        "chamada": "Agora preencha os dados do concorrente.",
        "descricao": (
            "Cadastre ao menos um concorrente para coletar e comparar "
            "com a sua empresa."
        ),
        "pagina": "cad",
        "botao": "Cadastrar concorrente",
    },
    {
        "numero": 3,
        "rotulo": "03",
        "nome": "Coleta",
        "titulo": "Hora de coletar os dados",
        "chamada": "Colete redes sociais, sites, Meta Ads ou Google Ads.",
        "descricao": (
            "As coletas juntam perfis, publicações, telas e anúncios "
            "públicos em um só lugar."
        ),
        "pagina": "redes",
        "botao": "Coletar dados",
    },
    {
        "numero": 4,
        "rotulo": "04",
        "nome": "Análise",
        "titulo": "Hora de saber como você está",
        "chamada": "Gere sua primeira análise competitiva com IA.",
        "descricao": (
            "Compare sua empresa com os concorrentes e veja onde "
            "você pode vencer."
        ),
        "pagina": "geral",
        "botao": "Gerar análise",
    },
)

# Mesmos tipos/status do funil de uso (funil_uso.py).
TIPOS_COLETA = (
    "coleta_redes",
    "coleta_ads",
    "coleta_ads_google",
    "coleta_seo",
)
TIPO_ANALISE = "analise_ia"
STATUS_CONCLUIDOS = ("concluido", "concluido_com_erro")


def empresa_cadastrada(dados) -> bool:
    empresa = (dados or {}).get("minha_empresa") or {}
    return bool(str(empresa.get("nome") or "").strip())


def tem_concorrente(dados) -> bool:
    concorrentes = (dados or {}).get("concorrentes") or []
    return any(
        isinstance(c, dict) and str(c.get("nome") or "").strip()
        for c in concorrentes
    )


def _fez(atividades, tipos) -> bool:
    return any(
        isinstance(a, dict)
        and str(a.get("tipo") or "") in tipos
        and str(a.get("status") or "") in STATUS_CONCLUIDOS
        for a in (atividades or [])
    )


def fez_coleta(atividades) -> bool:
    return _fez(atividades, TIPOS_COLETA)


def fez_analise(atividades) -> bool:
    return _fez(atividades, (TIPO_ANALISE,))


def etapa_pendente(dados, atividades):
    """Etapa atual pendente (dict de ETAPAS) ou None se completou tudo.

    ``atividades=None`` = leitura indisponível: 03/04 não são cobradas.
    """
    if not empresa_cadastrada(dados):
        return ETAPAS[0]
    if not tem_concorrente(dados):
        return ETAPAS[1]
    if atividades is None:
        return None
    if not fez_coleta(atividades):
        return ETAPAS[2]
    if not fez_analise(atividades):
        return ETAPAS[3]
    return None


def deve_mostrar(dados, atividades) -> bool:
    """Sempre mostrar a etapa pendente até ela ser concluída.

    Fechar o modal só vale para a sessão atual (flag no app.py);
    nenhuma dispensa é gravada, então no próximo login a mesma
    etapa pendente volta a aparecer.
    """
    return etapa_pendente(dados, atividades) is not None


def comeco_completo(dados) -> bool:
    return empresa_cadastrada(dados) and tem_concorrente(dados)


def html_passos(numero_atual) -> str:
    """Contagem das 4 etapas na horizontal + texto da etapa atual.

    1-Empresa, 2-Concorrência, 3-Coleta, 4-Análise lado a lado,
    ligados por uma linha: atual destacada (círculo em degradê),
    concluídas com ✓ verde e pendentes apagadas (cinza). Abaixo, a
    caixa gelo com a chamada/descrição só da etapa atual. Só visual:
    a lógica de etapa não muda.
    """
    itens = []
    for indice, passo in enumerate(ETAPAS):
        feito = passo["numero"] < numero_atual
        atual = passo["numero"] == numero_atual
        if feito:
            circulo = (
                "background:#00c853;border:2px solid #00c853;"
                "color:#fff;"
            )
            marca = "✓"
            cor_nome = "#1a2e4a"
            opacidade = ""
        elif atual:
            circulo = (
                "background:linear-gradient(135deg,#2563eb,#16a34a);"
                "border:2px solid transparent;color:#fff;"
            )
            marca = str(passo["numero"])
            cor_nome = "#1a2e4a"
            opacidade = ""
        else:
            circulo = (
                "background:#ffffff;border:2px solid #cbd5e1;"
                "color:#94a3b8;"
            )
            marca = str(passo["numero"])
            cor_nome = "#94a3b8"
            opacidade = "opacity:0.65;"
        if indice:
            cor_linha = "#00c853" if feito or atual else "#dbe7f3"
            itens.append(
                '<div style="flex:1;height:2px;margin-top:19px;'
                f'background:{cor_linha};border-radius:2px;"></div>'
            )
        itens.append(
            '<div style="display:flex;flex-direction:column;'
            'align-items:center;gap:6px;width:76px;flex-shrink:0;'
            f'text-align:center;{opacidade}">'
            '<div style="width:38px;height:38px;border-radius:50%;'
            f'{circulo}display:flex;align-items:center;'
            'justify-content:center;font-size:15px;'
            f'font-weight:800;">{marca}</div>'
            f'<div style="font-size:12px;font-weight:800;'
            f'color:{cor_nome};">{passo["nome"]}</div>'
            '</div>'
        )
    etapa = ETAPAS[numero_atual - 1]
    detalhe = (
        '<div style="background:#eef4fb;border:1px solid #dbe7f3;'
        'border-radius:12px;padding:14px 16px;margin-top:18px;'
        'text-align:left;">'
        f'<div style="font-size:15px;font-weight:800;'
        f'color:#1a2e4a;margin-bottom:4px;">{etapa["chamada"]}</div>'
        f'<div style="font-size:13px;color:#475569;'
        f'line-height:1.55;">{etapa["descricao"]}</div>'
        '</div>'
    )
    return (
        '<div style="display:flex;align-items:flex-start;">'
        + "".join(itens)
        + '</div>'
        + detalhe
    )
