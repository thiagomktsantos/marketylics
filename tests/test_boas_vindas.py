import unittest

import boas_vindas


def dados(empresa="", concorrentes=None):
    return {
        "minha_empresa": {"nome": empresa},
        "concorrentes": concorrentes or [],
    }


class TestBoasVindas(unittest.TestCase):
    def test_tres_passos_do_site(self):
        self.assertEqual(len(boas_vindas.PASSOS), 3)
        self.assertEqual(
            boas_vindas.PASSOS[0]["titulo"],
            "Cadastre sua empresa e os concorrentes",
        )
        self.assertEqual(
            boas_vindas.PASSOS[2]["titulo"],
            "Gere análises competitivas com IA",
        )

    def test_usuario_novo_ve_o_modal(self):
        self.assertTrue(boas_vindas.deve_mostrar({}, dados()))
        self.assertTrue(boas_vindas.deve_mostrar(None, None))

    def test_sem_concorrente_ainda_ve(self):
        self.assertTrue(
            boas_vindas.deve_mostrar({}, dados(empresa="Minha Loja"))
        )

    def test_comeco_completo_nao_ve(self):
        completo = dados(
            empresa="Minha Loja", concorrentes=[{"nome": "Rival"}]
        )
        self.assertFalse(boas_vindas.deve_mostrar({}, completo))
        self.assertTrue(boas_vindas.passo1_concluido(completo))

    def test_dispensado_nao_volta(self):
        metadata = {boas_vindas.CHAVE_DISPENSA: True}
        self.assertFalse(boas_vindas.deve_mostrar(metadata, dados()))

    def test_concorrente_sem_nome_nao_conta(self):
        self.assertFalse(
            boas_vindas.comeco_completo(
                dados(empresa="Minha Loja", concorrentes=[{"nome": "  "}])
            )
        )

    def test_proximo_passo(self):
        self.assertEqual(
            boas_vindas.proximo_passo(dados()),
            ("home", "Cadastrar minha empresa"),
        )
        self.assertEqual(
            boas_vindas.proximo_passo(dados(empresa="Minha Loja")),
            ("cad", "Cadastrar concorrentes"),
        )


if __name__ == "__main__":
    unittest.main()
