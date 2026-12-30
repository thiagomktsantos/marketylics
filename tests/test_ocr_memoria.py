import unittest

import ocr_memoria


class TestPodeIniciarWorker(unittest.TestCase):
    def test_caso_da_queda_bloqueia(self):
        # Log de 30/12/2026: pai em 2.346 MB ao chamar o worker.
        pode, motivo = ocr_memoria.pode_iniciar_worker(2346.0)
        self.assertFalse(pode)
        self.assertIn("Refazer", motivo)

    def test_pai_leve_libera(self):
        pode, motivo = ocr_memoria.pode_iniciar_worker(420.0)
        self.assertTrue(pode)
        self.assertEqual(motivo, "")

    def test_limite_exato_libera_e_acima_bloqueia(self):
        # Limite 2.750 - reserva do worker 1.250 = pai até 1.500 MB.
        self.assertTrue(ocr_memoria.pode_iniciar_worker(1500.0)[0])
        self.assertFalse(ocr_memoria.pode_iniciar_worker(1500.1)[0])

    def test_caso_refazer_espera_em_vez_de_matar_no_meio(self):
        # Refazer de 30/12/2026: pai em 1.591 MB foi liberado com a
        # reserva antiga (700) e o worker, que bateu 1.106 MB ao carregar
        # o modelo, foi encerrado pelo monitor (total 2.689 MB) sem
        # processar o anúncio. Com a reserva realista, esse pai espera
        # na fila otimizando; já o total observado não corta mais.
        self.assertFalse(ocr_memoria.pode_iniciar_worker(1591.0)[0])
        self.assertEqual(
            ocr_memoria.decidir_espera_memoria(1591.0, decorrido_seg=0),
            "esperar",
        )
        self.assertFalse(
            ocr_memoria.total_acima_do_limite(1583.4, 1106.0, 0.0)
        )
        self.assertFalse(
            ocr_memoria.total_acima_do_limite(1504.3, 1171.1, 0.0)
        )

    def test_rss_desconhecido_nao_bloqueia(self):
        self.assertTrue(ocr_memoria.pode_iniciar_worker(0)[0])
        self.assertTrue(ocr_memoria.pode_iniciar_worker(None)[0])

    def test_limite_configuravel(self):
        self.assertTrue(
            ocr_memoria.pode_iniciar_worker(2346.0, limite_total_mb=3700)[0]
        )
        # Valor inválido cai no padrão.
        self.assertFalse(
            ocr_memoria.pode_iniciar_worker(2346.0, limite_total_mb="x")[0]
        )


class TestTotalAcimaDoLimite(unittest.TestCase):
    def test_caso_da_queda_corta_antes(self):
        # Última linha do log: pai 2.486 + filho 523 = 3.009 MB.
        self.assertTrue(ocr_memoria.total_acima_do_limite(2486.3, 523.2, 0.0))
        # Já cortaria bem antes, ao cruzar 2.750 MB.
        self.assertTrue(ocr_memoria.total_acima_do_limite(2346.0, 500.0, 0.0))

    def test_total_normal_nao_corta(self):
        self.assertFalse(ocr_memoria.total_acima_do_limite(1200.0, 625.0, 0.0))

    def test_filho_desconhecido_conta_zero(self):
        self.assertFalse(ocr_memoria.total_acima_do_limite(1200.0, -1.0, 0.0))
        self.assertFalse(ocr_memoria.total_acima_do_limite(0, 5000.0, 0.0))


if __name__ == "__main__":
    unittest.main()


class TestDecidirEsperaMemoria(unittest.TestCase):
    def test_caso_da_queda_espera_em_vez_de_recusar(self):
        # Log de 30/12/2026: pai em 2.346 MB — espera na fila otimizando.
        self.assertEqual(
            ocr_memoria.decidir_espera_memoria(2346.0, decorrido_seg=0),
            "esperar",
        )
        self.assertEqual(
            ocr_memoria.decidir_espera_memoria(2346.0, decorrido_seg=600),
            "esperar",
        )

    def test_apos_otimizar_e_baixar_libera(self):
        # Memória baixou para caber pai + reserva (1.250) no limite (2.750).
        self.assertEqual(
            ocr_memoria.decidir_espera_memoria(1500.0, decorrido_seg=120),
            "liberar",
        )
        self.assertEqual(
            ocr_memoria.decidir_espera_memoria(420.0, decorrido_seg=0),
            "liberar",
        )

    def test_desiste_so_apos_tempo_maximo(self):
        self.assertEqual(
            ocr_memoria.decidir_espera_memoria(2346.0, decorrido_seg=900),
            "desistir",
        )
        self.assertEqual(
            ocr_memoria.decidir_espera_memoria(
                2346.0, decorrido_seg=61, espera_max_seg=60
            ),
            "desistir",
        )
        # Valor inválido de espera máxima cai no padrão de 15 min.
        self.assertEqual(
            ocr_memoria.decidir_espera_memoria(
                2346.0, decorrido_seg=61, espera_max_seg="x"
            ),
            "esperar",
        )

    def test_rss_desconhecido_libera(self):
        self.assertEqual(
            ocr_memoria.decidir_espera_memoria(0, decorrido_seg=9999),
            "liberar",
        )

    def test_mensagens_da_espera(self):
        # Memória é detalhe interno: o usuário vê só o status genérico da
        # fila, sem números; os MB ficam no log.
        aguardando = ocr_memoria.mensagem_aguardando_memoria(
            2346.0, decorrido_seg=120
        )
        self.assertEqual(
            aguardando,
            "Aguardando a vez na fila global de processamento.",
        )
        esgotada = ocr_memoria.mensagem_espera_memoria_esgotada(2346.0)
        self.assertIn("Refazer", esgotada)
        for texto in (
            aguardando,
            esgotada,
            ocr_memoria.mensagem_memoria_alta(2346.0),
            ocr_memoria.mensagem_interrompido_por_memoria(3009.0),
        ):
            self.assertNotIn("memória", texto.lower())
            self.assertNotIn("MB", texto)
            self.assertNotIn("2346", texto)
            self.assertNotIn("3009", texto)


class TestGuardaPai(unittest.TestCase):
    def test_caso_da_queda_pai_critico_sem_worker(self):
        # Log de 30/12/2026 20:46 UTC: fila do OCR aguardando com o pai
        # em 2.293,7 MB (worker nunca subiu); 10s depois o pai estava em
        # 2.538,7 MB e o processo morreu sem traceback. Antes, na mesma
        # sessão, o pai bateu 2.816,3 MB sem ação pesada rodando.
        for rss in (2293.7, 2538.7, 2816.3):
            self.assertEqual(ocr_memoria.decidir_guarda_pai(rss), "critico")
            self.assertFalse(ocr_memoria.pode_iniciar_job_background(rss))
            self.assertEqual(
                ocr_memoria.intervalo_otimizacao_fila_seg(rss), 10
            )

    def test_limiares_e_faixas(self):
        self.assertEqual(ocr_memoria.limiares_pai_mb(), (1700.0, 2200.0))
        self.assertEqual(ocr_memoria.decidir_guarda_pai(420.0), "ok")
        self.assertEqual(ocr_memoria.decidir_guarda_pai(1699.9), "ok")
        self.assertEqual(ocr_memoria.decidir_guarda_pai(1700.0), "otimizar")
        self.assertEqual(ocr_memoria.decidir_guarda_pai(2199.9), "otimizar")
        self.assertEqual(ocr_memoria.decidir_guarda_pai(2200.0), "critico")
        self.assertTrue(ocr_memoria.pode_iniciar_job_background(1900.0))
        self.assertEqual(
            ocr_memoria.intervalo_otimizacao_fila_seg(1900.0),
            ocr_memoria.ESPERA_MEMORIA_OTIMIZAR_A_CADA_SEG,
        )

    def test_rss_desconhecido_nao_dispara(self):
        self.assertEqual(ocr_memoria.decidir_guarda_pai(0), "ok")
        self.assertEqual(ocr_memoria.decidir_guarda_pai(None), "ok")
        self.assertTrue(ocr_memoria.pode_iniciar_job_background(0))


class TestGuardaPaiThrottle(unittest.TestCase):
    def test_critico_nao_espera_throttle(self):
        # Queda de 30/12/2026 20:54 (-03): pai de 1.392,9 MB a
        # 2.871,0 MB em ~32s de reruns, sem nova atuacao da guarda
        # apos a primeira (1.931,1 -> 938,4 MB). No critico, otimiza
        # mesmo que a ultima otimizacao tenha sido agora.
        self.assertTrue(ocr_memoria.pode_otimizar_guarda_pai("critico", 0))
        self.assertTrue(ocr_memoria.pode_otimizar_guarda_pai("critico", 5))
        self.assertTrue(ocr_memoria.pode_otimizar_guarda_pai("critico", None))

    def test_otimizar_respeita_intervalo(self):
        self.assertFalse(ocr_memoria.pode_otimizar_guarda_pai("otimizar", 0))
        self.assertFalse(ocr_memoria.pode_otimizar_guarda_pai("otimizar", 29.9))
        self.assertTrue(ocr_memoria.pode_otimizar_guarda_pai("otimizar", 30))
        self.assertTrue(ocr_memoria.pode_otimizar_guarda_pai("otimizar", None))

    def test_ok_nunca_otimiza(self):
        self.assertFalse(ocr_memoria.pode_otimizar_guarda_pai("ok", 9999))
