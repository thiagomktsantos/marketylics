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


class TestAlteracoesPerfisAdmin(unittest.TestCase):
    ORIGEM = [
        {"user_id": "u1", "email": "um@exemplo.com", "plano": "pro", "is_admin": True},
        {"user_id": "u2", "email": "dois@exemplo.com", "plano": "free", "is_admin": False},
        {"user_id": "u3", "email": "tres@exemplo.com", "plano": "agencia", "is_admin": False},
    ]

    def _grade(self, **mudancas):
        linhas = [
            {"user_id": "u1", "Plano": "PRO", "Admin": True},
            {"user_id": "u2", "Plano": "FREE", "Admin": False},
            {"user_id": "u3", "Plano": "BUSINESS", "Admin": False},
        ]
        for linha in linhas:
            linha.update(mudancas.get(linha["user_id"], {}))
        return linhas

    def test_sem_mudanca_retorna_vazio(self):
        self.assertEqual(planos.alteracoes_perfis_admin(self.ORIGEM, self._grade()), [])

    def test_mudanca_de_plano(self):
        alteracoes = planos.alteracoes_perfis_admin(
            self.ORIGEM, self._grade(u2={"Plano": "STARTER"})
        )
        self.assertEqual(
            alteracoes,
            [{"user_id": "u2", "email": "dois@exemplo.com",
              "plano": "starter", "is_admin": False}],
        )

    def test_mudanca_de_admin(self):
        alteracoes = planos.alteracoes_perfis_admin(
            self.ORIGEM, self._grade(u1={"Admin": False}, u3={"Admin": True})
        )
        self.assertEqual([a["user_id"] for a in alteracoes], ["u1", "u3"])
        self.assertFalse(alteracoes[0]["is_admin"])
        self.assertTrue(alteracoes[1]["is_admin"])
        # Plano inalterado acompanha a linha (update grava os dois campos).
        self.assertEqual(alteracoes[1]["plano"], "agencia")

    def test_label_business_vira_agencia(self):
        alteracoes = planos.alteracoes_perfis_admin(
            self.ORIGEM, self._grade(u2={"Plano": "BUSINESS"})
        )
        self.assertEqual(alteracoes[0]["plano"], "agencia")
        # Nome interno também é aceito.
        alteracoes = planos.alteracoes_perfis_admin(
            self.ORIGEM, self._grade(u2={"Plano": "agencia"})
        )
        self.assertEqual(alteracoes[0]["plano"], "agencia")

    def test_linha_desconhecida_e_valor_invalido_sao_ignorados(self):
        grade = self._grade(
            u2={"Plano": "PREMIUM"},          # label inválido: não grava
            u3={"Admin": "talvez"},           # admin inválido: não grava
        )
        grade.append({"user_id": "fantasma", "Plano": "PRO", "Admin": True})
        grade.append({"Plano": "PRO", "Admin": True})  # sem user_id
        self.assertEqual(planos.alteracoes_perfis_admin(self.ORIGEM, grade), [])

    def test_duplicado_vale_a_primeira_ocorrencia(self):
        grade = self._grade(u2={"Plano": "PRO"})
        grade.append({"user_id": "u2", "Plano": "BUSINESS", "Admin": True})
        alteracoes = planos.alteracoes_perfis_admin(self.ORIGEM, grade)
        self.assertEqual(len(alteracoes), 1)
        self.assertEqual(alteracoes[0]["plano"], "pro")


class TestFormatarDataConta(unittest.TestCase):
    def test_timestamp_iso_vira_data_brasileira(self):
        self.assertEqual(
            planos.formatar_data_conta("2025-08-03T14:22:10.123456+00:00"),
            "03/08/2025",
        )

    def test_ausente_ou_invalida_nao_inventa_data(self):
        for valor in (None, "", "ontem", "2026-13-01", "2026-12-99"):
            self.assertEqual(planos.formatar_data_conta(valor), "—")


if __name__ == "__main__":
    unittest.main()
