import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import tabelas_admin


class TestTabelasAdmin(unittest.TestCase):
    def test_cabecalho_escuro_e_linhas_horizontais(self):
        html_tabela = tabelas_admin.tabela_html(
            ["E-mail", "Empresa"],
            [["a@exemplo.com", "✓ (2)"], ["b@exemplo.com", "—"]],
        )
        self.assertIn("background:#16283f", html_tabela)
        self.assertIn("border-bottom:1px solid #d9dee7", html_tabela)
        self.assertIn("border:1px solid #e6eaf0", html_tabela)
        self.assertIn("<th", html_tabela)
        self.assertIn("a@exemplo.com", html_tabela)

    def test_padrao_refinado_da_tabela_de_usuarios(self):
        # Mesmo padrão da tabela de Usuários refeita (PR #100):
        # fonte 12px nas linhas e 14px no cabeçalho, divisória
        # vertical contínua #e6eaf0 entre as colunas (não na
        # última), dado centrado verticalmente e última linha
        # sem borda inferior (a moldura fecha).
        html_tabela = tabelas_admin.tabela_html(
            ["Plano", "Usuários", "Extra"],
            [["FREE", 1, 2], ["PRO", 3, 4]],
        )
        self.assertIn("font-size:12px;color:#1f2937", html_tabela)
        self.assertIn("font-size:14px", tabelas_admin.ESTILO_TH)
        self.assertIn("font-size:12px", tabelas_admin.ESTILO_TD)
        self.assertIn("vertical-align:middle", tabelas_admin.ESTILO_TD)
        # 2 colunas com divisória vertical x 2 linhas.
        self.assertEqual(
            html_tabela.count("border-right:1px solid #e6eaf0"), 4
        )
        self.assertIn("border-right", tabelas_admin.ESTILO_TD)
        self.assertNotIn("border-right", tabelas_admin.ESTILO_TD_ULTIMA)
        # Só a última linha perde a borda inferior (3 células).
        self.assertEqual(html_tabela.count("border-bottom:none"), 3)
        # Sem margem: a padrão do Streamlit deixava uma faixa
        # vazia embaixo da última linha, dentro da moldura.
        self.assertIn("border-collapse:collapse;margin:0", html_tabela)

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

    def test_cabecalho_quebra_em_duas_linhas(self):
        # Tabela larga (Custo por ação, captura 2026-12-31): título
        # quebra em duas linhas, nunca espremido/cortado.
        self.assertIn("white-space:normal", tabelas_admin.ESTILO_TH)
        self.assertIn("white-space:normal", tabelas_admin.ESTILO_TH_ULTIMA)
        self.assertNotIn("nowrap", tabelas_admin.ESTILO_TH)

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


class TestVisualUsoCustos(unittest.TestCase):
    def test_zebra_e_numeros_alinhados(self):
        html_tabela = tabelas_admin.tabela_html(["A"], [[1], [2], [3]])
        self.assertIn("background:#f6f9fc", html_tabela)
        self.assertIn("tabular-nums", html_tabela)
        self.assertIn("border-radius:12px", html_tabela)

    def test_css_visual_escopado_no_uso_e_custos(self):
        from pathlib import Path

        app = Path(__file__).resolve().parents[1].joinpath("app.py").read_text(
            encoding="utf-8", errors="ignore"
        )
        for trecho in (
            ".st-key-admin_uso_abas div[data-testid=\"stMetric\"]",
            "border-radius: 999px",
            ".st-key-admin_uso_abas h3",
            "stMetricValue",
        ):
            self.assertIn(trecho, app)
