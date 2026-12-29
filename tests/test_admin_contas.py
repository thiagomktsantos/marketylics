import unittest

import admin_contas


class PodeGerenciarContaTest(unittest.TestCase):
    def test_usuario_comum_pode(self):
        pode, motivo = admin_contas.pode_gerenciar_conta(
            "admin-1", {"user_id": "user-2", "is_admin": False}
        )
        self.assertTrue(pode)
        self.assertEqual(motivo, "")

    def test_nao_pode_a_si_mesmo(self):
        pode, motivo = admin_contas.pode_gerenciar_conta(
            "admin-1", {"user_id": "admin-1", "is_admin": True}
        )
        self.assertFalse(pode)
        self.assertIn("própria conta", motivo)

    def test_nao_pode_outro_admin(self):
        pode, motivo = admin_contas.pode_gerenciar_conta(
            "admin-1", {"user_id": "admin-2", "is_admin": True}
        )
        self.assertFalse(pode)
        self.assertIn("remova o Admin", motivo)

    def test_sem_identificacao(self):
        self.assertFalse(admin_contas.pode_gerenciar_conta("", {"user_id": "x"})[0])
        self.assertFalse(admin_contas.pode_gerenciar_conta("a", {})[0])
        self.assertFalse(admin_contas.pode_gerenciar_conta("a", None)[0])


class ConfirmacaoExclusaoTest(unittest.TestCase):
    def test_email_exato(self):
        self.assertTrue(
            admin_contas.confirmacao_exclusao_valida(
                "contato@fitia.fit", "contato@fitia.fit"
            )
        )

    def test_ignora_maiusculas_e_espacos(self):
        self.assertTrue(
            admin_contas.confirmacao_exclusao_valida(
                "contato@fitia.fit", "  Contato@Fitia.FIT "
            )
        )

    def test_email_diferente_ou_vazio(self):
        self.assertFalse(
            admin_contas.confirmacao_exclusao_valida("a@b.com", "outro@b.com")
        )
        self.assertFalse(admin_contas.confirmacao_exclusao_valida("a@b.com", ""))
        self.assertFalse(admin_contas.confirmacao_exclusao_valida("", ""))


if __name__ == "__main__":
    unittest.main()
