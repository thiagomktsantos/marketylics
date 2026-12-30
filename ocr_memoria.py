"""Trava de memória do OCR externo (Google Ads).

Em 30/12/2026 o app caiu com "Oh no. Error running app." ao gerar de novo o
OCR de um anúncio: o log termina sem traceback, com o processo pai em
~2.486 MB de RSS e o worker EasyOCR em ~523 MB (total aproximado de
3.009 MB) — morte por falta de memória (OOM), que nenhum try/except pega.

O caminho interno do EasyOCR já tinha trava (recusa iniciar com RSS alto);
o worker externo, não. Este módulo concentra a decisão, pura e testável:

- antes de iniciar: só sobe o worker se pai + reserva do worker couber no
  limite total (o worker observado chegou a ~625 MB; reserva padrão 700 MB);
- durante: se pai + filho + netos passar do limite, o worker é encerrado e o
  erro vira aviso na atividade, com os resultados já entregues preservados.

O limite padrão (2.600 MB) fica abaixo do ponto de morte observado
(~3.009 MB) com folga para o pico de um rerun do Streamlit.
"""

LIMITE_RSS_TOTAL_PADRAO_MB = 2600
RESERVA_WORKER_PADRAO_MB = 700


def _numero_positivo(valor, padrao):
    try:
        numero = float(valor)
    except (TypeError, ValueError):
        return float(padrao)
    return numero if numero > 0 else float(padrao)


def pode_iniciar_worker(rss_pai_mb, limite_total_mb=None, reserva_worker_mb=None):
    """(pode, motivo) para subir o worker OCR externo agora.

    RSS desconhecido (0/negativo, leitura falhou) não bloqueia: a trava do
    monitor durante a execução continua valendo.
    """
    limite = _numero_positivo(limite_total_mb, LIMITE_RSS_TOTAL_PADRAO_MB)
    reserva = _numero_positivo(reserva_worker_mb, RESERVA_WORKER_PADRAO_MB)
    try:
        rss_pai = float(rss_pai_mb or 0)
    except (TypeError, ValueError):
        rss_pai = 0.0
    if rss_pai <= 0:
        return True, ""
    if rss_pai + reserva > limite:
        return False, mensagem_memoria_alta(rss_pai, limite, reserva)
    return True, ""


def total_acima_do_limite(rss_pai_mb, rss_filho_mb, rss_netos_mb, limite_total_mb=None):
    """True quando pai + worker + netos passa do limite e o worker deve cair."""
    limite = _numero_positivo(limite_total_mb, LIMITE_RSS_TOTAL_PADRAO_MB)
    try:
        pai = float(rss_pai_mb or 0)
        filho = max(0.0, float(rss_filho_mb or 0))
        netos = max(0.0, float(rss_netos_mb or 0))
    except (TypeError, ValueError):
        return False
    if pai <= 0:
        return False
    return (pai + filho + netos) > limite


def mensagem_memoria_alta(rss_pai_mb, limite_total_mb=None, reserva_worker_mb=None):
    limite = _numero_positivo(limite_total_mb, LIMITE_RSS_TOTAL_PADRAO_MB)
    reserva = _numero_positivo(reserva_worker_mb, RESERVA_WORKER_PADRAO_MB)
    return (
        "Memória da plataforma alta demais agora para gerar o OCR sem "
        f"derrubar o app ({float(rss_pai_mb or 0):.0f} MB em uso; o OCR "
        f"precisa de ~{reserva:.0f} MB livres dentro do limite de "
        f"{limite:.0f} MB). Nenhum anúncio foi alterado. Aguarde alguns "
        "minutos ou reinicie o app e clique em Refazer."
    )


def mensagem_interrompido_por_memoria(rss_total_mb, limite_total_mb=None):
    limite = _numero_positivo(limite_total_mb, LIMITE_RSS_TOTAL_PADRAO_MB)
    return (
        "OCR interrompido para proteger a plataforma: a memória total "
        f"chegou a {float(rss_total_mb or 0):.0f} MB (limite de "
        f"{limite:.0f} MB). Os anúncios já concluídos foram salvos; "
        "clique em Refazer para tentar os restantes."
    )


# Espera na fila (pedido de 30/12/2026): em vez de recusar de imediato, a
# ação pesada fica na fila otimizando a memória do app e só inicia quando
# houver folga para não atingir o teto. Só desiste após o tempo máximo.
ESPERA_MEMORIA_MAX_PADRAO_SEG = 900  # 15 minutos
ESPERA_MEMORIA_INTERVALO_SEG = 10
ESPERA_MEMORIA_OTIMIZAR_A_CADA_SEG = 60


def decidir_espera_memoria(
    rss_pai_mb,
    decorrido_seg=0,
    limite_total_mb=None,
    reserva_mb=None,
    espera_max_seg=None,
):
    """Decisão da fila aguardando memória: "liberar", "esperar" ou "desistir".

    - liberar: pai + reserva cabe no limite (ou RSS desconhecido, como em
      pode_iniciar_worker — a trava durante a execução continua valendo);
    - esperar: sem folga, mas ainda dentro do tempo máximo de espera;
    - desistir: sem folga e tempo máximo esgotado — aí sim avisa na
      atividade, sem derrubar o app.
    """
    pode, _motivo = pode_iniciar_worker(rss_pai_mb, limite_total_mb, reserva_mb)
    if pode:
        return "liberar"
    espera_max = _numero_positivo(
        espera_max_seg, ESPERA_MEMORIA_MAX_PADRAO_SEG
    )
    try:
        decorrido = max(0.0, float(decorrido_seg or 0))
    except (TypeError, ValueError):
        decorrido = 0.0
    if decorrido >= espera_max:
        return "desistir"
    return "esperar"


def mensagem_aguardando_memoria(
    rss_pai_mb,
    decorrido_seg=0,
    limite_total_mb=None,
    reserva_mb=None,
    espera_max_seg=None,
):
    """Status visível na atividade enquanto ela espera memória na fila."""
    limite = _numero_positivo(limite_total_mb, LIMITE_RSS_TOTAL_PADRAO_MB)
    reserva = _numero_positivo(reserva_mb, RESERVA_WORKER_PADRAO_MB)
    espera_max = _numero_positivo(
        espera_max_seg, ESPERA_MEMORIA_MAX_PADRAO_SEG
    )
    try:
        decorrido = max(0.0, float(decorrido_seg or 0))
    except (TypeError, ValueError):
        decorrido = 0.0
    return (
        "Na fila aguardando memória: a plataforma está com "
        f"{float(rss_pai_mb or 0):.0f} MB em uso e esta etapa precisa de "
        f"~{reserva:.0f} MB livres dentro do limite de {limite:.0f} MB "
        "para não derrubar o app. Otimizando a memória e conferindo de "
        f"novo (esperando há {decorrido / 60:.0f} de "
        f"{espera_max / 60:.0f} min no máximo)."
    )


def mensagem_espera_memoria_esgotada(
    rss_pai_mb,
    espera_max_seg=None,
    limite_total_mb=None,
    reserva_mb=None,
):
    """Aviso final quando, mesmo otimizando, a memória não baixou."""
    limite = _numero_positivo(limite_total_mb, LIMITE_RSS_TOTAL_PADRAO_MB)
    reserva = _numero_positivo(reserva_mb, RESERVA_WORKER_PADRAO_MB)
    espera_max = _numero_positivo(
        espera_max_seg, ESPERA_MEMORIA_MAX_PADRAO_SEG
    )
    return (
        "A etapa ficou na fila aguardando memória por "
        f"{espera_max / 60:.0f} min, otimizando a plataforma, mas a "
        f"memória continuou alta demais ({float(rss_pai_mb or 0):.0f} MB "
        f"em uso; precisa de ~{reserva:.0f} MB livres dentro do limite "
        f"de {limite:.0f} MB). Nada foi perdido do que já estava salvo. "
        "Aguarde alguns minutos ou reinicie o app e clique em Refazer."
    )
