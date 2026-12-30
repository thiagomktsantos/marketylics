import unittest

import detalhe_erro_midia


class TestAdIdDoErro(unittest.TestCase):
    def test_ad_id_gravado_no_item(self):
        item = {"id": "midia-1", "ad_id": "CR10671761770730749953"}
        self.assertEqual(
            detalhe_erro_midia.ad_id_do_erro(item), "CR10671761770730749953"
        )

    def test_deriva_da_origem_captura_visual(self):
        # Erro já salvo antes desta correção: sem ad_id, com a origem do print.
        item = {
            "id": "cd97866c-f2c0-46a1-9697-625fb6aa1399",
            "etapa": "subprocesso_ocr",
            "url_origem": (
                "captura_visual:CR10671761770730749953:"
                "4d618e0c05e55d41a9aad60b56f2b3014e79cf6230523faf9e674efa886f9605"
            ),
        }
        self.assertEqual(
            detalhe_erro_midia.ad_id_do_erro(item), "CR10671761770730749953"
        )

    def test_ad_id_tem_preferencia_sobre_origem(self):
        item = {
            "ad_id": "CR111",
            "url_origem": "captura_visual:CR222:hash",
        }
        self.assertEqual(detalhe_erro_midia.ad_id_do_erro(item), "CR111")

    def test_sem_evidencia_devolve_vazio(self):
        self.assertEqual(detalhe_erro_midia.ad_id_do_erro({}), "")
        self.assertEqual(
            detalhe_erro_midia.ad_id_do_erro(
                {"url_origem": "https://exemplo.com/imagem.jpg"}
            ),
            "",
        )
        self.assertEqual(
            detalhe_erro_midia.ad_id_do_erro({"url_origem": "captura_visual:"}),
            "",
        )
        self.assertEqual(detalhe_erro_midia.ad_id_do_erro(None), "")


if __name__ == "__main__":
    unittest.main()


class TestOrientacaoDoErro(unittest.TestCase):
    def test_erro_comum_manda_refazer(self):
        item = {"etapa": "subprocesso_ocr", "erro": "O OCR foi interrompido."}
        self.assertIn("Refazer", detalhe_erro_midia.orientacao_do_erro(item))

    def test_sem_imagem_manda_recoletar(self):
        item = {"etapa": "worker_externo", "erro": "url_cdn ausente"}
        self.assertIn("Colete", detalhe_erro_midia.orientacao_do_erro(item))

    def test_sem_detalhe_tecnico(self):
        for item in ({}, None, {"etapa": "gravacao_banco", "erro": "x"}):
            texto = detalhe_erro_midia.orientacao_do_erro(item)
            self.assertNotIn("CDN", texto)
            self.assertNotIn("origem", texto.lower())
