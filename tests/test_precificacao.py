import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import precificacao


def _evento(**kwargs):
    base = {
        "user_id": "u1",
        "fornecedor": "apify",
        "servico": "meta_ads",
        "operacao": "coleta_meta_ads",
        "quantidade": 100,
        "custo_usd": 0.10,
        "custo_fonte": "apify_usage_total_usd",
        "status": "sucesso",
        "criado_em": "2027-01-10T12:00:00Z",
    }
    base.update(kwargs)
    return base


COTAS = {
    "free": {"coleta_ads": 5, "coleta_redes": 5, "analise_ia": 5},
    "starter": {"coleta_ads": 30, "coleta_redes": 30, "analise_ia": 40},
    "pro": {"coleta_ads": 150, "coleta_redes": 150, "analise_ia": 200},
    "agencia": {"coleta_ads": None, "coleta_redes": None, "analise_ia": None},
}


class TestPrecificacao(unittest.TestCase):
    def test_classifica_acoes_e_exclui_foto_oficial(self):
        self.assertEqual(precificacao.classificar_evento(_evento()), "coleta_meta")
        self.assertEqual(
            precificacao.classificar_evento(
                _evento(servico="google_ads", operacao="coleta_google_ads")
            ),
            "coleta_google",
        )
        self.assertEqual(
            precificacao.classificar_evento(
                _evento(fornecedor="rapidapi", servico="host", operacao="instagram_feed")
            ),
            "coleta_redes",
        )
        self.assertEqual(
            precificacao.classificar_evento(
                _evento(fornecedor="gemini", servico="gemini-2.5-flash", operacao="Análise")
            ),
            "analise_ia",
        )
        self.assertEqual(
            precificacao.classificar_evento(
                _evento(fornecedor="local", servico="relatorio_pdf", operacao="exportacao_pdf")
            ),
            "exportacao_pdf",
        )
        self.assertIsNone(
            precificacao.classificar_evento(
                _evento(operacao="snapshot_oficial", custo_fonte="snapshot_oficial_manual")
            )
        )

    def test_custo_por_acao_com_contagem_de_atividades(self):
        eventos = [
            _evento(custo_usd=0.30),
            _evento(fornecedor="rapidapi", servico="host", operacao="instagram_feed",
                    quantidade=1, custo_usd=0.02, custo_fonte="estimado_requisicao"),
            _evento(fornecedor="rapidapi", servico="host", operacao="instagram_posts_data",
                    quantidade=1, custo_usd=0.02, custo_fonte="estimado_requisicao"),
            _evento(fornecedor="gemini", servico="gemini-2.5-flash", operacao="Análise",
                    quantidade=1, custo_usd=0.01, custo_fonte="estimado_tokens"),
            _evento(fornecedor="gemini", servico="gemini-2.5-flash", operacao="Análise",
                    quantidade=0, custo_usd=0, custo_fonte="estimado_tokens",
                    status="bloqueado"),
        ]
        contagens = precificacao.contagens_atividades([
            {"tipo": "coleta_redes", "status": "concluido"},
            {"tipo": "coleta_seo", "status": "concluido"},
            {"tipo": "coleta_seo", "status": "concluido_com_erro"},
            {"tipo": "coleta_seo", "status": "erro"},
        ])
        linhas = {l["acao"]: l for l in precificacao.custo_por_acao(eventos, contagens)}
        # Redes: custo das requisições dividido pela coleta concluída.
        self.assertAlmostEqual(linhas["coleta_redes"]["custo_por_acao_usd"], 0.04)
        # Sites: 2 coletas concluídas, sem evento de custo.
        self.assertEqual(linhas["coleta_sites"]["acoes_executadas"], 2)
        self.assertEqual(linhas["coleta_sites"]["custo_por_acao_usd"], 0)
        # IA bloqueada não conta como ação executada.
        self.assertEqual(linhas["analise_ia"]["acoes_executadas"], 1)
        self.assertEqual(linhas["analise_ia"]["bloqueados"], 1)
        # Meta: denominador é o run medido; custo por item também sai.
        self.assertAlmostEqual(linhas["coleta_meta"]["custo_por_acao_usd"], 0.30)
        self.assertAlmostEqual(linhas["coleta_meta"]["custo_por_item_usd"], 0.003)

    def test_contagens_indisponiveis_nao_inventam_zero(self):
        self.assertIsNone(precificacao.contagens_atividades(None))
        linhas = {l["acao"]: l for l in precificacao.custo_por_acao([], None)}
        self.assertIsNone(linhas["coleta_sites"]["acoes_executadas"])
        self.assertIsNone(linhas["coleta_sites"]["custo_por_acao_usd"])

    def test_custo_por_usuario_distribuicao_e_por_plano(self):
        eventos = [
            _evento(user_id="u1", custo_usd=1.0),
            _evento(user_id="u2", custo_usd=3.0),
            _evento(user_id="u3", custo_usd=6.0),
            _evento(user_id="", custo_usd=99.0),
            _evento(user_id="u1", operacao="snapshot_oficial",
                    custo_fonte="snapshot_oficial_manual", custo_usd=50.0),
        ]
        perfis = [
            {"user_id": "u1", "email": "a@x", "plano": "free"},
            {"user_id": "u2", "email": "b@x", "plano": "pro"},
            {"user_id": "u3", "email": "c@x", "plano": "pro"},
            {"user_id": "u4", "email": "d@x", "plano": "pro"},
        ]
        resultado = precificacao.custo_por_usuario(eventos, perfis)
        geral = resultado["geral"]
        self.assertEqual(geral["quantidade"], 3)
        self.assertAlmostEqual(geral["medio_usd"], 10 / 3)
        self.assertAlmostEqual(geral["mediana_usd"], 3.0)
        self.assertAlmostEqual(geral["maior_usd"], 6.0)
        self.assertEqual(resultado["por_plano"]["pro"]["quantidade"], 2)
        self.assertAlmostEqual(resultado["por_plano"]["pro"]["medio_usd"], 4.5)

    def test_fontes_separadas_sem_misturar_foto(self):
        eventos = [
            _evento(custo_usd=2.0),
            _evento(fornecedor="gemini", servico="m", operacao="Análise",
                    custo_usd=1.0, custo_fonte="estimado_tokens"),
            _evento(fornecedor="local", servico="relatorio_pdf",
                    operacao="exportacao_pdf", custo_usd=0, custo_fonte="sem_custo"),
            _evento(operacao="snapshot_oficial",
                    custo_fonte="snapshot_oficial_manual", custo_usd=7.0),
        ]
        fontes = precificacao.resumo_fontes(eventos)
        self.assertAlmostEqual(fontes["medido_fornecedor"]["custo_usd"], 2.0)
        self.assertAlmostEqual(fontes["estimado"]["custo_usd"], 1.0)
        self.assertAlmostEqual(fontes["foto_oficial"]["custo_usd"], 7.0)
        self.assertAlmostEqual(fontes["total_precificacao_usd"], 3.0)

    def test_cota_cheia_faixa_meta_google_e_business_sem_teto(self):
        custos = {
            "coleta_meta": 0.10,
            "coleta_google": 0.20,
            "coleta_redes": 0.04,
            "analise_ia": 0.01,
        }
        linhas = precificacao.custo_cota_cheia(custos, COTAS)
        # FREE: 5 ads + 5 redes (0,20) + 5 IA (0,05).
        self.assertAlmostEqual(linhas["free"]["custo_minimo_usd"], 0.50 + 0.25)
        self.assertAlmostEqual(linhas["free"]["custo_central_usd"], 0.75 + 0.25)
        self.assertAlmostEqual(linhas["free"]["custo_maximo_usd"], 1.00 + 0.25)
        self.assertTrue(linhas["agencia"]["ilimitado"])
        self.assertIsNone(linhas["agencia"]["custo_central_usd"])

    def test_margem_equilibrio_e_preco_minimo(self):
        resultado = precificacao.margem_e_equilibrio(
            preco_brl=100, custo_variavel_brl=40,
            custo_fixo_mensal_brl=600, margem_alvo_pct=50,
        )
        self.assertAlmostEqual(resultado["margem_brl"], 60)
        self.assertAlmostEqual(resultado["margem_pct"], 60)
        self.assertEqual(resultado["assinantes_equilibrio"], 10)
        self.assertAlmostEqual(resultado["preco_minimo_margem_alvo_brl"], 80)

    def test_sem_preco_nao_inventa_margem_nem_equilibrio(self):
        resultado = precificacao.margem_e_equilibrio(
            preco_brl=0, custo_variavel_brl=40, custo_fixo_mensal_brl=600,
        )
        self.assertIsNone(resultado["margem_brl"])
        self.assertIsNone(resultado["assinantes_equilibrio"])

    def test_preco_abaixo_do_custo_sem_equilibrio(self):
        resultado = precificacao.margem_e_equilibrio(
            preco_brl=30, custo_variavel_brl=40, custo_fixo_mensal_brl=600,
        )
        self.assertTrue(resultado["sem_equilibrio"])
        self.assertIsNone(resultado["assinantes_equilibrio"])

    def test_montar_precificacao_completa(self):
        eventos = [
            _evento(user_id="u1", custo_usd=0.50),
            _evento(user_id="u1", servico="google_ads",
                    operacao="coleta_google_ads", custo_usd=0.50),
            _evento(user_id="u2", fornecedor="gemini", servico="m",
                    operacao="Análise", quantidade=1, custo_usd=0.10,
                    custo_fonte="estimado_tokens"),
        ]
        perfis = [
            {"user_id": "u1", "email": "a@x", "plano": "starter"},
            {"user_id": "u2", "email": "b@x", "plano": "agencia"},
        ]
        resultado = precificacao.montar_precificacao(
            eventos, perfis, cotas_por_plano=COTAS,
            precos_brl={"starter": 100}, custo_fixo_mensal_brl=500,
            margem_alvo_pct=70, usd_brl=5.0, contagens={},
        )
        planos = {l["plano"]: l for l in resultado["planos"]}
        self.assertAlmostEqual(resultado["fontes"]["total_precificacao_usd"], 1.10)
        self.assertIsNotNone(planos["starter"]["margem_brl"])
        # BUSINESS ilimitado cai para o p80 observado, dito no cenário.
        self.assertIn("ilimitado", planos["agencia"]["cenario_usado"])
        self.assertIsNone(planos["agencia"]["margem_brl"])

    def test_sem_medicao_nao_vira_zero_disfarcado(self):
        # Coletas no histórico, nenhum evento de custo: custo/ação,
        # cota cheia e margem são desconhecidos (None), não US$ 0.
        contagens = {"coleta_meta": 3, "analise_ia": 2}
        resultado = precificacao.montar_precificacao(
            [], [], cotas_por_plano=COTAS,
            precos_brl={"free": 50}, custo_fixo_mensal_brl=500,
            margem_alvo_pct=70, usd_brl=5.0, contagens=contagens,
        )
        acoes = {l["acao"]: l for l in resultado["acoes"]}
        self.assertEqual(acoes["coleta_meta"]["acoes_executadas"], 3)
        self.assertIsNone(acoes["coleta_meta"]["custo_por_acao_usd"])
        self.assertFalse(acoes["coleta_meta"]["custo_conhecido"])
        planos = {l["plano"]: l for l in resultado["planos"]}
        self.assertIsNone(planos["free"]["cota_cheia"]["custo_central_usd"])
        self.assertIsNone(planos["free"]["custo_variavel_brl"])
        self.assertIsNone(planos["free"]["margem_brl"])
        self.assertIsNone(planos["free"]["preco_minimo_margem_alvo_brl"])
        self.assertFalse(resultado["estado"]["tem_medicao"])
        self.assertTrue(resultado["estado"]["tem_historico"])
        self.assertEqual(resultado["estado"]["atividades_concluidas"], 5)

    def test_historico_ia_estimado_sem_duplicar(self):
        atividades = [
            {"user_id": "u1", "tipo": "analise_ia", "status": "concluido"},
            {"user_id": "u1", "tipo": "analise_ia", "status": "erro"},
            {"user_id": "u2", "tipo": "coleta_ads", "status": "concluido"},
        ]
        eventos = precificacao.eventos_historicos_ia(atividades, 0.01)
        self.assertEqual(len(eventos), 1)
        self.assertEqual(eventos[0]["custo_fonte"], "estimado_historico")
        estado = precificacao.resumo_estado(eventos, {"analise_ia": 1})
        self.assertFalse(estado["tem_medicao"])
        self.assertEqual(estado["eventos_historicos_estimados"], 1)
        resultado = precificacao.montar_precificacao(
            eventos, [{"user_id": "u1", "email": "a@x", "plano": "pro"}],
            cotas_por_plano=COTAS, contagens={"analise_ia": 1},
        )
        acoes = {l["acao"]: l for l in resultado["acoes"]}
        self.assertAlmostEqual(acoes["analise_ia"]["custo_por_acao_usd"], 0.01)
        # Cota cheia parcial: só IA conhecida, dito no cenário.
        planos = {l["plano"]: l for l in resultado["planos"]}
        self.assertTrue(planos["pro"]["cota_cheia"]["parcial"])
        self.assertIn("parcial", planos["pro"]["cenario_usado"])


class TestAbasUsoCustos(unittest.TestCase):
    def test_fornecedores_em_subabas_internas(self):
        app = (Path(__file__).resolve().parents[1] / "app.py").read_text(encoding="utf-8")
        self.assertIn("['Visão geral', 'Precificação', 'Mensal e viabilidade', 'Fornecedores']", app)
        self.assertIn("['Gemini', 'Apify', 'RapidAPI', 'Supabase', 'Cloudflare R2', 'Consulta oficial']", app)
        self.assertNotIn("'Mensal e viabilidade', 'Gemini'", app)

    def test_precificacao_em_reais_como_principal(self):
        app = (Path(__file__).resolve().parents[1] / "app.py").read_text(encoding="utf-8")
        for rotulo in [
            '"Custo total (R$)"', '"Custo/ação (R$)"', '"Custo/item (R$)"',
            '"Custo médio (R$)"', '"Cota cheia mín–máx (R$)"',
            '"Cota cheia central (R$)"', '"Observado médio/p80/maior (R$)"',
            "câmbio US$ 1 = R$",
        ]:
            self.assertIn(rotulo, app)
        for rotulo in ['"Custo total (US$)"', '"Custo/ação (US$)"', '"Custo médio (US$)"']:
            self.assertNotIn(rotulo, app)


if __name__ == "__main__":
    unittest.main()
