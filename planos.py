"""Regras puras dos planos do Marketylics.

Este módulo não importa Streamlit nem Supabase de propósito: são só as
regras de negócio (limites, cotas e decisões) para poderem ser testadas
isoladas. O app.py importa daqui e mantém os nomes antigos
(PLANOS_QUOTA_MIDIAS etc.) como aliases.

Limite ``None`` significa ilimitado em todas as tabelas abaixo.
"""

PLANOS = ("free", "starter", "pro", "agencia")

PLANO_LABELS = {
    "free": "FREE",
    "starter": "STARTER",
    "pro": "PRO",
    "agencia": "BUSINESS",
}

# Enquanto a plataforma estiver em teste, usuário novo entra como "pro"
# para não travar quem está avaliando. No lançamento, trocar o padrão
# para "free" (secret PLANO_PADRAO_NOVOS_USUARIOS no app e a chave
# plano_padrao_novos_usuarios na tabela config_sistema — ver migração
# supabase/migrations/20261216_planos_admin.sql).
PLANO_PADRAO_TESTE = "pro"

QUOTA_MIDIAS = {
    "free": 0,        # não baixa mídia — mantém o link original (pode expirar)
    "starter": 50,    # até 50 anúncios com mídia baixada/armazenada por mês
    "pro": 500,       # até 500 anúncios com mídia baixada/armazenada por mês
    "agencia": None,  # ilimitado
}

QUOTA_CONCORRENTES = {
    "free": 1,
    "starter": 5,
    "pro": 20,
    "agencia": None,  # ilimitado
}

COOLDOWN_SEGUNDOS = {
    "free": 300,    # 5 min entre cliques na mesma ação
    "starter": 120,  # 2 min
    "pro": 30,      # 30 s
    "agencia": 0,   # sem cooldown
}

COTA_MENSAL = {
    "coleta_ads": {"free": 5, "starter": 30, "pro": 150, "agencia": None},
    "coleta_redes": {"free": 5, "starter": 30, "pro": 150, "agencia": None},
    "analise_ia": {"free": 5, "starter": 40, "pro": 200, "agencia": None},
}


def normalizar_plano(plano, padrao=PLANO_PADRAO_TESTE):
    """Devolve um plano válido; qualquer valor estranho cai no padrão."""
    plano = str(plano or "").strip().lower()
    if plano in PLANOS:
        return plano
    padrao = str(padrao or "").strip().lower()
    return padrao if padrao in PLANOS else PLANO_PADRAO_TESTE


def limite_concorrentes(plano):
    return QUOTA_CONCORRENTES[normalizar_plano(plano)]


def pode_adicionar_concorrente(plano, quantidade_atual):
    """(permitido, motivo) para cadastrar um concorrente novo.

    Quem já está acima do limite (ex.: plano rebaixado pelo admin) não
    perde nada: só não consegue adicionar outro até voltar para dentro
    da cota ou fazer upgrade.
    """
    plano = normalizar_plano(plano)
    limite = QUOTA_CONCORRENTES[plano]
    if limite is None:
        return True, ""
    atual = max(0, int(quantidade_atual or 0))
    if atual < limite:
        return True, ""
    return False, (
        f"Seu plano {PLANO_LABELS[plano]} permite até {limite} "
        f"concorrente{'s' if limite != 1 else ''} cadastrado"
        f"{'s' if limite != 1 else ''} e você já tem {atual}. "
        "Remova um concorrente ou faça upgrade do plano para adicionar outro."
    )


def pode_baixar_midia(plano, midias_usadas_no_mes):
    """Decisão da cota de mídias.

    ``midias_usadas_no_mes=None`` significa "a contagem falhou". Nesse
    caso, para plano com limite finito, a decisão é NÃO baixar (fail
    closed): baixar sem saber a cota é o que gera custo de
    armazenamento sem controle. Plano ilimitado não depende da
    contagem e continua liberado.
    """
    plano = normalizar_plano(plano)
    limite = QUOTA_MIDIAS[plano]
    if limite is None:
        return True
    if limite == 0:
        return False
    if midias_usadas_no_mes is None:
        return False
    return int(midias_usadas_no_mes) < limite


def parse_admin_emails(valor):
    """Normaliza o secret ADMIN_EMAILS (string separada por vírgula,
    ponto e vírgula ou quebra de linha, ou lista) para um conjunto de
    e-mails em minúsculas."""
    if not valor:
        return set()
    if isinstance(valor, (list, tuple, set)):
        itens = []
        for item in valor:
            itens.extend(parse_admin_emails(item))
        return set(itens)
    texto = str(valor).replace(";", ",").replace("\n", ",")
    return {
        parte.strip().lower()
        for parte in texto.split(",")
        if parte.strip()
    }


def eh_admin_email(email, admin_emails):
    return bool(email) and str(email).strip().lower() in parse_admin_emails(admin_emails)


def resumo_contagem_planos(perfis):
    """Conta usuários por plano a partir das linhas de perfis_usuario."""
    contagem = {plano: 0 for plano in PLANOS}
    for perfil in perfis or []:
        plano = normalizar_plano((perfil or {}).get("plano"), padrao="free")
        # normalizar com padrao="free" só é alcançado se o banco tiver
        # valor fora do check — conta como free para não sumir do total.
        if str((perfil or {}).get("plano") or "").strip().lower() in PLANOS:
            contagem[plano] += 1
        else:
            contagem["free"] += 1
    return contagem


PLANO_POR_LABEL = {label: plano for plano, label in PLANO_LABELS.items()}


def _admin_como_bool(valor):
    """bool de verdade, ou None se o valor não for interpretável."""
    if isinstance(valor, bool):
        return valor
    if isinstance(valor, int) and valor in (0, 1):
        return bool(valor)
    if isinstance(valor, str):
        texto = valor.strip().lower()
        if texto in ("true", "1", "sim"):
            return True
        if texto in ("false", "0", "não", "nao"):
            return False
    return None


def alteracoes_perfis_admin(origem, editado):
    """Diff entre os perfis listados e a grade editada pelo admin.

    ``origem``: lista de dicts do banco (user_id, email, plano interno
    ex. "agencia", is_admin). ``editado``: lista de dicts da grade
    (user_id, "Plano" com o label exibido ex. "BUSINESS" — ou "plano"
    interno —, "Admin"/is_admin).

    Devolve só as linhas alteradas, como dicts
    {"user_id", "email", "plano" (interno, normalizado), "is_admin" (bool)},
    na ordem em que aparecem em ``editado``.

    Segurança (escolha documentada): linha com user_id desconhecido,
    duplicado (vale a primeira ocorrência), plano/label inválido ou
    admin não interpretável é IGNORADA — nunca cai num padrão. Assim um
    valor estranho vindo da grade jamais vira gravação no banco.
    """
    origem_por_id = {}
    for perfil in origem or []:
        if not isinstance(perfil, dict):
            continue
        uid = str(perfil.get("user_id") or "").strip()
        if uid and uid not in origem_por_id:
            origem_por_id[uid] = perfil

    alteracoes = []
    vistos = set()
    for linha in editado or []:
        if not isinstance(linha, dict):
            continue
        uid = str(linha.get("user_id") or "").strip()
        if not uid or uid in vistos or uid not in origem_por_id:
            continue
        vistos.add(uid)

        texto_plano = str(linha.get("Plano", linha.get("plano")) or "").strip()
        plano = PLANO_POR_LABEL.get(texto_plano.upper())
        if plano is None and texto_plano.lower() in PLANOS:
            plano = texto_plano.lower()
        if plano is None:
            continue

        is_admin = _admin_como_bool(linha.get("Admin", linha.get("is_admin")))
        if is_admin is None:
            continue

        original = origem_por_id[uid]
        if (
            plano == normalizar_plano(original.get("plano"))
            and is_admin == bool(original.get("is_admin"))
        ):
            continue
        alteracoes.append(
            {
                "user_id": uid,
                "email": original.get("email") or "",
                "plano": plano,
                "is_admin": is_admin,
            }
        )
    return alteracoes


def formatar_data_conta(valor):
    """Data de criação da conta para exibição (DD/MM/AAAA) ou "—".

    Aceita o timestamp ISO vindo do Supabase. Valor ausente ou inválido
    nunca vira uma data inventada.
    """
    texto = str(valor or "").strip()
    data = texto[:10]
    partes = data.split("-")
    if len(partes) != 3:
        return "—"
    ano, mes, dia = partes
    if not (len(ano) == 4 and len(mes) == 2 and len(dia) == 2):
        return "—"
    if not (ano.isdigit() and mes.isdigit() and dia.isdigit()):
        return "—"
    if not (1 <= int(mes) <= 12 and 1 <= int(dia) <= 31):
        return "—"
    return f"{dia}/{mes}/{ano}"
