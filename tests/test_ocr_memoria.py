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
