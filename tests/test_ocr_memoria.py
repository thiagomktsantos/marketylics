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
        self.assertTrue(ocr_memoria.pode_iniciar_worker(1900.0)[0])
        self.assertFalse(ocr_memoria.pode_iniciar_worker(1900.1)[0])

    def test_rss_desconhecido_nao_bloqueia(self):
        self.assertTrue(ocr_memoria.pode_iniciar_worker(0)[0])
        self.assertTrue(ocr_memoria.pode_iniciar_worker(None)[0])

    def test_limite_configuravel(self):
        self.assertTrue(
            ocr_memoria.pode_iniciar_worker(2346.0, limite_total_mb=3400)[0]
        )
        # Valor inválido cai no padrão.
        self.assertFalse(
            ocr_memoria.pode_iniciar_worker(2346.0, limite_total_mb="x")[0]
        )


class TestTotalAcimaDoLimite(unittest.TestCase):
    def test_caso_da_queda_corta_antes(self):
        # Última linha do log: pai 2.486 + filho 523 = 3.009 MB.
        self.assertTrue(ocr_memoria.total_acima_do_limite(2486.3, 523.2, 0.0))
        # Já cortaria bem antes, ao cruzar 2.600 MB.
        self.assertTrue(ocr_memoria.total_acima_do_limite(2346.0, 344.4, 0.0))

    def test_total_normal_nao_corta(self):
        self.assertFalse(ocr_memoria.total_acima_do_limite(1200.0, 625.0, 0.0))

    def test_filho_desconhecido_conta_zero(self):
        self.assertFalse(ocr_memoria.total_acima_do_limite(1200.0, -1.0, 0.0))
        self.assertFalse(ocr_memoria.total_acima_do_limite(0, 5000.0, 0.0))


if __name__ == "__main__":
    unittest.main()
