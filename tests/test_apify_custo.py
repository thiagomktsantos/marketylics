import os
import sys
import unittest
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import apify_custo


def _estado():
    return {
        "usage_total_usd": 0,
        "usage": {},
        "stats": {},
        "charged_event_counts": {},
    }


def _relogio_falso():
    relogio = {"agora": 0.0}

    def dormir(segundos):
        relogio["agora"] += segundos

    return relogio, dormir, lambda: relogio["agora"]


class TestAguardarCustoFinal(unittest.TestCase):
    def test_coleta_rapida_espera_custo_aparecer_e_estabilizar(self):
        # Caso real de 01/01/2027: Google concluiu antes de a Apify
        # lançar o custo; as primeiras leituras vêm zeradas.
        leituras = iter([
            {"usageTotalUsd": 0},
            {"usageTotalUsd": 0},
            {"usageTotalUsd": 0.0154, "chargedEventCounts": {"ad": 8}},
            {"usageTotalUsd": 0.0154, "chargedEventCounts": {"ad": 8}},
        ])
        estado = _estado()
        relogio, dormir, agora = _relogio_falso()
        releituras = apify_custo.aguardar_custo_final(
            lambda: next(leituras), estado, dormir=dormir, agora=agora
        )
        self.assertEqual(releituras, 4)
        self.assertAlmostEqual(estado["usage_total_usd"], 0.0154)
        self.assertEqual(estado["charged_event_counts"], {"ad": 8})
        self.assertLessEqual(relogio["agora"], apify_custo.ESPERA_MAXIMA_CUSTO_SEG)

    def test_custo_subindo_continua_relendo_ate_estabilizar(self):
        leituras = iter([
            {"usageTotalUsd": 0.0002},
            {"usageTotalUsd": 0.0011},
            {"usageTotalUsd": 0.0011},
        ])
        estado = _estado()
        _relogio, dormir, agora = _relogio_falso()
        apify_custo.aguardar_custo_final(
            lambda: next(leituras), estado, dormir=dormir, agora=agora
        )
        self.assertAlmostEqual(estado["usage_total_usd"], 0.0011)

    def test_teto_de_espera_nao_trava_coleta_sem_custo(self):
        estado = _estado()
        relogio, dormir, agora = _relogio_falso()
        apify_custo.aguardar_custo_final(
            lambda: {"usageTotalUsd": 0}, estado,
            espera_maxima_seg=45, intervalo_seg=3,
            dormir=dormir, agora=agora,
        )
        self.assertEqual(estado["usage_total_usd"], 0)
        self.assertLessEqual(relogio["agora"], 45)

    def test_falha_de_leitura_nao_quebra_nem_trava(self):
        def ler():
            raise RuntimeError("rede")

        estado = _estado()
        relogio, dormir, agora = _relogio_falso()
        releituras = apify_custo.aguardar_custo_final(
            ler, estado, dormir=dormir, agora=agora
        )
        self.assertEqual(releituras, 0)
        self.assertLess(relogio["agora"], apify_custo.ESPERA_MAXIMA_CUSTO_SEG)

    def test_custo_nunca_anda_para_tras(self):
        estado = _estado()
        apify_custo.atualizar_estado_custo(estado, {"usageTotalUsd": 0.01})
        apify_custo.atualizar_estado_custo(estado, {"usageTotalUsd": 0})
        self.assertAlmostEqual(estado["usage_total_usd"], 0.01)


class TestDecidirCustoEvento(unittest.TestCase):
    def test_medido_positivo_e_o_custo_do_evento(self):
        custo, fonte = apify_custo.decidir_custo_evento("google_ads", 8, 0.0154)
        self.assertAlmostEqual(custo, 0.0154)
        self.assertEqual(fonte, "apify_usage_total_usd")

    def test_google_zero_com_anuncios_vira_estimado_pela_tabela(self):
        custo, fonte = apify_custo.decidir_custo_evento(
            "google_ads", 8, 0, quando=date(2027, 1, 1)
        )
        # 8 x US$ 1,30/1.000 + US$ 0,005 de início (preço até 13/01).
        self.assertAlmostEqual(custo, 0.0154)
        self.assertEqual(fonte, "estimado_tabela_apify")

    def test_meta_zero_com_anuncios_vira_estimado_pela_tabela(self):
        custo, fonte = apify_custo.decidir_custo_evento("meta_ads", 35, 0)
        self.assertAlmostEqual(custo, 35 / 1000 * 0.75)
        self.assertEqual(fonte, "estimado_tabela_apify")

    def test_sem_run_nao_finge_medicao(self):
        custo, fonte = apify_custo.decidir_custo_evento(
            "google_ads", 0, 0, tem_run=False
        )
        self.assertEqual(custo, 0)
        self.assertEqual(fonte, "sem_custo")


if __name__ == "__main__":
    unittest.main()
