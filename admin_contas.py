"""Regras puras de bloquear/excluir contas na Administração.

Módulo isolado e testável: decide se um admin pode bloquear ou excluir
uma conta alvo e valida a confirmação reforçada da exclusão (digitar o
e-mail). As mesmas proteções existem no banco (trigger + RPCs da
migração 20261229_bloquear_excluir_contas.sql) — aqui é só a regra da
interface, para a tela nem oferecer o que o banco vai recusar.

Decisões:
* Admin não bloqueia nem exclui a si mesmo (não se tranca fora).
* Conta de outro admin não é bloqueada nem excluída direto: primeiro
  remove-se o Admin na planilha. Isso evita um admin derrubar o outro
  num clique e mantém sempre pelo menos o caminho de recuperação.
"""

ACOES = ("bloquear", "desbloquear", "excluir")


def _texto(valor) -> str:
    return str(valor or "").strip()


def pode_gerenciar_conta(ator_user_id, alvo) -> tuple:
    """(pode, motivo) para bloquear/excluir a conta ``alvo``.

    ``alvo`` é um dict com user_id/is_admin (linha de perfis_usuario).
    """
    ator = _texto(ator_user_id)
    alvo_id = _texto((alvo or {}).get("user_id"))
    if not ator or not alvo_id:
        return False, "Usuário não identificado."
    if ator == alvo_id:
        return False, "Você não pode bloquear nem excluir a sua própria conta."
    if bool((alvo or {}).get("is_admin")):
        return (
            False,
            "Conta de administrador: remova o Admin na planilha antes "
            "de bloquear ou excluir.",
        )
    return True, ""


def confirmacao_exclusao_valida(email_alvo, digitado) -> bool:
    """Exclusão exige digitar o e-mail alvo (sem diferenciar maiúsculas)."""
    alvo = _texto(email_alvo).casefold()
    return bool(alvo) and _texto(digitado).casefold() == alvo


def mensagem_conta_bloqueada() -> str:
    return (
        "Sua conta foi bloqueada pelo administrador e não pode acessar "
        "a plataforma. Se achar que foi engano, fale com o suporte."
    )
