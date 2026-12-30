"""Trava de memória do OCR externo (Google Ads).

Em 30/12/2026 o app caiu com "Oh no. Error running app." ao gerar de novo o
OCR de um anúncio: o log termina sem traceback, com o processo pai em
~2.486 MB de RSS e o worker EasyOCR em ~523 MB (total aproximado de
3.009 MB) — morte por falta de memória (OOM), que nenhum try/except pega.

O caminho interno do EasyOCR já tinha trava (recusa iniciar com RSS alto);
o worker externo, não. Este módulo concentra a decisão, pura e testável:

- antes de iniciar: só sobe o worker se pai + reserva do worker couber no
  limite total. A reserva inicial de 700 MB (worker observado em ~625 MB)
  ficou curta: no Refazer de 30/12/2026 o worker bateu 1.106–1.171 MB ao
  carregar o modelo de reconhecimento, e o monitor encerrou o OCR três
  vezes (totais de 2.641–2.689 MB) antes de processar qualquer anúncio.
  Reserva padrão agora é 1.250 MB;
- durante: se pai + filho + netos passar do limite, o worker é encerrado e o
  erro vira aviso na atividade, com os resultados já entregues preservados.

O limite padrão era 2.600 MB, abaixo do ponto de morte observado
(~3.009 MB). Como os totais de 2.641–2.689 MB do Refazer não derrubaram
o app (quem encerrou foi o próprio monitor), o limite subiu para
2.750 MB: continua abaixo da morte observada, com folga para o pico de
um rerun do Streamlit, e a reserva maior faz a fila esperar/otimizar
antes de subir o worker em vez de matar o OCR no meio da inicialização.
"""

LIMITE_RSS_TOTAL_PADRAO_MB = 2750
RESERVA_WORKER_PADRAO_MB = 1250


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


# Memória é detalhe interno: os números ficam só no log ([FILA-MEMORIA] /
# [OCR-MONITOR]). Para o usuário, espera e erro usam textos genéricos, os
# mesmos das outras esperas da fila.
MENSAGEM_AGUARDANDO_FILA = "Aguardando a vez na fila global de processamento."


def mensagem_memoria_alta(rss_pai_mb, limite_total_mb=None, reserva_worker_mb=None):
    return (
        "Não foi possível gerar o OCR agora. Nenhum anúncio foi "
        "alterado. Aguarde alguns minutos e clique em Refazer."
    )


def mensagem_interrompido_por_memoria(rss_total_mb, limite_total_mb=None):
    return (
        "O OCR foi interrompido antes de terminar. Os anúncios já "
        "concluídos foram salvos; clique em Refazer para tentar os "
        "restantes."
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
    """Status visível na atividade enquanto ela espera na fila.

    Genérico de propósito, igual ao das outras esperas: o motivo interno
    (memória) e os números ficam só no log.
    """
    return MENSAGEM_AGUARDANDO_FILA


def mensagem_espera_memoria_esgotada(
    rss_pai_mb,
    espera_max_seg=None,
    limite_total_mb=None,
    reserva_mb=None,
):
    """Aviso final quando a espera na fila esgota o tempo máximo.

    Sem detalhe interno: só o que o usuário pode fazer.
    """
    return (
        "A etapa ficou aguardando na fila por muito tempo e não pôde "
        "começar agora. Nada foi perdido do que já estava salvo. "
        "Aguarde alguns minutos e clique em Refazer."
    )


# Guarda do processo pai (queda de 30/12/2026 20:46 UTC): a fila do OCR
# esperou corretamente (pai em 2.293,7 MB, worker nunca subiu), mas o pai
# sozinho continuou crescendo com reruns e jobs de fundo — 2.538,7 MB dez
# segundos depois — e a hospedagem matou o processo sem traceback. Antes,
# na mesma sessão, o pai já tinha batido 2.816,3 MB sem nenhuma ação
# pesada rodando. Ou seja: não basta a fila esperar; o pai precisa de
# guarda própria, otimizando antes de encostar no teto e adiando trabalho
# de fundo (manifesto/limpeza) enquanto estiver crítico.
#
# Limiares derivados do limite total: otimizar a partir de limite-1.050
# (1.700 MB no padrão) e crítico a partir de limite-550 (2.200 MB),
# deixando folga para o pico de um rerun (~170-250 MB observados).
MARGEM_OTIMIZAR_PAI_MB = 1050
MARGEM_CRITICO_PAI_MB = 550
GUARDA_PAI_INTERVALO_OTIMIZAR_SEG = 30
GUARDA_PAI_INTERVALO_CRITICO_SEG = 10


def limiares_pai_mb(limite_total_mb=None):
    """(otimizar_a_partir_de, critico_a_partir_de) em MB de RSS do pai."""
    limite = _numero_positivo(limite_total_mb, LIMITE_RSS_TOTAL_PADRAO_MB)
    return (
        max(0.0, limite - MARGEM_OTIMIZAR_PAI_MB),
        max(0.0, limite - MARGEM_CRITICO_PAI_MB),
    )


def decidir_guarda_pai(rss_pai_mb, limite_total_mb=None):
    """Decisão da guarda do pai: "ok", "otimizar" ou "critico".

    RSS desconhecido não dispara nada (leitura falhou; as travas da fila
    e do monitor continuam valendo).
    """
    try:
        rss = float(rss_pai_mb or 0)
    except (TypeError, ValueError):
        rss = 0.0
    if rss <= 0:
        return "ok"
    limiar_otimizar, limiar_critico = limiares_pai_mb(limite_total_mb)
    if rss >= limiar_critico:
        return "critico"
    if rss >= limiar_otimizar:
        return "otimizar"
    return "ok"


def pode_otimizar_guarda_pai(decisao, decorrido_seg):
    """Throttle da guarda do pai entre reruns.

    "otimizar" respeita o intervalo de 30s para não limpar cache em todo
    rerun. "critico" NÃO espera: na queda de 30/12/2026 20:54 (-03) o
    pai saiu de 1.392,9 MB para 2.871,0 MB em ~32s de reruns (~200 MB
    por rerun copiando os JSONs de anúncios); com throttle no crítico,
    a próxima otimização só viria depois da morte do processo.
    """
    if decisao == "critico":
        return True
    if decisao != "otimizar":
        return False
    try:
        decorrido = float(decorrido_seg)
    except (TypeError, ValueError):
        return True
    return decorrido >= GUARDA_PAI_INTERVALO_OTIMIZAR_SEG


def pode_iniciar_job_background(rss_pai_mb, limite_total_mb=None):
    """Job de fundo adiável (manifesto, limpeza) só inicia fora do crítico.

    Na queda das 20:46 o manifesto pós-login e a limpeza do R2 rodaram
    com o pai acima de 2.500 MB, somando alocação enquanto a fila do OCR
    aguardava. Adiar não perde nada: o job é reagendado no próximo rerun
    ou ciclo, quando houver folga.
    """
    return decidir_guarda_pai(rss_pai_mb, limite_total_mb) != "critico"


def intervalo_otimizacao_fila_seg(rss_pai_mb, limite_total_mb=None):
    """De quanto em quanto tempo a fila otimiza enquanto espera.

    No crítico, otimiza a cada 10s (antes era fixo em 60s — o app morreu
    ~12s depois de entrar na espera, antes da segunda otimização).
    """
    if decidir_guarda_pai(rss_pai_mb, limite_total_mb) == "critico":
        return GUARDA_PAI_INTERVALO_CRITICO_SEG
    return ESPERA_MEMORIA_OTIMIZAR_A_CADA_SEG
