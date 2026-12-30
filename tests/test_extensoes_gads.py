import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import extensoes_gads


class TestExtensoesGads(unittest.TestCase):
    def test_fragmentos_dia_juntam_no_travessao(self):
        # Caso real do Dashboard: cada sitelink salvo em duas metades.
        sitelinks = [
            {"titulo": "Dia 5", "descricao": ""},
            {"titulo": "Avenged Sevenfold", "descricao": ""},
            {"titulo": "Dia 11", "descricao": ""},
            {"titulo": "Stray Kids", "descricao": ""},
        ]
        self.assertEqual(
            extensoes_gads.titulos_extensoes(sitelinks),
            ["Dia 5 - Avenged Sevenfold", "Dia 11 - Stray Kids"],
        )

    def test_titulo_inteiro_com_travessao_nao_quebra(self):
        sitelinks = [
            {"titulo": "Iron Maiden – Tour 2026", "descricao": ""},
            {"titulo": "BTS - World Tour Arirang", "descricao": ""},
            {"titulo": "Dia 5 – Avenged Sevenfold", "descricao": ""},
        ]
        self.assertEqual(
            extensoes_gads.titulos_extensoes(sitelinks),
            [
                "Iron Maiden – Tour 2026",
                "BTS - World Tour Arirang",
                "Dia 5 – Avenged Sevenfold",
            ],
        )

    def test_texto_dia_com_travessao_e_titulo_inteiro(self):
        self.assertEqual(
            extensoes_gads.titulos_extensoes(["Dia 5 — Avenged Sevenfold"]),
            ["Dia 5 — Avenged Sevenfold"],
        )

    def test_texto_legado_titulo_descricao(self):
        self.assertEqual(
            extensoes_gads.titulos_extensoes(
                ["Ingressos para Shows — Compre com segurança"]
            ),
            ["Ingressos para Shows"],
        )

    def test_fragmento_terminando_em_travessao_junta(self):
        sitelinks = [
            {"titulo": "Rock in Rio –", "descricao": ""},
            {"titulo": "– Ingressos à Venda", "descricao": "Descrição"},
        ]
        self.assertEqual(
            extensoes_gads.normalizar_sitelinks(sitelinks),
            [{"titulo": "Rock in Rio - Ingressos à Venda",
              "descricao": "Descrição"}],
        )

    def test_extensoes_normais_inalteradas(self):
        sitelinks = [
            {"titulo": "5 Seconds of Summer", "descricao": ""},
            {"titulo": "Vendedor Verificado", "descricao": ""},
            {"titulo": "BTS", "descricao": ""},
        ]
        self.assertEqual(
            extensoes_gads.titulos_extensoes(sitelinks),
            ["5 Seconds of Summer", "Vendedor Verificado", "BTS"],
        )

    def test_dia_sem_seguinte_ou_seguido_de_dia_nao_junta(self):
        self.assertEqual(
            extensoes_gads.titulos_extensoes([{"titulo": "Dia 5"}]),
            ["Dia 5"],
        )
        self.assertEqual(
            extensoes_gads.titulos_extensoes(
                [{"titulo": "Dia 5"}, {"titulo": "Dia 11"}]
            ),
            ["Dia 5", "Dia 11"],
        )

    def test_fragmentos_genericos_juntam_com_inteiro_na_amostra(self):
        # Caso real do Dashboard: um anúncio salvou as metades separadas
        # ("BTS" + "World Tour Arirang") e outro salvou a extensão
        # inteira. As metades viram o item inteiro, sem contar dobrado.
        listas = [
            ["BTS", "World Tour Arirang", "5 Seconds of Summer"],
            ["BTS - World Tour Arirang", "5 Seconds of Summer"],
        ]
        self.assertEqual(
            extensoes_gads.consolidar_fragmentos(listas),
            [
                ["BTS - World Tour Arirang", "5 Seconds of Summer"],
                ["BTS - World Tour Arirang", "5 Seconds of Summer"],
            ],
        )

    def test_metades_com_inteiro_na_mesma_lista_somem(self):
        sitelinks = [
            {"titulo": "BTS", "descricao": ""},
            {"titulo": "World Tour Arirang", "descricao": ""},
            {"titulo": "BTS - World Tour Arirang", "descricao": ""},
            {"titulo": "5 Seconds of Summer", "descricao": ""},
        ]
        self.assertEqual(
            extensoes_gads.titulos_extensoes(sitelinks),
            ["BTS - World Tour Arirang", "5 Seconds of Summer"],
        )

    def test_sem_inteiro_conhecido_nao_junta(self):
        # Sem a extensão inteira na amostra, "BTS" e "World Tour
        # Arirang" podem ser extensões legítimas distintas: não junta.
        listas = [["BTS", "World Tour Arirang"], ["Vendedor Verificado"]]
        self.assertEqual(
            extensoes_gads.consolidar_fragmentos(listas), listas
        )

    def test_metade_sozinha_nao_some(self):
        # Só uma metade no anúncio, mesmo com o inteiro em outro:
        # pode ser extensão legítima ("BTS"), fica como está.
        listas = [["BTS"], ["BTS - World Tour Arirang"]]
        self.assertEqual(
            extensoes_gads.consolidar_fragmentos(listas), listas
        )

    def test_inteiro_com_travessao_longo_reconhece_metades(self):
        listas = [
            ["Iron Maiden", "Tour 2026"],
            ["Iron Maiden – Tour 2026"],
        ]
        self.assertEqual(
            extensoes_gads.consolidar_fragmentos(listas),
            [["Iron Maiden – Tour 2026"], ["Iron Maiden – Tour 2026"]],
        )

    def test_vazio_e_formatos_alternativos(self):
        self.assertEqual(extensoes_gads.titulos_extensoes(None), [])
        self.assertEqual(extensoes_gads.titulos_extensoes([]), [])
        self.assertEqual(
            extensoes_gads.titulos_extensoes(
                [{"title": "  Show   ao Vivo "}, "Texto solto", {"titulo": ""}]
            ),
            ["Show ao Vivo", "Texto solto"],
        )


if __name__ == "__main__":
    unittest.main()
