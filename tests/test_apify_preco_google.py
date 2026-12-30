import os
import sys
import unittest
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import uso


class TestPrecoGoogleAdsApify(unittest.TestCase):
    def test_preco_antes_da_virada_e_antigo(self):
        for dia in (date(2026, 12, 30), date(2027, 1, 1), date(2027, 1, 13)):
            preco = uso.preco_google_ads_apify(dia)
            self.assertEqual(preco["por_1000_anuncios_usd"], 1.30)
            self.assertEqual(preco["inicio_execucao_usd"], 0.005)

    def test_preco_no_dia_da_virada_e_depois_e_novo(self):
        for dia in (date(2027, 1, 14), date(2027, 1, 31), date(2027, 2, 1)):
            preco = uso.preco_google_ads_apify(dia)
            self.assertEqual(preco["por_1000_anuncios_usd"], 1.40)
            self.assertEqual(preco["inicio_execucao_usd"], 0.00005)

    def test_estimativa_por_coleta_bate_com_anotacao(self):
        # Tabela da anotação de 30/12/2026 (e-mail da Apify).
        casos = [
            (50, 0.070, 0.07005),
            (100, 0.135, 0.14005),
            (500, 0.655, 0.70005),
            (1000, 1.305, 1.40005),
        ]
        for anuncios, antigo, novo in casos:
            self.assertAlmostEqual(
                uso.custo_estimado_coleta_google_ads_apify(
                    anuncios, date(2027, 1, 13)
                ),
                antigo,
            )
            self.assertAlmostEqual(
                uso.custo_estimado_coleta_google_ads_apify(
                    anuncios, date(2027, 1, 14)
                ),
                novo,
            )

    def test_janeiro_dividido_na_virada(self):
        # 1 coleta/dia de 100 anúncios durante janeiro/2027 inteiro:
        # 13 dias no preço antigo, 18 no novo.
        estimativa = uso.estimar_custo_google_ads_apify_periodo(
            anuncios_por_execucao=100,
            execucoes_por_dia=1,
            inicio=date(2027, 1, 1),
            fim_exclusivo=date(2027, 2, 1),
        )
        self.assertEqual(estimativa["dias_preco_antigo"], 13)
        self.assertEqual(estimativa["dias_preco_novo"], 18)
        self.assertAlmostEqual(
            estimativa["custo_preco_antigo_usd"], 13 * 0.135
        )
        self.assertAlmostEqual(
            estimativa["custo_preco_novo_usd"], 18 * 0.14005
        )
        self.assertAlmostEqual(
            estimativa["custo_total_usd"],
            estimativa["custo_preco_antigo_usd"]
            + estimativa["custo_preco_novo_usd"],
        )

    def test_periodo_antes_da_virada_nao_usa_preco_novo(self):
        estimativa = uso.estimar_custo_google_ads_apify_periodo(
            anuncios_por_execucao=1000,
            execucoes_por_dia=2,
            inicio=date(2026, 12, 1),
            fim_exclusivo=date(2027, 1, 1),
        )
        self.assertEqual(estimativa["dias_preco_novo"], 0)
        self.assertEqual(estimativa["custo_preco_novo_usd"], 0.0)

    def test_data_texto_iso_e_fuso_local(self):
        # 14/01 01:00 UTC ainda é 13/01 22:00 em Fortaleza: preço antigo.
        preco = uso.preco_google_ads_apify("2027-01-14T01:00:00+00:00")
        self.assertEqual(preco["por_1000_anuncios_usd"], 1.30)
        preco = uso.preco_google_ads_apify("2027-01-14")
        self.assertEqual(preco["por_1000_anuncios_usd"], 1.40)


if __name__ == "__main__":
    unittest.main()
