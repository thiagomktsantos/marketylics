"""Testes das regras puras de planos (não importam o app)."""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import planos


class TestPlanos(unittest.TestCase):
    def test_normalizar_plano(self):
        self.assertEqual(planos.normalizar_plano("PRO"), "pro")
        self.assertEqual(planos.normalizar_plano(" agencia "), "agencia")
        self.assertEqual(planos.normalizar_plano("inexistente"), "pro")
        self.assertEqual(planos.normalizar_plano(None, padrao="free"), "free")
        self.assertEqual(planos.normalizar_plano(None, padrao="x"), "pro")

    def test_limite_concorrentes(self):
        self.assertTrue(planos.pode_adicionar_concorrente("free", 0)[0])
        permitido, motivo = planos.pode_adicionar_concorrente("free", 1)
        self.assertFalse(permitido)
        self.assertIn("upgrade", motivo)
        # Acima do limite (plano rebaixado): continua bloqueado para novo.
        self.assertFalse(planos.pode_adicionar_concorrente("starter", 9)[0])
        self.assertTrue(planos.pode_adicionar_concorrente("agencia", 999)[0])

    def test_cota_midias(self):
        self.assertFalse(planos.pode_baixar_midia("free", 0))
        self.assertTrue(planos.pode_baixar_midia("starter", 49))
        self.assertFalse(planos.pode_baixar_midia("starter", 50))
        self.assertTrue(planos.pode_baixar_midia("agencia", None))
        # Contagem falhou (None): fail closed para plano com limite.
        self.assertFalse(planos.pode_baixar_midia("pro", None))

    def test_admin_emails(self):
        valor = "Admin@Exemplo.com, outro@exemplo.com; terceiro@exemplo.com"
        self.assertTrue(planos.eh_admin_email("admin@exemplo.com", valor))
        self.assertTrue(planos.eh_admin_email("TERCEIRO@exemplo.com", [valor]))
        self.assertFalse(planos.eh_admin_email("ninguem@exemplo.com", valor))
        self.assertFalse(planos.eh_admin_email("", valor))
        self.assertEqual(planos.parse_admin_emails(None), set())

    def test_resumo_contagem(self):
        perfis = [
            {"plano": "pro"}, {"plano": "pro"}, {"plano": "free"},
            {"plano": "agencia"}, {"plano": "estranho"}, {},
        ]
        contagem = planos.resumo_contagem_planos(perfis)
        self.assertEqual(contagem["pro"], 2)
        self.assertEqual(contagem["free"], 3)
        self.assertEqual(contagem["agencia"], 1)
        self.assertEqual(sum(contagem.values()), len(perfis))


if __name__ == "__main__":
    unittest.main()
