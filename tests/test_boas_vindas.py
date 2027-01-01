import unittest

import boas_vindas


def dados(empresa="", concorrentes=None):
    return {
        "minha_empresa": {"nome": empresa},
        "concorrentes": concorrentes or [],
    }


COMPLETO = dados(empresa="Minha Loja", concorrentes=[{"nome": "Rival"}])
COLETA = [{"tipo": "coleta_redes", "status": "concluido"}]
ANALISE = [{"tipo": "analise_ia", "status": "concluido"}]


class TestEtapas(unittest.TestCase):
    def test_quatro_etapas_na_ordem(self):
        self.assertEqual(
            [e["rotulo"] for e in boas_vindas.ETAPAS],
            ["01", "02", "03", "04"],
        )

    def test_etapa1_sem_empresa(self):
        etapa = boas_vindas.etapa_pendente(dados(), [])
        self.assertEqual(etapa["numero"], 1)
        self.assertEqual(etapa["pagina"], "home")

    def test_etapa2_sem_concorrente(self):
        etapa = boas_vindas.etapa_pendente(dados(empresa="Loja"), [])
        self.assertEqual(etapa["numero"], 2)
        self.assertEqual(etapa["titulo"], "Quase lá")

    def test_etapa3_sem_coletas(self):
        etapa = boas_vindas.etapa_pendente(COMPLETO, [])
        self.assertEqual(etapa["numero"], 3)

    def test_etapa4_sem_analises(self):
        etapa = boas_vindas.etapa_pendente(COMPLETO, COLETA)
        self.assertEqual(etapa["numero"], 4)

    def test_completou_tudo_nao_ve(self):
        self.assertIsNone(
            boas_vindas.etapa_pendente(COMPLETO, COLETA + ANALISE)
        )
        self.assertFalse(
            boas_vindas.deve_mostrar({}, COMPLETO, COLETA + ANALISE)
        )

    def test_coleta_com_erro_nao_conta(self):
        atividades = [{"tipo": "coleta_ads", "status": "erro"}]
        self.assertEqual(
            boas_vindas.etapa_pendente(COMPLETO, atividades)["numero"], 3
        )

    def test_sem_leitura_nao_cobra_03_04(self):
        self.assertIsNone(boas_vindas.etapa_pendente(COMPLETO, None))
        self.assertFalse(boas_vindas.deve_mostrar({}, COMPLETO, None))

    def test_dispensa_so_naquela_etapa(self):
        metadata = {boas_vindas.CHAVE_DISPENSAS_ETAPAS: [1]}
        self.assertFalse(boas_vindas.deve_mostrar(metadata, dados(), []))
        # Próxima etapa pendente aparece no próximo login.
        self.assertTrue(
            boas_vindas.deve_mostrar(metadata, dados(empresa="Loja"), [])
        )

    def test_dispensa_antiga_cobre_01_02(self):
        metadata = {boas_vindas.CHAVE_DISPENSA: True}
        self.assertFalse(boas_vindas.deve_mostrar(metadata, dados(), []))
        self.assertTrue(boas_vindas.deve_mostrar(metadata, COMPLETO, []))


class TestTextoPoucosPassos(unittest.TestCase):
    def test_faixa_explica_poucos_passos_sem_contagem(self):
        texto = boas_vindas.TEXTO_POUCOS_PASSOS
        self.assertIn("poucos passos", texto)
        self.assertIn("análises", texto)
        self.assertNotIn("de 04", texto)
        self.assertNotIn("Etapa", texto)


class TestHtmlPassos(unittest.TestCase):
    def test_contagem_horizontal_com_os_quatro_nomes(self):
        html = boas_vindas.html_passos(1)
        # 1-Empresa, 2-Concorrência, 3-Coleta, 4-Análise lado a lado.
        self.assertIn("display:flex;align-items:flex-start", html)
        posicoes = [
            html.index(nome)
            for nome in ("Empresa", "Concorrência", "Coleta", "Análise")
        ]
        self.assertEqual(posicoes, sorted(posicoes))

    def test_texto_so_da_etapa_atual(self):
        html = boas_vindas.html_passos(2)
        self.assertIn(boas_vindas.ETAPAS[1]["chamada"], html)
        self.assertIn(boas_vindas.ETAPAS[1]["descricao"], html)
        self.assertNotIn(boas_vindas.ETAPAS[0]["chamada"], html)
        self.assertNotIn(boas_vindas.ETAPAS[2]["chamada"], html)

    def test_atual_destacada_e_pendentes_apagadas(self):
        html = boas_vindas.html_passos(2)
        # Concluída com check, atual em degradê/fundo gelo,
        # pendentes apagadas.
        self.assertIn("✓", html)
        self.assertIn("linear-gradient(135deg,#2563eb,#16a34a)", html)
        self.assertIn("background:#eef4fb", html)
        self.assertEqual(html.count("opacity:0.65"), 2)


if __name__ == "__main__":
    unittest.main()
