"""Modal de boas-vindas do novo usuário: regras puras, testáveis isoladas.

Os 3 passos são os mesmos do site oficial (seção "Como funciona"):
cadastrar empresa e concorrentes, coletar e juntar as informações e
gerar análises competitivas com IA.

O modal aparece só para quem ainda não completou o começo (sem empresa
cadastrada ou sem nenhum concorrente) e não volta depois de dispensado.
A dispensa é persistida nos metadados do usuário no Supabase Auth
(``user_metadata.boas_vindas_visto``), o mesmo caminho já usado para o
nome do usuário — sem SQL novo.
"""

CHAVE_DISPENSA = "boas_vindas_visto"

PASSOS = (
    {
        "numero": "01",
        "titulo": "Cadastre sua empresa e os concorrentes",
        "descricao": (
            "Defina sua empresa como referência e cadastre as empresas "
            "concorrentes que serão coletadas e analisadas."
        ),
    },
    {
        "numero": "02",
        "titulo": "Colete e junte as informações em um só lugar",
        "descricao": (
            "Execute as coletas de redes sociais, sites, Meta Ads e "
            "Google Ads para reunir perfis, publicações, telas e "
            "anúncios públicos no mesmo painel."
        ),
    },
    {
        "numero": "03",
        "titulo": "Gere análises competitivas com IA",
        "descricao": (
            "Compare sua empresa com concorrentes cadastrados e explore "
            "oportunidades com evidências. Quando quiser compartilhar "
            "fora da plataforma, exporte a análise em PDF."
        ),
    },
)


def empresa_cadastrada(dados) -> bool:
    empresa = (dados or {}).get("minha_empresa") or {}
    return bool(str(empresa.get("nome") or "").strip())


def tem_concorrente(dados) -> bool:
    concorrentes = (dados or {}).get("concorrentes") or []
    return any(
        isinstance(c, dict) and str(c.get("nome") or "").strip()
        for c in concorrentes
    )


def comeco_completo(dados) -> bool:
    """Começo completo = empresa cadastrada e ao menos um concorrente."""
    return empresa_cadastrada(dados) and tem_concorrente(dados)


def dispensado(user_metadata) -> bool:
    return bool((user_metadata or {}).get(CHAVE_DISPENSA))


def deve_mostrar(user_metadata, dados) -> bool:
    """Mostra só para quem não dispensou e ainda não completou o começo."""
    if dispensado(user_metadata):
        return False
    return not comeco_completo(dados)


def proximo_passo(dados):
    """(página, rótulo do botão) do próximo passo do começo."""
    if not empresa_cadastrada(dados):
        return "home", "Cadastrar minha empresa"
    if not tem_concorrente(dados):
        return "cad", "Cadastrar concorrentes"
    return "geral", "Ver o Dashboard"


def passo1_concluido(dados) -> bool:
    return comeco_completo(dados)
