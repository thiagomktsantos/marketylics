import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import funil_uso


def _perfil(uid, email=None, plano="pro"):
    return {
        "user_id": uid,
        "email": email or f"{uid}@exemplo.com",
        "plano": plano,
        "conta_criada_em": "2026-12-20T10:00:00+00:00",
    }


class TestFunilUso(unittest.TestCase):
    def test_empresa_preenchida_ignora_padrao(self):
        self.assertFalse(funil_uso.empresa_preenchida({}))
        self.assertFalse(
            funil_uso.empresa_preenchida(
                {"nome": "", "setor": "Marketing", "instagram": "@", "site": ""}
            )
        )
        self.assertTrue(funil_uso.empresa_preenchida({"nome": "Minha Loja"}))
        self.assertTrue(funil_uso.empresa_preenchida({"instagram": "@minhaloja"}))
        self.assertTrue(funil_uso.empresa_preenchida({"site": "loja.com.br"}))
        self.assertFalse(funil_uso.empresa_preenchida(None))

    def test_funil_completo_e_canais_separados(self):
        perfis = [_perfil("u1"), _perfil("u2"), _perfil("u3")]
        ci = {
            "u1": {
                "minha_empresa": {"nome": "Loja Um"},
                "concorrentes": [{"nome": "A"}, {"nome": "B"}],
            },
            "u2": {"minha_empresa": {"nome": ""}, "concorrentes": []},
            # u3 sem linha lida em ci_dados: desconhecido (RLS), não zero.
        }
        atividades = [
            {"user_id": "u1", "tipo": "coleta_redes", "status": "concluido",
             "criado_em": "2026-12-21T09:00:00+00:00"},
            {"user_id": "u1", "tipo": "coleta_redes", "status": "concluido",
             "criado_em": "2026-12-21T15:00:00+00:00"},
            {"user_id": "u1", "tipo": "coleta_redes", "status": "erro",
             "criado_em": "2026-12-21T18:00:00+00:00"},
            {"user_id": "u1", "tipo": "coleta_ads", "status": "concluido_com_erro",
             "criado_em": "2026-12-22T09:00:00+00:00"},
            {"user_id": "u1", "tipo": "analise_ia", "status": "concluido",
             "criado_em": "2026-12-23T09:00:00+00:00"},
            {"user_id": "u1", "tipo": "analise_ia", "status": "concluido",
             "criado_em": "2026-12-23T11:00:00+00:00"},
            {"user_id": "u1", "tipo": "analise_ia", "status": "concluido",
             "criado_em": "2026-12-23T13:00:00+00:00"},
            # Coleta que falhou não conta como etapa.
            {"user_id": "u2", "tipo": "coleta_ads_google", "status": "erro",
             "criado_em": "2026-12-22T10:00:00+00:00"},
            {"user_id": "u2", "tipo": "coleta_seo", "status": "em_andamento",
             "criado_em": "2026-12-24T10:00:00+00:00"},
        ]
        pdfs = [
            {"user_id": "u1", "criado_em": "2026-12-25T09:00:00+00:00"},
            {"user_id": "u1", "criado_em": "2026-12-25T10:00:00+00:00"},
        ]

        funil = funil_uso.montar_funil(perfis, ci, atividades, pdfs)
        self.assertEqual(funil["total_usuarios"], 3)
        u1, u2, u3 = funil["usuarios"]

        self.assertFalse(all(u1["etapas"].values()))  # faltam google/seo
        self.assertTrue(u1["etapas"]["coleta_redes"])
        self.assertTrue(u1["etapas"]["coleta_meta_ads"])
        self.assertFalse(u1["etapas"]["coleta_google_ads"])
        self.assertFalse(u1["etapas"]["coleta_sites_seo"])
        self.assertTrue(u1["etapas"]["exportacao_pdf"])
        self.assertEqual(u1["qtd_concorrentes"], 2)
        # Quantidades entre parênteses: só concluídas contam (a coleta
        # de redes com erro fica fora); zero nas etapas não feitas.
        self.assertEqual(
            u1["quantidades"],
            {
                "concorrentes": 2,
                "coleta_redes": 2,
                "coleta_meta_ads": 1,
                "coleta_google_ads": 0,
                "coleta_sites_seo": 0,
                "analise_ia": 3,
                "exportacao_pdf": 2,
            },
        )
        self.assertEqual(u2["quantidades"]["coleta_google_ads"], 0)
        self.assertEqual(u2["quantidades"]["coleta_sites_seo"], 0)
        self.assertEqual(u2["quantidades"]["exportacao_pdf"], 0)
        # Sem linha, mas leitura comprovada (u1/u2 lidos): nao preencheu.
        self.assertEqual(u3["quantidades"]["concorrentes"], 0)
        self.assertEqual(u1["ultima_etapa"], "exportacao_pdf")
        self.assertEqual(u1["ultima_atividade"], "2026-12-25")

        self.assertFalse(u2["etapas"]["minha_empresa"])
        self.assertFalse(u2["etapas"]["coleta_google_ads"])
        self.assertFalse(u2["etapas"]["coleta_sites_seo"])
        self.assertEqual(u2["ultima_etapa"], "conta")
        self.assertEqual(u2["ultima_atividade"], "2026-12-24")

        self.assertTrue(u3["etapas"]["conta"])
        self.assertFalse(u3["etapas"]["concorrentes"])
        self.assertEqual(u3["ultima_atividade"], "")

        resumo = {linha["chave"]: linha for linha in funil["resumo"]}
        self.assertEqual(resumo["conta"]["usuarios"], 3)
        self.assertEqual(resumo["minha_empresa"]["usuarios"], 1)
        self.assertAlmostEqual(resumo["minha_empresa"]["pct_total"], 100.0 / 3)
        self.assertAlmostEqual(resumo["minha_empresa"]["pct_anterior"], 100.0 / 3)
        self.assertEqual(resumo["coleta_redes"]["pararam"], 0)
        self.assertEqual(resumo["conta"]["pararam"], 2)
        self.assertEqual(resumo["exportacao_pdf"]["pararam"], 1)

    def test_fonte_indisponivel_vira_desconhecido_nao_zero(self):
        funil = funil_uso.montar_funil([_perfil("u1")], None, None, None)
        usuario = funil["usuarios"][0]
        self.assertTrue(usuario["etapas"]["conta"])
        self.assertIsNone(usuario["etapas"]["minha_empresa"])
        self.assertIsNone(usuario["etapas"]["coleta_redes"])
        self.assertIsNone(usuario["etapas"]["exportacao_pdf"])
        self.assertIsNone(usuario["qtd_concorrentes"])
        # Fonte indisponível: quantidade desconhecida, não zero.
        self.assertTrue(
            all(qtd is None for qtd in usuario["quantidades"].values())
        )
        self.assertEqual(usuario["ultima_etapa"], "conta")
        resumo = {linha["chave"]: linha for linha in funil["resumo"]}
        self.assertEqual(resumo["coleta_redes"]["conhecidos"], 0)
        self.assertIsNone(resumo["coleta_redes"]["pct_total"])
        self.assertEqual(
            funil["fontes"],
            {"ci_dados": False, "ci_dados_parcial": False,
             "atividades": False, "pdf": False},
        )

    def test_sem_linha_ci_eh_desconhecido_nao_zero(self):
        # RLS sem política de admin: a consulta devolve só a linha do
        # próprio admin; os demais somem sem erro. Isso é "?", nunca
        # "não preencheu" (—).
        perfis = [_perfil("admin"), _perfil("teste")]
        ci = {"admin": {"minha_empresa": {"nome": "Loja"},
                        "concorrentes": [{"nome": "A"}]}}
        funil = funil_uso.montar_funil(
            perfis, ci, [], [], admin_user_id="admin")
        admin, teste = funil["usuarios"]
        self.assertTrue(admin["etapas"]["minha_empresa"])
        self.assertIsNone(teste["etapas"]["minha_empresa"])
        self.assertIsNone(teste["etapas"]["concorrentes"])
        self.assertIsNone(teste["qtd_concorrentes"])
        self.assertTrue(funil["fontes"]["ci_dados_parcial"])

    def test_formatar_data(self):
        self.assertEqual(funil_uso.formatar_data("2026-12-25T09:00:00Z"), "25/12/2026")
        self.assertEqual(funil_uso.formatar_data(""), "—")
        self.assertEqual(funil_uso.formatar_data("lixo"), "—")



class TestLeituraCiComprovada(unittest.TestCase):
    def test_sem_linha_com_leitura_comprovada_eh_nao_preencheu(self):
        # Migração rodada: linha de outro usuário foi lida, então
        # quem não tem linha nunca preencheu (—), sem caixa amarela.
        perfis = [_perfil("admin"), _perfil("teste"), _perfil("novo")]
        ci = {
            "admin": {"minha_empresa": {"nome": "Loja"},
                      "concorrentes": [{"nome": "A"}]},
            "teste": {"minha_empresa": {"nome": "Teste"},
                      "concorrentes": [{"nome": "B"}]},
        }
        funil = funil_uso.montar_funil(
            perfis, ci, [], [], admin_user_id="admin")
        novo = funil["usuarios"][2]
        self.assertFalse(novo["etapas"]["minha_empresa"])
        self.assertFalse(novo["etapas"]["concorrentes"])
        self.assertEqual(novo["qtd_concorrentes"], 0)
        self.assertFalse(funil["fontes"]["ci_dados_parcial"])

    def test_atividade_sem_linha_continua_desconhecido(self):
        perfis = [_perfil("admin"), _perfil("teste"), _perfil("sumiu")]
        ci = {"teste": {"minha_empresa": {"nome": "Teste"},
                        "concorrentes": []}}
        atividades = [{"user_id": "sumiu", "tipo": "coleta_redes",
                       "status": "concluido",
                       "criado_em": "2026-12-31T10:00:00Z"}]
        funil = funil_uso.montar_funil(
            perfis, ci, atividades, [], admin_user_id="admin")
        sumiu = funil["usuarios"][2]
        self.assertIsNone(sumiu["etapas"]["minha_empresa"])
        self.assertTrue(funil["fontes"]["ci_dados_parcial"])


if __name__ == "__main__":
    unittest.main()
