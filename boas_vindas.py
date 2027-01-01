"""Modal de boas-vindas por etapa: regras puras, testáveis isoladas.

A cada login, o modal mostra a etapa pendente atual (solução do
Thiago, 2026-12-31):

- 01 sem dados da empresa: preencher os dados da empresa;
- 02 sem dados dos concorrentes: quase lá, preencher o concorrente;
- 03 sem coletas: hora de coletar os dados;
- 04 sem análises: hora de saber como está com os concorrentes.

Quem completou tudo não vê. Dispensar não volta a incomodar naquela
etapa, mas a próxima etapa pendente aparece no próximo login. As
dispensas ficam nos metadados do usuário no Supabase Auth
(``user_metadata.boas_vindas_etapas_vistas``, lista de números) — sem
SQL novo. A dispensa antiga (``boas_vindas_visto``, do modal único de
3 passos) conta como etapas 01 e 02 dispensadas.

Visual (pedido do Thiago, 2026-12-31): modal branco mostrando já
as 4 etapas, para deixar claro que é fácil — atual destacada,
concluídas com ✓ e pendentes apagadas.

Coleta/análise feita = atividade concluída (mesmos tipos e status do
funil de uso). Sem leitura das atividades (``None``), as etapas 03/04
não são cobradas — nunca afirmar pendência sem prova.
"""

CHAVE_DISPENSA = "boas_vindas_visto"
CHAVE_DISPENSAS_ETAPAS = "boas_vindas_etapas_vistas"

ETAPAS = (
    {
        "numero": 1,
        "rotulo": "01",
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


def etapas_dispensadas(user_metadata) -> set:
    metadata = user_metadata or {}
    vistas = set()
    for valor in metadata.get(CHAVE_DISPENSAS_ETAPAS) or []:
        try:
            vistas.add(int(valor))
        except (TypeError, ValueError):
            continue
    if metadata.get(CHAVE_DISPENSA):
        # Modal antigo (único, 3 passos) cobria empresa e concorrentes.
        vistas.update((1, 2))
    return vistas


def deve_mostrar(user_metadata, dados, atividades) -> bool:
    etapa = etapa_pendente(dados, atividades)
    if etapa is None:
        return False
    return etapa["numero"] not in etapas_dispensadas(user_metadata)


def comeco_completo(dados) -> bool:
    return empresa_cadastrada(dados) and tem_concorrente(dados)


def html_passos(numero_atual) -> str:
    """As 4 etapas de uma vez, para o modal branco.

    Atual destacada (fundo azul gelo, círculo em degradê), concluídas
    com ✓ verde e pendentes apagadas (cinza). Só visual: a lógica de
    etapa/dispensa não muda.
    """
    partes = []
    for passo in ETAPAS:
        feito = passo["numero"] < numero_atual
        atual = passo["numero"] == numero_atual
        if feito:
            circulo = (
                "background:#00c853;border:2px solid #00c853;"
                "color:#fff;"
            )
            marca = "✓"
            caixa = "background:transparent;border:1px solid transparent;"
            cor_chamada = "#1a2e4a"
            cor_descricao = "#64748b"
            opacidade = ""
        elif atual:
            circulo = (
                "background:linear-gradient(135deg,#0b7bd4,#00c853);"
                "border:2px solid transparent;color:#fff;"
            )
            marca = passo["rotulo"]
            caixa = "background:#eef6ff;border:1px solid #bfdbfe;"
            cor_chamada = "#1a2e4a"
            cor_descricao = "#475569"
            opacidade = ""
        else:
            circulo = (
                "background:#ffffff;border:2px solid #cbd5e1;"
                "color:#94a3b8;"
            )
            marca = passo["rotulo"]
            caixa = "background:transparent;border:1px solid transparent;"
            cor_chamada = "#94a3b8"
            cor_descricao = "#94a3b8"
            opacidade = "opacity:0.65;"
        partes.append(
            '<div style="display:flex;gap:14px;align-items:flex-start;'
            'text-align:left;margin-bottom:10px;padding:10px 12px;'
            f'border-radius:12px;{caixa}{opacidade}">'
            '<div style="flex-shrink:0;width:40px;height:40px;'
            f'border-radius:50%;{circulo}display:flex;'
            'align-items:center;justify-content:center;'
            f'font-size:14px;font-weight:800;">{marca}</div>'
            '<div>'
            f'<div style="font-size:15px;font-weight:800;'
            f'color:{cor_chamada};margin-bottom:4px;">'
            f'{passo["chamada"]}</div>'
            f'<div style="font-size:13px;color:{cor_descricao};'
            f'line-height:1.55;">{passo["descricao"]}</div>'
            '</div></div>'
        )
    return "".join(partes)
