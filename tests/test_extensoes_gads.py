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

    def test_fileira_de_pilulas_separa_no_vao_pequeno(self):
        # Caso real BuyTicket Brasil: pílulas de 36px, texto de 14px,
        # vão vazio de 8px entre elas. Com o mínimo antigo as pílulas
        # fundiam num bloco só.
        gap = extensoes_gads.gap_minimo_fileira_botoes(36, 14)
        xs = list(range(16, 228)) + list(range(236, 380))
        self.assertEqual(
            extensoes_gads.grupos_de_colunas(xs, gap),
            [(16, 227), (236, 379)],
        )
        # Banda de texto comum mantém mínimo acima do espaço entre
        # palavras.
        self.assertGreaterEqual(
            extensoes_gads.gap_minimo_fileira_botoes(18, 14), 14
        )

    def test_limiar_vaos_nao_quebra_no_vao_da_palavra_perdida(self):
        # Vãos de palavra ~5px, vão do "Ed" perdido ~28px, vão entre
        # botões ~44px: só o vão entre botões pode separar.
        limiar = extensoes_gads.limiar_vaos_relacionados([5, 4, 6, 28, 44])
        self.assertGreater(limiar, 28)
        self.assertLessEqual(limiar, 44)
        # Termos relacionados com dois separadores parecidos: os dois
        # vãos separam.
        self.assertEqual(
            extensoes_gads.limiar_vaos_relacionados([5, 24, 5, 30]), 24
        )
        self.assertIsNone(
            extensoes_gads.limiar_vaos_relacionados([5, 5, 5])
        )

    def test_texto_recuperado_so_caixa_com_centro_no_vao(self):
        # Releitura do vão do "Ed" com margem: pedaços dos vizinhos
        # têm centro fora do vão e não entram.
        caixas = [
            (180, 230, "Ingressos"),
            (238, 254, "Ed"),
            (262, 300, "Sheeran"),
        ]
        self.assertEqual(
            extensoes_gads.selecionar_texto_intervalo(caixas, 230, 262),
            "Ed",
        )
        # Domínio truncado: o ".com/" recuperado vira "com".
        self.assertEqual(
            extensoes_gads.selecionar_texto_intervalo(
                [(56, 196, "www.buyticketbrasil"), (197, 224, ".com/")],
                196, 224,
            ),
            "com",
        )
        self.assertEqual(
            extensoes_gads.selecionar_texto_intervalo(
                [(0, 40, "PalavraLonga")], 0, 40
            ),
            "",
        )

    def test_ed_no_meio_do_botao_cortado_caixa_fundida(self):
        # Geometria medida na imagem real (380px): "Ingressos" em
        # 253-316, "Ed" inteiro em 324-338, "Shee" em 346-378
        # (botão cortado na borda). O vão entre as caixas vizinhas é
        # 316-346 e a releitura com margem dos dois lados volta
        # fundida com os vizinhos — antes a caixa inteira era
        # rejeitada (longa demais / centro fora do vão) e o sitelink
        # saía "Ingressos Shee", sem o "Ed".
        for caixas in (
            [(306, 356, "os Ed Sh")],
            [(324, 378, "Ed Shee")],
            [(253, 338, "Ingressos Ed")],
            [(253, 378, "Ingressos Ed Shee")],
            # Pedaços dos vizinhos encostando no vão não podem
            # contaminar a caixa limpa do "Ed".
            [(303, 318, "s"), (324, 338, "Ed"), (344, 352, "S")],
        ):
            self.assertEqual(
                extensoes_gads.selecionar_texto_intervalo(
                    caixas, 316, 346
                ),
                "Ed",
                caixas,
            )
        # Sem palavra curta dentro do vão, nada é inventado: caixa
        # fundida só com os vizinhos não recupera texto nenhum.
        self.assertEqual(
            extensoes_gads.selecionar_texto_intervalo(
                [(253, 378, "Ingressos Shee")], 316, 346
            ),
            "",
        )

    def test_fragmentos_buyticket_completam_com_evidencia_da_amostra(self):
        listas = [
            ["Sheeran em São Paulo", "Ingressos", "Shee"],
            ["Ed Sheeran em São Paulo", "Ingressos Ed Sheeran"],
        ]
        self.assertEqual(
            extensoes_gads.consolidar_fragmentos(listas),
            [
                ["Ed Sheeran em São Paulo", "Ingressos Ed Sheeran"],
                ["Ed Sheeran em São Paulo", "Ingressos Ed Sheeran"],
            ],
        )

    def test_fragmentos_sem_evidencia_ficam_como_lidos(self):
        listas = [["Sheeran em São Paulo", "Ingressos", "Shee"]]
        self.assertEqual(
            extensoes_gads.consolidar_fragmentos(listas), listas
        )

    def test_dominio_truncado_completa_com_tld_da_amostra(self):
        self.assertEqual(
            extensoes_gads.completar_dominio_truncado(
                "www.buyticketbrasil/",
                ["BuyTicket Brasil\nwww.buyticketbrasil.com/"],
            ),
            "www.buyticketbrasil.com/",
        )
        # Sem evidência, ou com TLD ambíguo, não inventa.
        self.assertEqual(
            extensoes_gads.completar_dominio_truncado(
                "www.buyticketbrasil/", []
            ),
            "www.buyticketbrasil/",
        )
        self.assertEqual(
            extensoes_gads.completar_dominio_truncado(
                "www.buyticketbrasil/",
                ["www.buyticketbrasil.com/", "www.buyticketbrasil.com.br/"],
            ),
            "www.buyticketbrasil/",
        )
        # Domínio já completo não muda.
        self.assertEqual(
            extensoes_gads.completar_dominio_truncado(
                "www.buyticketbrasil.com/", []
            ),
            "www.buyticketbrasil.com/",
        )

    def test_consolidar_ocr_amostra_buyticket(self):
        estruturados = [
            {
                "url_exibida": "BuyTicket Brasil\nwww.buyticketbrasil/",
                "sitelinks": [
                    {"titulo": "Sheeran em São Paulo", "descricao": ""},
                    {"titulo": "Ingressos", "descricao": ""},
                    {"titulo": "Shee", "descricao": ""},
                ],
            },
            {
                "url_exibida": "www.buyticketbrasil.com/",
                "sitelinks": [
                    {"titulo": "Ed Sheeran em São Paulo", "descricao": ""},
                    {"titulo": "Ingressos Ed Sheeran", "descricao": ""},
                ],
            },
        ]
        resultado = extensoes_gads.consolidar_ocr_amostra(estruturados)
        self.assertEqual(
            resultado[0]["url_exibida"],
            "BuyTicket Brasil\nwww.buyticketbrasil.com/",
        )
        self.assertEqual(
            [s["titulo"] for s in resultado[0]["sitelinks"]],
            ["Ed Sheeran em São Paulo", "Ingressos Ed Sheeran"],
        )
        # Originais intactos.
        self.assertEqual(
            estruturados[0]["url_exibida"],
            "BuyTicket Brasil\nwww.buyticketbrasil/",
        )

    def test_contador_sitelinks_ocultos_removido(self):
        # Caso real Funbuynet: "+3" é contador da interface do Google
        # (mais sitelinks ocultos), não texto do anúncio. Idem "+1".
        sitelinks = [
            {"titulo": "Quero Vender Meu Ingresso +3", "descricao": ""},
            {"titulo": "Comprar Ingresso +1", "descricao": ""},
        ]
        self.assertEqual(
            extensoes_gads.titulos_extensoes(sitelinks),
            ["Quero Vender Meu Ingresso", "Comprar Ingresso"],
        )
        # Já salvo, em texto e na consolidação da amostra.
        self.assertEqual(
            extensoes_gads.titulos_extensoes(
                ["Quero Vender Meu Ingresso +3"]
            ),
            ["Quero Vender Meu Ingresso"],
        )
        self.assertEqual(
            extensoes_gads.consolidar_fragmentos(
                [["Quero Vender Meu Ingresso +3"], ["Comprar +1"]]
            ),
            [["Quero Vender Meu Ingresso"], ["Comprar"]],
        )

    def test_sem_contador_e_mais_no_meio_ficam(self):
        sitelinks = [
            {"titulo": "Quero Vender Meu Ingresso", "descricao": ""},
            {"titulo": "Compre 2 + 1 grátis", "descricao": ""},
            {"titulo": "Show 18+", "descricao": ""},
        ]
        self.assertEqual(
            extensoes_gads.titulos_extensoes(sitelinks),
            [
                "Quero Vender Meu Ingresso",
                "Compre 2 + 1 grátis",
                "Show 18+",
            ],
        )

    def test_titulo_so_contador_some(self):
        self.assertEqual(
            extensoes_gads.titulos_extensoes(
                [{"titulo": "+3", "descricao": ""}]
            ),
            [],
        )


if __name__ == "__main__":
    unittest.main()
