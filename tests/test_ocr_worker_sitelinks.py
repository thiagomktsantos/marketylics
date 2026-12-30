import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import extensoes_gads

_RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _fonte(nome):
    with open(os.path.join(_RAIZ, nome), encoding="utf-8") as arquivo:
        return arquivo.read()


class TestOcrWorkerSitelinks(unittest.TestCase):
    """O OCR do Refazer/coletas roda no subprocesso ocr_worker.py, não
    no app.py. A correção de leitura dos sitelinks (PR #56) tinha
    entrado só no app, então o anúncio BuyTicket Brasil voltava igual
    após o Refazer: "Sheeran em São Paulo" sem o "Ed" e "Ingressos" +
    "Shee" fragmentados. O worker precisa usar a mesma lógica pura
    compartilhada de extensoes_gads."""

    def test_worker_usa_logica_compartilhada_de_leitura(self):
        fonte = _fonte("ocr_worker.py")
        self.assertIn("import extensoes_gads as _extensoes_gads", fonte)
        for chamada in (
            "_extensoes_gads.gap_minimo_fileira_botoes(",
            "_extensoes_gads.grupos_de_colunas(",
            "_extensoes_gads.selecionar_texto_intervalo(",
            "_extensoes_gads.limiar_vaos_relacionados(",
        ):
            self.assertIn(chamada, fonte)

    def test_worker_sem_formulas_antigas_que_fragmentavam(self):
        fonte = _fonte("ocr_worker.py")
        # Gap antigo da fileira: mínimo 14px fundia as pílulas (vão
        # real de 8px) e o segundo botão fragmentava no fallback.
        self.assertNotIn("max(14, int(_altura_tipica_texto * 0.5))", fonte)
        # Recuperação antiga: texto do vão rejeitado se passasse de 3
        # caracteres, mesmo sendo a palavra curta perdida ("Ed"
        # grudado nos vizinhos pela margem do recorte).
        self.assertNotIn("return texto if len(texto) <= 3 else ''", fonte)

    def test_worker_recupera_palavra_curta_no_inicio_da_linha(self):
        # Sem isto, o "Ed" do primeiro botão ("Ed Sheeran em São
        # Paulo") nunca era procurado: a recuperação só existia entre
        # caixas e no fim da linha.
        fonte = _fonte("ocr_worker.py")
        self.assertIn("_txt_inicio = _recuperar_texto_no_intervalo(", fonte)

    def test_geometria_pilulas_buyticket_separa_botoes(self):
        # Pílula de 36px, texto de 14px, vão vazio de 8px entre elas.
        gap = extensoes_gads.gap_minimo_fileira_botoes(36, 14)
        self.assertLess(gap, 8)
        xs = list(range(0, 100)) + list(range(108, 180))
        self.assertEqual(
            extensoes_gads.grupos_de_colunas(xs, gap),
            [(0, 99), (108, 179)],
        )

    def test_vao_do_ed_perdido_nao_fragmenta_segundo_botao(self):
        # Vãos de palavra ~5px, vão do "Ed" perdido ~28px, vão entre
        # botões ~44px: só o vão entre botões pode separar, senão
        # "Ingressos Shee" vira dois sitelinks.
        limiar = extensoes_gads.limiar_vaos_relacionados([5, 5, 28, 44])
        self.assertGreater(limiar, 28)
        self.assertLessEqual(limiar, 44)


if __name__ == "__main__":
    unittest.main()
