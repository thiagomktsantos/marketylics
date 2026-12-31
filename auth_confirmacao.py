# -*- coding: utf-8 -*-
"""Mensagens e classificação do fluxo de confirmação de cadastro.

O Supabase, por segurança, responde sucesso no reenvio mesmo quando não
envia nada (e-mail inexistente ou já confirmado) e devolve um usuário
"disfarçado" no cadastro de e-mail que já tem conta confirmada. Sem
traduzir esses casos, a tela dizia "conta criada / e-mail será enviado"
e nada chegava, sem explicar o motivo (cooldown, já confirmado, spam).

Aqui ficam só regras puras e testáveis: detectar limite/cooldown e o
tempo de espera, classificar o retorno do cadastro e montar as
mensagens que o usuário vê, sem detalhe interno.
"""

import math
import re

# Intervalo mínimo entre envios de e-mail de autenticação para o mesmo
# endereço (configurado no Supabase). A contagem na tela usa este valor;
# se o servidor devolver outro tempo de espera, ele prevalece.
COOLDOWN_ENVIO_SEGUNDOS = 60

# Estados possíveis do retorno de sign_up.
CADASTRO_PENDENTE = "pendente"        # conta criada, falta confirmar o e-mail
CADASTRO_CONFIRMADA = "confirmada"    # já entrou com sessão (sem confirmação)
CADASTRO_JA_EXISTE = "ja_existe"      # e-mail já tinha conta confirmada
CADASTRO_SEM_USUARIO = "sem_usuario"  # retorno inesperado, sem usuário


def _texto_erro(exc) -> str:
    return str(exc or "").lower()


def _codigo_erro(exc) -> str:
    return str(getattr(exc, "code", "") or "").lower()


def segundos_espera_envio(exc):
    """Segundos do cooldown de envio, quando o Supabase informa.

    A mensagem típica é "For security purposes, you can only request
    this after 47 seconds." Sem número na mensagem, retorna None.
    """
    texto = _texto_erro(exc)
    achado = re.search(r"after\s+(\d+)\s+seconds?", texto)
    if not achado:
        achado = re.search(r"(\d+)\s+segundos?", texto)
    if not achado:
        return None
    try:
        segundos = int(achado.group(1))
    except ValueError:
        return None
    return segundos if segundos > 0 else None


def erro_limite_envio_email(exc) -> bool:
    """Limite/cooldown de envio de e-mails do Supabase (429).

    Cobre o limite por hora (over_email_send_rate_limit) e o intervalo
    mínimo entre envios para o mesmo endereço ("you can only request
    this after X seconds"), que não traz "rate limit" no texto.
    """
    texto = _texto_erro(exc)
    codigo = _codigo_erro(exc)
    return (
        "over_email_send_rate_limit" in texto
        or "over_email_send_rate_limit" in codigo
        or "email rate limit" in texto
        or "rate limit" in texto
        or "you can only request this after" in texto
        or segundos_espera_envio(exc) is not None
        or getattr(exc, "status", None) == 429
    )


def mensagem_erro_envio_email(exc, tipo: str) -> str:
    """Mensagem clara de falha de envio, sem detalhe interno.

    ``tipo`` é "recuperacao" ou "confirmacao". No cooldown, diz quanto
    falta esperar; o e-mail anterior continua válido nesse intervalo.
    """
    rotulo = "recuperação" if tipo == "recuperacao" else "confirmação"
    if erro_limite_envio_email(exc):
        segundos = segundos_espera_envio(exc)
        if segundos:
            return (
                f"Muitas solicitações de {rotulo} em pouco tempo. "
                f"Aguarde {segundos} segundos e tente novamente. "
                "Se um e-mail já foi enviado, o link dele continua "
                "válido — confira também a caixa de spam."
            )
        return (
            f"Muitas solicitações de {rotulo} em pouco tempo. "
            "Aguarde alguns minutos e tente novamente. Se um e-mail "
            "já foi enviado, o link dele continua válido — confira "
            "também a caixa de spam."
        )
    return (
        f"Não foi possível enviar o e-mail de {rotulo} agora. "
        "Tente novamente em alguns instantes."
    )


def classificar_retorno_cadastro(user, session) -> str:
    """Classifica o retorno de sign_up sem inventar estado.

    - Com sessão: a conta já nasceu confirmada (confirmação desligada).
    - Usuário sem identities (lista vazia): o Supabase disfarça o
      cadastro de e-mail que já tem conta confirmada — nenhum e-mail
      novo é enviado nesse caso.
    - Nos demais casos com usuário: conta criada aguardando a
      confirmação pelo link do e-mail.
    """
    if user is None:
        return CADASTRO_SEM_USUARIO
    if session is not None:
        return CADASTRO_CONFIRMADA
    identities = getattr(user, "identities", None)
    if identities is not None and len(identities) == 0:
        return CADASTRO_JA_EXISTE
    return CADASTRO_PENDENTE


def mensagem_cadastro(estado: str) -> str:
    """Texto exibido após o cadastro, conforme o estado real."""
    if estado == CADASTRO_CONFIRMADA:
        return "Conta criada e confirmada! Faça login para entrar."
    if estado == CADASTRO_JA_EXISTE:
        return (
            "Este e-mail já tem uma conta verificada na Marketylics, "
            "então nenhum "
            "e-mail novo foi enviado. Faça login ou, se esqueceu a "
            "senha, use \"Esqueci minha senha\"."
        )
    return (
        "Conta criada! Enviamos o link de confirmação para o seu "
        "e-mail — ele pode levar alguns minutos e cair no spam. "
        "Confirme pelo link e depois faça login. Se pedir um novo "
        "link, aguarde pelo menos 1 minuto entre um envio e outro."
    )


# Estados da conta consultados antes do reenvio (RPC restrita).
CONTA_CONFIRMADA = "confirmada"
CONTA_PENDENTE = "pendente"
CONTA_INEXISTENTE = "inexistente"


def normalizar_estado_conta(valor):
    """Estado vindo da consulta; desconhecido vira None (sem afirmar)."""
    estado = str(valor or "").strip().lower()
    if estado in (CONTA_CONFIRMADA, CONTA_PENDENTE, CONTA_INEXISTENTE):
        return estado
    return None


def mensagem_conta_ja_verificada() -> str:
    """Conta já confirmada: nenhum e-mail novo é enviado."""
    return (
        "Esta conta já está verificada, então nenhum e-mail novo foi "
        "enviado. Faça login para entrar; se esqueceu a senha, use "
        "\"Esqueci minha senha\"."
    )


def mensagem_conta_inexistente() -> str:
    return (
        "Não encontramos um cadastro pendente para este e-mail, então "
        "nenhum e-mail foi enviado. Confira o endereço digitado ou "
        "crie uma conta."
    )


def mensagem_reenvio_confirmacao() -> str:
    """Texto do reenvio: explica por que pode não chegar nada.

    O Supabase não revela se o endereço existe ou já foi confirmado
    (responde sucesso igual), então a tela explica os motivos
    possíveis em vez de prometer um envio que pode não acontecer.
    """
    return (
        "Se o cadastro estiver pendente, um novo e-mail de confirmação "
        "foi solicitado e pode levar alguns minutos (confira também o "
        "spam). Se nada chegar, pode ser porque a conta já foi "
        "confirmada, o e-mail digitado não tem cadastro pendente ou um "
        "link foi enviado há menos de 1 minuto — nesse caso, aguarde "
        "e tente de novo, ou tente fazer login."
    )


def mensagem_erro_cadastro(exc) -> str:
    """Mensagem clara de falha no cadastro, sem detalhe interno."""
    texto = _texto_erro(exc)
    codigo = _codigo_erro(exc)
    if erro_limite_envio_email(exc):
        return mensagem_erro_envio_email(exc, "confirmacao")
    if (
        "user_already_exists" in codigo
        or "already registered" in texto
        or "already exists" in texto
    ):
        return mensagem_cadastro(CADASTRO_JA_EXISTE)
    if "weak_password" in codigo or "password" in texto and "weak" in texto:
        return "A senha é muito fraca. Use pelo menos 6 caracteres, misturando letras e números."
    if "invalid" in texto and "email" in texto:
        return "Digite um endereço de e-mail válido."
    if "signup" in texto and ("disabled" in texto or "not allowed" in texto):
        return "O cadastro está temporariamente indisponível. Tente novamente mais tarde."
    return "Não foi possível criar a conta agora. Tente novamente em alguns instantes."


def confirmacao_pendente(email_confirmado_em):
    """True/False a partir de email_confirmado_em; None = desconhecido.

    Sem a migração que traz a coluna, o valor vem ausente e a tela não
    pode afirmar pendência nem confirmação.
    """
    if email_confirmado_em is _AUSENTE:
        return None
    return not bool(email_confirmado_em)


class _Ausente:
    pass


_AUSENTE = _Ausente()


def fim_cooldown(agora, espera_segundos=None):
    """Instante em que o botão de envio volta a ficar ativo.

    ``espera_segundos`` é o tempo devolvido pelo servidor no erro de
    limite; sem ele, vale o intervalo mínimo configurado.
    """
    try:
        espera = int(espera_segundos)
    except (TypeError, ValueError):
        espera = 0
    if espera <= 0:
        espera = COOLDOWN_ENVIO_SEGUNDOS
    return float(agora) + espera


def segundos_restantes_cooldown(fim, agora) -> int:
    """Segundos inteiros que faltam para reenviar (0 = liberado)."""
    try:
        restante = float(fim) - float(agora)
    except (TypeError, ValueError):
        return 0
    if restante <= 0:
        return 0
    return int(math.ceil(restante))


def rotulo_botao_cooldown(rotulo_base: str, restante: int) -> str:
    """Rótulo do botão durante a contagem regressiva."""
    if restante and restante > 0:
        return f"Aguarde {restante}s para enviar novamente"
    return rotulo_base
