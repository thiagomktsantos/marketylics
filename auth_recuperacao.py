"""Regras puras do link de recuperação de senha (nova senha).

Módulo isolado e testável: interpreta o que o Supabase devolve no
endereço ao clicar no link do e-mail e valida a nova senha.

Formatos possíveis do retorno:
- Fluxo implícito: fragmento ``#access_token=...&refresh_token=...&
  type=recovery`` (o fragmento não chega ao servidor; quem lê é o JS
  no navegador e entrega os valores ao app, apagando o fragmento da
  URL em seguida).
- PKCE: query ``?code=...``.
- Token hash: query ``?token_hash=...&type=recovery``.
- Link expirado/inválido: ``error``/``error_code``/``error_description``
  no fragmento ou na query.

Nenhum valor de token é registrado em log por este módulo.
"""

import hashlib
from urllib.parse import parse_qsl

# Mínimo do Supabase Auth (o mesmo já usado no cadastro e no perfil).
TAMANHO_MINIMO_SENHA = 6


def _para_dict(valores) -> dict:
    """Normaliza fragmento/query (texto ou dict) para dict de textos."""
    if not valores:
        return {}
    if isinstance(valores, dict):
        return {
            str(chave): str(valor)
            for chave, valor in valores.items()
            if valor is not None
        }
    texto = str(valores).strip().lstrip("#?")
    return dict(parse_qsl(texto, keep_blank_values=True))


def interpretar_retorno_recuperacao(fragmento=None, query=None) -> dict:
    """Classifica o retorno do link de recuperação.

    Retorna dict com ``tipo`` em:
    - ``"sessao"``: access_token + refresh_token (type=recovery);
    - ``"codigo"``: code do fluxo PKCE;
    - ``"token_hash"``: token_hash com type=recovery;
    - ``"erro"``: link expirado/inválido (error presente);
    - ``"nenhum"``: nada de recuperação no endereço (visita normal).

    Tokens de outro tipo (ex.: type=signup, confirmação de cadastro)
    não são tratados como recuperação: retornam ``"nenhum"`` para o
    fluxo normal de login seguir como antes.
    """
    frag = _para_dict(fragmento)
    params = _para_dict(query)
    combinado = {**params, **frag}

    if combinado.get("error") or combinado.get("error_code"):
        return {"tipo": "erro"}

    tipo_link = (combinado.get("type") or "").strip().lower()

    access_token = (combinado.get("access_token") or "").strip()
    refresh_token = (combinado.get("refresh_token") or "").strip()
    if access_token and tipo_link == "recovery":
        return {
            "tipo": "sessao",
            "access_token": access_token,
            "refresh_token": refresh_token,
        }

    token_hash = (combinado.get("token_hash") or "").strip()
    if token_hash and tipo_link == "recovery":
        return {"tipo": "token_hash", "token_hash": token_hash}

    codigo = (combinado.get("code") or "").strip()
    if codigo:
        return {"tipo": "codigo", "code": codigo}

    if tipo_link == "recovery":
        # Veio do link de recuperação, mas sem token utilizável:
        # tela de link expirado, nunca o login normal sem explicação.
        return {"tipo": "erro"}

    return {"tipo": "nenhum"}


def impressao_retorno(retorno) -> str:
    """Impressão curta do retorno para não verificar o mesmo link 2x.

    É um resumo (hash) do token, nunca o token: pode ficar na sessão
    sem expor o valor do link.
    """
    if not retorno or retorno.get("tipo") in (None, "nenhum"):
        return ""
    material = "|".join(
        str(retorno.get(chave) or "")
        for chave in ("tipo", "token_hash", "code", "access_token")
    )
    return hashlib.sha256(material.encode("utf-8")).hexdigest()[:16]


def validar_nova_senha(senha: str, confirmacao: str):
    """Valida a nova senha; retorna a mensagem de erro ou None."""
    senha = senha or ""
    confirmacao = confirmacao or ""
    if not senha:
        return "Digite a nova senha."
    if len(senha) < TAMANHO_MINIMO_SENHA:
        return (
            f"A senha deve ter pelo menos {TAMANHO_MINIMO_SENHA} caracteres."
        )
    if senha != confirmacao:
        return "As senhas não conferem. Digite a mesma senha nos dois campos."
    return None


def decidir_acao_retorno(retorno, impressao_processada) -> str:
    """Decide o que fazer com um retorno do link detectado.

    - ``"estabelecer"``: retorno novo, trocar o token por sessão;
    - ``"restaurar_tela"``: o mesmo link já foi processado nesta
      sessão (clique repetido, sessão reconectada, parâmetros que
      só apareceram num rerun tardio): não verificar o token de
      novo (falharia como já usado), mas voltar para a tela de
      nova senha em vez de cair no login normal;
    - ``"ignorar"``: nada de recuperação no endereço.
    """
    if not retorno or retorno.get("tipo") in (None, "nenhum"):
        return "ignorar"
    if impressao_retorno(retorno) == (impressao_processada or ""):
        return "restaurar_tela"
    return "estabelecer"
