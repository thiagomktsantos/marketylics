import pathlib
import unittest

RAIZ = pathlib.Path(__file__).resolve().parent.parent
FONTE = (RAIZ / "app.py").read_text(encoding="utf-8").replace("\r\n", "\n")

CHAVES = (
    "login_esqueci_senha",
    "login_reenviar_confirmacao",
    "login_voltar_login",
)


class TestLoginLinksHover(unittest.TestCase):
    def test_css_mira_na_classe_st_key(self):
        # Regressão: os seletores antigos dependiam de
        # "section.main ... div.stButton > button", que não casa mais
        # com o DOM atual do Streamlit; o :hover nunca sublinhava.
        for chave in CHAVES:
            self.assertIn(f"div.st-key-{chave} button:hover {{", FONTE)
            self.assertIn(f"div.st-key-{chave} button:hover p,", FONTE)
            self.assertNotIn(f"div.st-key-{chave} div.stButton > button", FONTE)
            self.assertNotIn(f"section.main div.st-key-{chave}", FONTE)

    def test_js_liga_sublinhado_no_hover(self):
        # O ajuste direto no DOM (que já mantinha o visual dos links)
        # também liga o sublinhado, nos dois scripts: login e
        # recuperação/reenvio ("← Voltar ao login").
        self.assertEqual(FONTE.count("function ligarHoverLinkLogin(botao)"), 2)
        self.assertEqual(FONTE.count("ligarHoverLinkLogin(botao);"), 2)
        self.assertEqual(FONTE.count("sublinhar('underline')"), 4)
        self.assertEqual(FONTE.count("sublinhar('none')"), 4)
        self.assertIn("botao.dataset.hoverLinkLogin", FONTE)
        self.assertIn("sublinhar('underline')", FONTE)
        self.assertIn("sublinhar('none')", FONTE)


if __name__ == "__main__":
    unittest.main()
