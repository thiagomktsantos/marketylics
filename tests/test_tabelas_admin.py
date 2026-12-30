import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import tabelas_admin


class TestTabelasAdmin(unittest.TestCase):
    def test_cabecalho_escuro_e_linhas_horizontais(self):
        html_tabela = tabelas_admin.tabela_html(
            ["E-mail", "Empresa"],
            [["a@exemplo.com", "✓ (2)"]],
        )
        self.assertIn("background:#16283f", html_tabela)
        self.assertIn("border-bottom:1px solid #d9dee7", html_tabela)
        self.assertIn("border:1px solid #e6eaf0", html_tabela)
        self.assertIn("<th", html_tabela)
        self.assertIn("a@exemplo.com", html_tabela)

    def test_divisoria_branca_entre_colunas_do_cabecalho(self):
        html_tabela = tabelas_admin.tabela_html(
            ["Plano", "Usuários", "Extra"],
            [["FREE", 1, 2]],
        )
        # Divisória entre as colunas, não na última (a moldura fecha).
        self.assertEqual(
            html_tabela.count("border-right:1px solid rgba(255,255,255,0.28)"),
            2,
        )
        self.assertIn("border-right", tabelas_admin.ESTILO_TH)
        self.assertNotIn("border-right", tabelas_admin.ESTILO_TH_ULTIMA)

    def test_escapa_valores_e_vazio_vira_traco(self):
        html_tabela = tabelas_admin.tabela_html(
            ["<b>Coluna</b>"],
            [["<script>alert(1)</script>"], [None], [""], [float("nan")]],
        )
        self.assertNotIn("<script>", html_tabela)
        self.assertIn("&lt;script&gt;", html_tabela)
        self.assertEqual(html_tabela.count("—"), 3)

    def test_altura_max_fixa_cabecalho(self):
        html_tabela = tabelas_admin.tabela_html(["A"], [[1]], altura_max=640)
        self.assertIn("max-height:640px", html_tabela)
        self.assertIn("position:sticky", html_tabela)

    def test_colunas_e_linhas_uniao_de_chaves(self):
        colunas, linhas = tabelas_admin.colunas_e_linhas(
            [{"Dia": "2026-12-29", "Eventos": 3}, {"Dia": "2026-12-30", "Erros": 1}]
        )
        self.assertEqual(colunas, ["Dia", "Eventos", "Erros"])
        self.assertEqual(
            linhas,
            [["2026-12-29", 3, None], ["2026-12-30", None, 1]],
        )
        self.assertEqual(tabelas_admin.colunas_e_linhas([]), ([], []))


if __name__ == "__main__":
    unittest.main()
