import unittest

import fornecedores_oficiais as fo


class _Resp:
    def __init__(self, dados, ok=True, status_code=200):
        self._dados = dados
        self.ok = ok
        self.status_code = status_code
        self.content = b"{}"

    def json(self):
        return self._dados


class TestFornecedoresOficiais(unittest.TestCase):
    def test_cache(self):
        self.assertTrue(fo.deve_atualizar(None, 1000))
        self.assertFalse(fo.deve_atualizar(1000, 1000 + 60))
        self.assertTrue(fo.deve_atualizar(1000, 1000 + 900))

    def test_apify_direto(self):
        def get(url, headers=None, timeout=None):
            if "usage/monthly" in url:
                return _Resp({"data": {"totalUsageCreditsUsd": 1.5}})
            if "limits" in url:
                return _Resp({"data": {"maxMonthlyUsageUsd": 5}})
            return _Resp({"data": {"items": [
                {"id": "r1", "actId": "a1", "status": "SUCCEEDED",
                 "startedAt": "2026-12-31", "usageTotalUsd": 0.2}]}})
        r = fo.consultar_apify("tok", get)
        self.assertTrue(r["disponivel"])
        self.assertEqual(r["total_usd"], 1.5)
        self.assertEqual(r["limite_credito_usd"], 5)
        self.assertEqual(r["runs_recentes"][0]["custo_usd"], 0.2)
        self.assertFalse(fo.consultar_apify("", get)["disponivel"])

    def test_gemini_sem_uso_agregado(self):
        r = fo.consultar_gemini(
            "k", lambda url, headers=None, timeout=None: _Resp(
                {"models": [{"name": "models/gemini-2.5-flash"}]}))
        self.assertTrue(r["disponivel"])
        self.assertIsNone(r["uso_agregado"])

    def test_rapidapi_quota_e_reconciliacao(self):
        eventos = [
            {"fornecedor": "rapidapi", "servico": "h1",
             "criado_em": "2026-12-30",
             "metadados": {"quota": {"x-ratelimit-remaining": "9"}}},
            {"fornecedor": "rapidapi", "servico": "h1",
             "criado_em": "2026-12-31",
             "metadados": {"quota": {"x-ratelimit-remaining": "7"}}},
        ]
        quota = fo.rapidapi_quota_recente(eventos)
        self.assertEqual(quota[0]["quota"]["x-ratelimit-remaining"], "7")
        rec = fo.reconciliar(2.0, 1.5)
        self.assertEqual(rec["diferenca_usd"], 0.5)
        self.assertIsNone(fo.reconciliar(None, 1.5)["diferenca_usd"])


if __name__ == "__main__":
    unittest.main()
