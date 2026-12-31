"""Funil de uso da plataforma (Administração → Uso da plataforma).

Regras puras, sem Streamlit nem Supabase, para testar isolado — mesmo
padrão de planos.py/uso.py. O app.py busca os dados e entrega aqui:

- ``perfis``: linhas de perfis_usuario (user_id, email, plano,
  conta_criada_em). É a lista de usuários do funil.
- ``ci_por_usuario``: {user_id: {"minha_empresa": {...},
  "concorrentes": [...]}} de ci_dados, ou ``None`` se a leitura falhou
  (ex.: RLS). ``None`` vira etapa desconhecida ("?"), nunca zero
  inventado.
- ``atividades``: linhas de atividades (user_id, tipo, status,
  criado_em) dos tipos acompanhados, ou ``None`` se a leitura falhou.
- ``exportacoes_pdf``: linhas de uso_eventos com
  operacao="exportacao_pdf" (user_id, criado_em), ou ``None``.

Etapas, na ordem, cada uma com check próprio. As coletas são canais
independentes (a pessoa pode coletar Meta sem coletar Redes), então o
funil não exige sequência: "última etapa" é a etapa mais avançada
alcançada e "pararam aqui" conta quem não passou dela.

Além do check, cada usuário traz ``quantidades``: quantas vezes fez
cada etapa contável (concorrentes cadastrados, coletas/análises
concluídas por canal e exportações de PDF), para a tabela mostrar
"✓ (12)" igual à coluna Concorrentes. Quantidade ``None`` = fonte
indisponível ("?"); zero = nunca fez ("—").
"""

ETAPAS = (
    ("conta", "Criou conta"),
    ("minha_empresa", "Preencheu Minha Empresa"),
    ("concorrentes", "Cadastrou concorrente"),
    ("coleta_redes", "Coletou Redes sociais"),
    ("coleta_meta_ads", "Coletou Meta Ads"),
    ("coleta_google_ads", "Coletou Google Ads"),
    ("coleta_sites_seo", "Coletou Sites/SEO"),
    ("analise_ia", "Gerou análise de IA"),
    ("exportacao_pdf", "Exportou PDF"),
)

ROTULOS_ETAPAS = dict(ETAPAS)

# Etapa -> tipo gravado em atividades.
TIPO_ATIVIDADE_POR_ETAPA = {
    "coleta_redes": "coleta_redes",
    "coleta_meta_ads": "coleta_ads",
    "coleta_google_ads": "coleta_ads_google",
    "coleta_sites_seo": "coleta_seo",
    "analise_ia": "analise_ia",
}

TIPOS_ATIVIDADES_FUNIL = tuple(TIPO_ATIVIDADE_POR_ETAPA.values())

# Só atividade concluída conta como etapa feita. "concluido_com_erro"
# terminou (com ressalvas) e também conta; erro/fila/andamento, não.
STATUS_CONCLUIDOS = ("concluido", "concluido_com_erro")


def _texto(valor):
    return str(valor or "").strip()


def empresa_preenchida(minha_empresa):
    """True se Minha Empresa tem algum dado real preenchido.

    O cadastro nasce com valores padrão (setor "Marketing",
    instagram "@"), então só contam nome, site ou instagram de verdade.
    """
    if not isinstance(minha_empresa, dict):
        return False
    if _texto(minha_empresa.get("nome")):
        return True
    if _texto(minha_empresa.get("site")):
        return True
    instagram = _texto(minha_empresa.get("instagram")).lstrip("@").strip()
    return bool(instagram)


def quantidade_concorrentes(concorrentes):
    if not isinstance(concorrentes, list):
        return 0
    return sum(1 for item in concorrentes if isinstance(item, dict) and item)


def _data_iso(valor):
    """Data AAAA-MM-DD de um timestamp ISO, ou "" se inválido."""
    texto = _texto(valor)
    data = texto[:10]
    partes = data.split("-")
    if len(partes) != 3:
        return ""
    ano, mes, dia = partes
    if not (len(ano) == 4 and len(mes) == 2 and len(dia) == 2):
        return ""
    if not (ano.isdigit() and mes.isdigit() and dia.isdigit()):
        return ""
    if not (1 <= int(mes) <= 12 and 1 <= int(dia) <= 31):
        return ""
    return data


def formatar_data(valor):
    """AAAA-MM-DD ou timestamp ISO -> DD/MM/AAAA; inválido -> "—"."""
    data = _data_iso(valor)
    if not data:
        return "—"
    ano, mes, dia = data.split("-")
    return f"{dia}/{mes}/{ano}"


def montar_funil(perfis, ci_por_usuario, atividades, exportacoes_pdf,
                 admin_user_id=None):
    """Monta o funil por usuário + resumo por etapa.

    Retorna dict com ``total_usuarios``, ``usuarios`` (lista, na ordem
    de ``perfis``), ``resumo`` (uma linha por etapa) e ``fontes``
    (quais fontes estavam disponíveis: ci_dados/atividades/pdf).
    Etapa sem fonte disponível fica ``None`` (desconhecida).
    """
    perfis = [p for p in (perfis or []) if isinstance(p, dict)]

    # atividades: {user_id: {tipo: quantidade}} só concluídas + última data.
    contagens_por_usuario = {}
    ultima_atividade = {}
    if atividades is not None:
        for atividade in atividades or []:
            if not isinstance(atividade, dict):
                continue
            uid = _texto(atividade.get("user_id"))
            if not uid:
                continue
            data = _data_iso(atividade.get("criado_em"))
            if data and data > ultima_atividade.get(uid, ""):
                ultima_atividade[uid] = data
            if _texto(atividade.get("status")) in STATUS_CONCLUIDOS:
                contagens = contagens_por_usuario.setdefault(uid, {})
                tipo = _texto(atividade.get("tipo"))
                contagens[tipo] = contagens.get(tipo, 0) + 1

    pdf_por_usuario = {}
    if exportacoes_pdf is not None:
        for evento in exportacoes_pdf or []:
            if not isinstance(evento, dict):
                continue
            uid = _texto(evento.get("user_id"))
            if not uid:
                continue
            pdf_por_usuario[uid] = pdf_por_usuario.get(uid, 0) + 1
            data = _data_iso(evento.get("criado_em"))
            if data and data > ultima_atividade.get(uid, ""):
                ultima_atividade[uid] = data

    # Leitura de ci_dados comprovada quando alguma linha de OUTRO
    # usuário (não o próprio admin) foi lida: a política de leitura
    # do admin está valendo, então quem não tem linha simplesmente
    # nunca preencheu — não é falta de leitura. Sem essa prova
    # (só a linha do admin ou nenhuma), ausência continua
    # desconhecida ("?"), pois pode ser RLS devolvendo só o admin.
    admin_uid = _texto(admin_user_id)
    leitura_ci_comprovada = ci_por_usuario is not None and any(
        uid_lido and uid_lido != admin_uid
        for uid_lido in ci_por_usuario
    )
    # Quem já coletou/analisou necessariamente salvou empresa/
    # concorrentes antes: atividade sem linha em ci_dados é
    # evidência real de leitura barrada para essa conta.
    uids_com_atividade = set(contagens_por_usuario) | set(ultima_atividade)

    usuarios = []
    for perfil in perfis:
        uid = _texto(perfil.get("user_id"))
        etapas = {"conta": True}

        if ci_por_usuario is None:
            etapas["minha_empresa"] = None
            etapas["concorrentes"] = None
            qtd_concorrentes = None
        elif uid not in ci_por_usuario and (
            leitura_ci_comprovada and uid not in uids_com_atividade
        ):
            # Leitura comprovada e sem atividade: nunca preencheu.
            etapas["minha_empresa"] = False
            etapas["concorrentes"] = False
            qtd_concorrentes = 0
        elif uid not in ci_por_usuario:
            # Sem prova de leitura (ou com atividade mas sem linha):
            # desconhecido ("?"), nunca "não preencheu" disfarçado.
            etapas["minha_empresa"] = None
            etapas["concorrentes"] = None
            qtd_concorrentes = None
        else:
            ci = ci_por_usuario.get(uid) or {}
            etapas["minha_empresa"] = empresa_preenchida(ci.get("minha_empresa"))
            qtd_concorrentes = quantidade_concorrentes(ci.get("concorrentes"))
            etapas["concorrentes"] = qtd_concorrentes >= 1

        contagens_usuario = contagens_por_usuario.get(uid, {})
        quantidades = {"concorrentes": qtd_concorrentes}
        for etapa, tipo in TIPO_ATIVIDADE_POR_ETAPA.items():
            if atividades is None:
                etapas[etapa] = None
                quantidades[etapa] = None
            else:
                quantidades[etapa] = contagens_usuario.get(tipo, 0)
                etapas[etapa] = quantidades[etapa] >= 1

        if exportacoes_pdf is None:
            etapas["exportacao_pdf"] = None
            quantidades["exportacao_pdf"] = None
        else:
            quantidades["exportacao_pdf"] = pdf_por_usuario.get(uid, 0)
            etapas["exportacao_pdf"] = quantidades["exportacao_pdf"] >= 1

        # Última etapa alcançada = a mais avançada com check conhecido.
        ultima_etapa = "conta"
        for chave, _rotulo in ETAPAS:
            if etapas.get(chave) is True:
                ultima_etapa = chave

        usuarios.append(
            {
                "user_id": uid,
                "email": _texto(perfil.get("email")) or "(sem e-mail)",
                "plano": _texto(perfil.get("plano")),
                "conta_criada_em": perfil.get("conta_criada_em"),
                "etapas": etapas,
                "quantidades": quantidades,
                "qtd_concorrentes": qtd_concorrentes,
                "ultima_etapa": ultima_etapa,
                "ultima_atividade": ultima_atividade.get(uid, ""),
            }
        )

    total = len(usuarios)
    resumo = []
    anterior = None
    for chave, rotulo in ETAPAS:
        conhecidos = [u for u in usuarios if u["etapas"].get(chave) is not None]
        feitos = sum(1 for u in conhecidos if u["etapas"][chave] is True)
        pct_total = (100.0 * feitos / len(conhecidos)) if conhecidos else None
        if anterior is None:
            pct_anterior = None
        elif anterior > 0:
            pct_anterior = 100.0 * feitos / anterior
        else:
            pct_anterior = None
        pararam = sum(1 for u in usuarios if u["ultima_etapa"] == chave)
        resumo.append(
            {
                "chave": chave,
                "rotulo": rotulo,
                "usuarios": feitos,
                "conhecidos": len(conhecidos),
                "pct_total": pct_total,
                "pct_anterior": pct_anterior,
                "pararam": pararam,
            }
        )
        anterior = feitos

    return {
        "total_usuarios": total,
        "usuarios": usuarios,
        "resumo": resumo,
        "fontes": {
            "ci_dados": ci_por_usuario is not None,
            "ci_dados_parcial": (
                ci_por_usuario is not None
                and any(
                    _texto(p.get("user_id")) not in ci_por_usuario
                    and not (
                        leitura_ci_comprovada
                        and _texto(p.get("user_id"))
                        not in uids_com_atividade
                    )
                    for p in perfis
                )
            ),
            "atividades": atividades is not None,
            "pdf": exportacoes_pdf is not None,
        },
    }
