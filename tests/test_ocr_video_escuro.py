"""Anúncio vertical de fundo escuro com vídeo no meio (Funbuynet).

Formato: logo/nome da empresa no topo, título grande, miniatura de
vídeo com play no meio, descrição embaixo e barra "Abrir" no rodapé.
O texto de dentro da miniatura ("Comprar ou Vender Ingressos" sobre os
ingressos e os números do bilhete) é da mídia, não do anúncio.
"""

import pathlib
import unittest

import extensoes_gads as eg

RAIZ = pathlib.Path(__file__).resolve().parent.parent


def _caixa(texto, x0, x1, y0, y1):
    return {"texto": texto, "x0": x0, "x1": x1, "y0": y0, "y1": y1}


# Geometria medida na captura real (640x1136).
CAIXAS_FUNBUYNET = [
    _caixa("Funbuynet", 45, 110, 78, 96),
    _caixa("Garanta Já o Seu Lugar", 42, 565, 198, 240),
    _caixa("Comprar ou", 205, 400, 385, 420),
    _caixa("Vender Ingressos", 205, 505, 428, 462),
    _caixa("3 8 3 39 8 88", 300, 520, 490, 530),
    _caixa("Compre e venda bilhetes para", 170, 530, 612, 642),
    _caixa("todos os eventos do mundo.", 170, 500, 652, 682),
    _caixa("Abrir", 42, 115, 1072, 1102),
]
REGIAO_VIDEO = (330, 570, 170, 560)  # y_min, y_max, x_min, x_max


class EstruturarVideoEscuroTest(unittest.TestCase):
    def test_caso_funbuynet(self):
        resultado = eg.estruturar_anuncio_video_escuro(
            CAIXAS_FUNBUYNET, 640, 1136,
            empresa="Funbuynet", regiao_video=REGIAO_VIDEO,
        )
        self.assertIsNotNone(resultado)
        # Empresa como cabeçalho: é o que mostra o globo no card.
        self.assertEqual(resultado["url_exibida"], "Funbuynet")
        self.assertEqual(resultado["titulo"], "Garanta Já o Seu Lugar")
        self.assertEqual(
            resultado["descricao"],
            "Compre e venda bilhetes para todos os eventos do mundo.",
        )
        # "Abrir" é o CTA, não texto solto.
        self.assertEqual(resultado["cta"], "Abrir")
        # Texto de dentro do vídeo não entra em nenhum campo.
        campos = " ".join(
            str(resultado[campo])
            for campo in ("titulo", "descricao", "cta", "url_exibida")
        )
        self.assertNotIn("Comprar ou", campos)
        self.assertNotIn("Vender Ingressos", campos)
        self.assertNotIn("39", campos)

    def test_sem_regiao_video_nao_classifica(self):
        self.assertIsNone(eg.estruturar_anuncio_video_escuro(
            CAIXAS_FUNBUYNET, 640, 1136, empresa="Funbuynet",
        ))

    def test_sem_cta_no_rodape_nao_classifica(self):
        caixas = [c for c in CAIXAS_FUNBUYNET if c["texto"] != "Abrir"]
        self.assertIsNone(eg.estruturar_anuncio_video_escuro(
            caixas, 640, 1136, empresa="Funbuynet",
            regiao_video=REGIAO_VIDEO,
        ))

    def test_anuncio_horizontal_nao_classifica(self):
        self.assertIsNone(eg.estruturar_anuncio_video_escuro(
            CAIXAS_FUNBUYNET, 1136, 640, empresa="Funbuynet",
            regiao_video=REGIAO_VIDEO,
        ))


class LimparSalvoTest(unittest.TestCase):
    def test_caso_salvo_funbuynet(self):
        salvo = {
            "titulo": "Funbuynet",
            "descricao": (
                "Garanta Já o Seu Lugar Comprar ou 4 Vender Ir 'essos "
                "3 8 3 39 8 88 Compre e venda bilhetes para todos os "
                "eventos do mundo. Abrir"
            ),
            "url_exibida": "",
            "cta": "",
            "sitelinks": [],
        }
        limpo = eg.limpar_ocr_video_escuro_salvo(salvo)
        self.assertEqual(limpo["url_exibida"], "Funbuynet")
        self.assertEqual(limpo["titulo"], "Garanta Já o Seu Lugar")
        self.assertEqual(
            limpo["descricao"],
            "Compre e venda bilhetes para todos os eventos do mundo.",
        )
        self.assertEqual(limpo["cta"], "Abrir")

    def test_descricao_comum_nao_muda(self):
        salvo = {
            "titulo": "Compre Seu Ingresso Aqui",
            "descricao": "Ingressos originais. Compre ou venda ingressos.",
            "url_exibida": "Funbuynet\nwww.funbuynet.com.br/",
            "cta": "",
            "sitelinks": [],
        }
        self.assertEqual(eg.limpar_ocr_video_escuro_salvo(salvo), salvo)

    def test_numeros_legitimos_nao_somem_sem_evidencia(self):
        # Preço/parcelas na descrição, sem CTA final nem empresa no
        # título: não reorganiza nada.
        salvo = {
            "titulo": "Show Ao Vivo",
            "descricao": "Pague em 3 6 10 12 vezes sem juros no cartão.",
            "url_exibida": "www.exemplo.com.br/",
            "cta": "",
            "sitelinks": [],
        }
        limpo = eg.limpar_ocr_video_escuro_salvo(salvo)
        self.assertEqual(limpo["titulo"], "Show Ao Vivo")
        self.assertEqual(limpo["url_exibida"], "www.exemplo.com.br/")


class FiacaoAppWorkerTest(unittest.TestCase):
    def test_detector_no_app_e_no_worker(self):
        # O Refazer roda no ocr_worker: a correção precisa viver nos
        # dois, usando a mesma lógica pura compartilhada.
        for nome in ("app.py", "ocr_worker.py"):
            fonte = (RAIZ / nome).read_text(encoding="utf-8")
            self.assertIn("def _detectar_anuncio_video_escuro", fonte, nome)
            self.assertIn(
                "_extensoes_gads.estruturar_anuncio_video_escuro", fonte, nome
            )
            self.assertIn("_detectar_anuncio_video_escuro(", fonte, nome)

    def test_limpeza_do_salvo_e_globo_no_card(self):
        fonte = (RAIZ / "app.py").read_text(encoding="utf-8")
        self.assertIn("limpar_ocr_video_escuro_salvo", fonte)
        self.assertIn("nome_empresa=nome", fonte)


if __name__ == "__main__":
    unittest.main()
