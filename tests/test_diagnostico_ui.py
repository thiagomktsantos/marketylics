import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import diagnostico_ui


class TestDiagnosticoUi(unittest.TestCase):
    def test_badge_sites_ignora_insights_de_oportunidades(self):
        analises = [
            {"tipo": "individual"},
            {"tipo": "individual"},
            {"tipo": "geral"},
            {"tipo": "insight_concorrente"},
            {"tipo": "insight_concorrente"},
            {"tipo": "insight_concorrente"},
            {"tipo": "insight_concorrente"},
        ]
        self.assertEqual(diagnostico_ui.contagem_analises_sites(analises), 3)

    def test_base_engajamento_mostra_amostra_formula_e_coleta(self):
        texto = diagnostico_ui.base_engajamento_texto(
            amostra_posts=12,
            ultima_coleta="15/12/2026 16:36",
        )
        self.assertIn("12 publicações", texto)
        self.assertIn("curtidas + comentários", texto)
        self.assertIn("Última coleta: 15/12/2026 16:36", texto)

    def test_base_engajamento_estimado_sem_amostra(self):
        texto = diagnostico_ui.base_engajamento_texto(amostra_posts=0)
        self.assertIn("estimado", texto)
        self.assertIn("não compare", texto)

    def test_propria_empresa_nao_vira_concorrente(self):
        titulo, minha = diagnostico_ui.corrigir_rotulo_titulo_empresa(
            "Concorrente: Ingresso Válido",
            "Ingresso Válido",
        )
        self.assertEqual(titulo, "Minha empresa: Ingresso Válido")
        self.assertTrue(minha)

    def test_concorrente_real_mantem_rotulo(self):
        titulo, minha = diagnostico_ui.corrigir_rotulo_titulo_empresa(
            "Concorrente: Outra Empresa",
            "Ingresso Válido",
        )
        self.assertEqual(titulo, "Concorrente: Outra Empresa")
        self.assertFalse(minha)


if __name__ == "__main__":
    unittest.main()
