import os
import sys
import unittest
from datetime import date
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import uso


class TestUsoCustos(unittest.TestCase):
    def test_custo_gemini_separa_cache(self):
        custo = uso.custo_gemini_usd(
            tokens_entrada=1_000_000,
            tokens_saida=1_000_000,
            tokens_cache=500_000,
        )
        # 500k normais * 0,30 + 500k cache * 0,03 + 1M saída * 2,50.
        self.assertAlmostEqual(custo, 0.15 + 0.015 + 2.50)

    def test_extrair_tokens_objeto_e_dict(self):
        resposta = SimpleNamespace(
            usage_metadata=SimpleNamespace(
                prompt_token_count=100,
                candidates_token_count=40,
                thoughts_token_count=10,
                cached_content_token_count=25,
                total_token_count=150,
            )
        )
        self.assertEqual(
            uso.extrair_tokens_gemini(resposta),
            {"entrada": 100, "saida": 50, "cache": 25, "pensamento": 10, "total": 150},
        )
        self.assertEqual(uso.extrair_tokens_gemini({})["total"], 0)

    def test_montar_evento_normaliza(self):
        evento = uso.montar_evento(
            user_id=123,
            fornecedor="desconhecido",
            tokens_entrada=10,
            tokens_saida=5,
            custo_usd=-1,
        )
        self.assertEqual(evento["user_id"], "123")
        self.assertEqual(evento["fornecedor"], "outro")
        self.assertEqual(evento["tokens_total"], 15)
        self.assertEqual(evento["custo_usd"], 0)

    def test_agregar_eventos(self):
        eventos = [
            {
                "user_id": "u1",
                "fornecedor": "gemini",
                "servico": "gemini-2.5-flash",
                "operacao": "Análise",
                "quantidade": 1,
                "tokens_entrada": 100,
                "tokens_saida": 50,
                "tokens_total": 150,
                "custo_usd": 0.01,
                "status": "sucesso",
                "criado_em": "2026-12-17T10:00:00Z",
            },
            {
                "user_id": "u1",
                "fornecedor": "apify",
                "servico": "meta_ads",
                "operacao": "coleta",
                "quantidade": 20,
                "bytes_quantidade": 2048,
                "custo_usd": 0.20,
                "status": "erro",
                "criado_em": "2026-12-17T11:00:00Z",
            },
        ]
        resumo = uso.agregar_eventos(eventos)
        self.assertEqual(resumo["total"]["eventos"], 2)
        self.assertEqual(resumo["total"]["tokens_total"], 150)
        self.assertEqual(resumo["total"]["erros"], 1)
        self.assertAlmostEqual(resumo["total"]["custo_usd"], 0.21)
        self.assertEqual(resumo["por_usuario"][0]["chave"], "u1")
        self.assertEqual(resumo["por_dia"][0]["chave"], "2026-12-17")
        self.assertEqual(resumo["por_mes"][0]["chave"], "2026-12")
        self.assertEqual(resumo["por_mes"][0]["usuarios_ativos"], 1)

    def test_r2_franquias(self):
        self.assertEqual(uso.custo_r2_armazenamento_usd(5_000_000_000), 0)
        self.assertAlmostEqual(
            uso.custo_r2_armazenamento_usd(20_000_000_000), 10 * 0.015
        )
        self.assertEqual(uso.custo_r2_operacoes_usd(500_000, 5_000_000), 0)
        self.assertAlmostEqual(
            uso.custo_r2_operacoes_usd(2_000_000, 20_000_000),
            4.50 + 10 * 0.36,
        )

    def test_periodos(self):
        self.assertEqual(
            uso.periodo_datas("mes_atual", date(2026, 12, 17)),
            ("2026-12-01", "2027-01-01"),
        )
        self.assertEqual(
            uso.periodo_datas("mes_anterior", date(2026, 12, 17)),
            ("2026-11-01", "2026-12-01"),
        )
        self.assertEqual(
            uso.periodo_datas("7_dias", date(2026, 12, 17)),
            ("2026-12-11", "2026-12-18"),
        )

    def test_meses_recentes_e_periodo_mes(self):
        meses = uso.meses_recentes(3, date(2026, 12, 17))
        self.assertEqual([m["chave"] for m in meses], ["2026-12", "2026-11", "2026-10"])
        self.assertEqual(meses[0]["rotulo"], "dez/2026")
        self.assertEqual(uso.periodo_mes("2026-12"), ("2026-12-01", "2027-01-01"))
        self.assertEqual(uso.periodo_mes("2027-02"), ("2027-02-01", "2027-03-01"))

    def test_projecao_linear_mes(self):
        projecao = uso.projecao_linear_mes(17, date(2026, 12, 17))
        self.assertEqual(projecao["dias_decorridos"], 17)
        self.assertEqual(projecao["dias_mes"], 31)
        self.assertAlmostEqual(projecao["projecao"], 31)

    def test_quota_supabase_e_metricas_prometheus(self):
        self.assertAlmostEqual(uso.percentual_uso(0.71, 5), 14.2)
        self.assertEqual(uso.status_quota(14.2), "ok")
        self.assertEqual(uso.status_quota(75), "atenção")
        self.assertEqual(uso.status_quota(95), "crítico")
        texto = """
# HELP node_network_transmit_bytes_total x
node_network_transmit_bytes_total{device="lo"} 100
node_network_transmit_bytes_total{device="eth0"} 1000
node_network_transmit_bytes_total{device="eth1"} 500
pg_database_size_mb{datname="postgres"} 80
outra_metrica 9
"""
        metricas = uso.extrair_metricas_prometheus(
            texto,
            ["node_network_transmit_bytes_total", "pg_database_size_mb"],
        )
        self.assertEqual(metricas["node_network_transmit_bytes_total"], 1500)
        self.assertEqual(metricas["pg_database_size_mb"], 80)

    def test_resumo_rapidapi(self):
        eventos = [
            {
                "fornecedor": "rapidapi",
                "servico": "instagram-looter2.p.rapidapi.com",
                "operacao": "instagram_perfil",
                "status": "sucesso",
                "duracao_ms": 1000,
                "bytes_quantidade": 100,
                "custo_usd": 0.01,
                "criado_em": "2026-12-17T02:00:00Z",
                "metadados": {"rota": "/profile2", "status_http": 200},
            },
            {
                "fornecedor": "rapidapi",
                "servico": "instagram-data21.p.rapidapi.com",
                "operacao": "instagram_posts_data",
                "status": "erro",
                "duracao_ms": 3000,
                "bytes_quantidade": 50,
                "custo_usd": 0.01,
                "criado_em": "2026-12-17T12:00:00Z",
                "metadados": {"rota": "/posts", "status_http": 500},
            },
            {
                "fornecedor": "rapidapi",
                "operacao": "snapshot_oficial",
                "status": "sucesso",
                "criado_em": "2026-12-17T12:00:00Z",
                "metadados": {"chamadas": 95},
            },
        ]
        resumo = uso.resumo_rapidapi(eventos)
        self.assertEqual(resumo["total"]["chamadas"], 2)
        self.assertEqual(resumo["total"]["erros"], 1)
        self.assertEqual(resumo["total"]["taxa_erro_pct"], 50)
        self.assertEqual(resumo["total"]["latencia_media_ms"], 2000)
        self.assertEqual(
            {item["api"] for item in resumo["por_api"]},
            {"Instagram Looter", "Instagram Data"},
        )
        # 02:00 UTC = 23:00 do dia anterior em UTC-3.
        self.assertEqual(resumo["por_dia_api"][0]["dia"], "2026-12-16")

    def test_resumo_apify(self):
        eventos = [
            {
                "fornecedor": "apify", "servico": "meta_ads",
                "operacao": "coleta_meta_ads", "status": "sucesso",
                "quantidade": 100, "custo_usd": 0.075,
                "duracao_ms": 30000, "criado_em": "2026-12-17T12:00:00Z",
                "metadados": {
                    "ator": "curious_coder~facebook-ads-library-scraper",
                    "run_id": "run1", "empresa": "Empresa A",
                },
            },
            {
                "fornecedor": "apify", "servico": "google_ads",
                "operacao": "coleta_google_ads", "status": "erro",
                "quantidade": 0, "custo_usd": 0.01,
                "duracao_ms": 10000, "criado_em": "2026-12-17T13:00:00Z",
                "metadados": {"ator": "automation-lab~google-ads-scraper"},
            },
        ]
        resumo = uso.resumo_apify(eventos)
        self.assertEqual(resumo["total"]["runs"], 2)
        self.assertEqual(resumo["total"]["itens"], 100)
        self.assertEqual(resumo["total"]["taxa_erro_pct"], 50)
        self.assertAlmostEqual(
            resumo["total"]["custo_por_1000_itens_usd"], 0.85
        )
        self.assertEqual(
            {item["ator"] for item in resumo["por_ator"]},
            {"Facebook Ad Library Scraper", "Google Ads Scraper"},
        )
        self.assertEqual(resumo["runs_recentes"][0]["ator"], "Google Ads Scraper")

    def test_cotas_r2_e_uploads(self):
        cotas = uso.cotas_r2(
            bucket_bytes=int(1.01 * 1024 ** 3),
            classe_a=959,
            classe_b=39210,
        )
        percentuais = {
            linha["metrica"]: linha["percentual"]
            for linha in cotas["linhas"]
        }
        self.assertAlmostEqual(percentuais["Bucket Size"], 10.1, places=1)
        self.assertLess(percentuais["Class A Operations"], 0.1)
        self.assertLess(percentuais["Class B Operations"], 0.5)
        self.assertEqual(cotas["custo_total_usd"], 0)
        resumo = uso.resumo_r2_uploads([
            {
                "fornecedor": "cloudflare_r2", "operacao": "upload_midia",
                "quantidade": 3, "bytes_quantidade": 300,
                "custo_usd": 0.001, "status": "sucesso",
            },
            {
                "fornecedor": "cloudflare_r2",
                "operacao": "snapshot_oficial", "quantidade": 1,
            },
        ])
        self.assertEqual(resumo["objetos"], 3)
        self.assertEqual(resumo["bytes"], 300)

    def test_resumo_gemini(self):
        eventos = [
            {
                "fornecedor": "gemini", "servico": "gemini-2.5-flash",
                "operacao": "Análise", "status": "sucesso",
                "tokens_entrada": 1000, "tokens_saida": 500,
                "tokens_total": 1500, "custo_usd": 0.002,
                "duracao_ms": 2000, "criado_em": "2026-12-17T12:00:00Z",
            },
            {
                "fornecedor": "gemini", "servico": "gemini-2.5-flash",
                "operacao": "Análise", "status": "erro",
                "duracao_ms": 1000, "criado_em": "2026-12-17T13:00:00Z",
                "metadados": {"erro_tipo": "ServiceUnavailable"},
            },
            {
                "fornecedor": "gemini", "servico": "gemini-2.5-flash",
                "operacao": "Análise", "status": "bloqueado",
                "criado_em": "2026-12-17T14:00:00Z",
            },
        ]
        resumo = uso.resumo_gemini(eventos)
        self.assertEqual(resumo["total"]["solicitacoes"], 2)
        self.assertEqual(resumo["total"]["bloqueados"], 1)
        self.assertEqual(resumo["total"]["taxa_sucesso_pct"], 50)
        self.assertEqual(resumo["total"]["tokens_entrada"], 1000)
        self.assertEqual(
            resumo["erros_por_tipo"],
            [{"erro": "ServiceUnavailable", "quantidade": 1}],
        )

    def test_dados_enviados_como_foto_inicial(self):
        foto, inicial = uso.snapshot_ou_dados_enviados("gemini", {})
        self.assertTrue(inicial)
        self.assertEqual(foto["tokens_entrada"], 199338)
        self.assertEqual(foto["tokens_saida"], 125353)
        self.assertEqual(foto["solicitacoes"], 45)
        salva, inicial_salva = uso.snapshot_ou_dados_enviados(
            "gemini", {"tokens_entrada": 1}
        )
        self.assertFalse(inicial_salva)
        self.assertEqual(salva["tokens_entrada"], 1)

    def test_visao_mercadologica_planos(self):
        cotas = {
            "free": {"coleta_ads": 5, "coleta_redes": 5, "analise_ia": 5},
            "starter": {"coleta_ads": 30, "coleta_redes": 30, "analise_ia": 40},
            "pro": {"coleta_ads": 150, "coleta_redes": 150, "analise_ia": 200},
            "agencia": {"coleta_ads": None, "coleta_redes": None, "analise_ia": None},
        }
        usuarios = [
            {"email": "a@x", "plano_atual": "pro", "coleta_ads": 3,
             "coleta_redes": 2, "analise_ia": 4, "custo_usd": 0.10},
            {"email": "b@x", "plano_atual": "starter", "coleta_ads": 80,
             "coleta_redes": 10, "analise_ia": 10, "custo_usd": 1.00},
            {"email": "c@x", "plano_atual": "pro", "coleta_ads": 20,
             "coleta_redes": 20, "analise_ia": 30, "custo_usd": 0.50},
        ]
        visao = uso.visao_mercadologica_planos(
            usuarios, cotas, {"starter": 99, "pro": 199}, usd_brl=5.0
        )
        ideais = {u["email"]: u["plano_ideal"] for u in visao["usuarios"]}
        self.assertEqual(ideais, {"a@x": "free", "b@x": "pro", "c@x": "starter"})
        self.assertEqual(visao["precisam_upgrade"], 1)
        self.assertEqual(visao["cabem_menor"], 2)
        starter = [p for p in visao["planos"] if p["plano"] == "starter"][0]
        self.assertEqual(starter["usuarios_ideais"], 1)
        self.assertAlmostEqual(starter["margem_media_brl"], 99 - 0.5 * 5)

    def test_formatacao(self):
        self.assertEqual(uso.formatar_bytes(1_500_000), "1,50 MB")
        self.assertEqual(uso.formatar_numero(1234567), "1.234.567")
        self.assertIn("US$", uso.formatar_usd(0.0012))


if __name__ == "__main__":
    unittest.main()


class TestTokenUsoFundo(unittest.TestCase):
    def test_contexto_do_job_vale_para_o_proprio_usuario(self):
        contexto = {"user_id": "u1", "access_token": "tok-job"}
        self.assertEqual(
            uso.escolher_token_uso(contexto, None, None, "u1"), "tok-job"
        )

    def test_nunca_usa_token_de_outra_conta(self):
        contexto = {"user_id": "u2", "access_token": "tok-outro"}
        self.assertIsNone(uso.escolher_token_uso(contexto, "u2", "tok-outro", "u1"))
        self.assertIsNone(uso.escolher_token_uso(None, "u2", "tok-outro", "u1"))

    def test_sessao_corrente_do_mesmo_usuario(self):
        self.assertEqual(
            uso.escolher_token_uso(None, "u1", "tok-sessao", "u1"), "tok-sessao"
        )

    def test_cabecalhos_rest_com_token_do_usuario(self):
        cabecalhos = uso.cabecalhos_uso_rest("anon", "tok")
        self.assertEqual(cabecalhos["apikey"], "anon")
        self.assertEqual(cabecalhos["Authorization"], "Bearer tok")


class TestPrecoRapidapiPadrao(unittest.TestCase):
    def test_padrao_um_milesimo_por_requisicao(self):
        # Definido por Thiago em 2026-12-31: US$ 0,001/requisição.
        self.assertEqual(uso.PRECOS_PADRAO["rapidapi_requisicao_usd"], 0.001)
        self.assertEqual(
            uso.precos_com_sobreposicao({})["rapidapi_requisicao_usd"], 0.001
        )
        # Secret continua podendo sobrescrever.
        self.assertEqual(
            uso.precos_com_sobreposicao(
                {"rapidapi_requisicao_usd": "0.002"}
            )["rapidapi_requisicao_usd"],
            0.002,
        )
