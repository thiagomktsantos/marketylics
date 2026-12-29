"""Regras puras da sessão persistente (cookie de refresh token).

Módulo isolado e testável: decide, a partir do erro devolvido pelo
Supabase ao renovar a sessão, se o cookie ``marketylics_refresh`` deve
ser apagado. Só apaga quando o token é inválido/revogado; falha
transitória (rede, gateway, timeout) ou erro desconhecido mantém o
cookie, para uma instabilidade momentânea não derrubar o
"Continuar conectado" para sempre.
"""

# Sinais de token inválido/revogado (códigos e mensagens do GoTrue).
_SINAIS_TOKEN_INVALIDO = (
    "invalid_grant",
    "invalid refresh token",
    "refresh_token_not_found",
    "refresh token not found",
    "refresh_token_already_used",
    "refresh token already used",
    "refresh token revoked",
    "token revoked",
    "session_not_found",
    "session not found",
    "invalid_token",
    "token is expired",
    "refresh token expired",
)

# Sinais de falha transitória: vale tentar de novo na próxima visita.
_SINAIS_TRANSITORIOS = (
    "timeout",
    "timed out",
    "connection",
    "network",
    "temporarily",
    "upstream",
    "502",
    "503",
    "504",
    "521",
    "522",
)


def classificar_erro_refresh(erro) -> str:
    """Classifica o erro de ``refresh_session``.

    Retorna ``"invalido"`` (apagar o cookie) ou ``"transitorio"``
    (manter o cookie). Erro desconhecido é tratado como transitório:
    na dúvida, não apaga.
    """
    texto = str(erro or "").lower()
    # Código HTTP, quando o erro o expõe (AuthApiError.status etc.).
    status = getattr(erro, "status", None) or getattr(erro, "status_code", None)
    codigo = str(getattr(erro, "code", "") or "").lower()
    combinado = f"{codigo} {texto}"
    if any(sinal in combinado for sinal in _SINAIS_TOKEN_INVALIDO):
        return "invalido"
    if any(sinal in combinado for sinal in _SINAIS_TRANSITORIOS):
        return "transitorio"
    # 400/401 sem sinal transitório, neste endpoint, é o GoTrue
    # recusando o refresh token (inválido, revogado ou já usado).
    if status in (400, 401):
        return "invalido"
    return "transitorio"
