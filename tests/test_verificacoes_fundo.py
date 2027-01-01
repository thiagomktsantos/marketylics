import unittest

import verificacoes_fundo as vf


class TestVerificacoesFundo(unittest.TestCase):
    def test_conta_nova_sem_dados_nao_roda(self):
        dados = {
            "minha_empresa": {"nome": "", "setor": "Marketing"},
            "concorrentes": [],
            "ads_cache": {},
        }
        self.assertFalse(vf.deve_rodar_por_dados(dados))
        self.assertFalse(vf.deve_rodar_por_dados({}))
        self.assertFalse(vf.deve_rodar_por_dados(None))

    def test_empresa_cadastrada_roda(self):
        dados = {"minha_empresa": {"nome": "Kedu"}, "concorrentes": []}
        self.assertTrue(vf.deve_rodar_por_dados(dados))

    def test_concorrente_cadastrado_roda(self):
        dados = {
            "minha_empresa": {"nome": ""},
            "concorrentes": [{"nome": "Rival"}],
        }
        self.assertTrue(vf.deve_rodar_por_dados(dados))

    def test_anuncio_coletado_roda_mesmo_sem_cadastro(self):
        dados = {
            "minha_empresa": {"nome": ""},
            "concorrentes": [],
            "ads_cache": {"Rival": {"data": [{"id": "1"}]}},
        }
        self.assertTrue(vf.deve_rodar_por_dados(dados))

    def test_cache_vazio_nao_roda(self):
        dados = {
            "minha_empresa": {"nome": "  "},
            "concorrentes": [{"nome": ""}],
            "ads_cache": {"Rival": {"data": []}},
        }
        self.assertFalse(vf.deve_rodar_por_dados(dados))

    def test_decidir_pela_consulta(self):
        self.assertFalse(vf.decidir(True, False, False))
        self.assertTrue(vf.decidir(True, True, False))
        self.assertTrue(vf.decidir(True, False, True))

    def test_falha_de_consulta_roda_como_antes(self):
        self.assertTrue(vf.decidir(False, False, False))


if __name__ == "__main__":
    unittest.main()
