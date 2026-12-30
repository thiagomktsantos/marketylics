import pathlib
import unittest

APP = pathlib.Path(__file__).resolve().parents[1] / "app.py"


class TestTermosPrivacidadeHover(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.codigo = APP.read_text(encoding="utf-8")

    def test_rodape_hover_sublinha(self):
        self.assertIn(".login-footer a:hover", self.codigo)

    def test_checkbox_aceite_hover_sublinha(self):
        self.assertIn("div.st-key-cad_aceite_termos a:hover", self.codigo)

    def test_underline_com_important_vence_inline(self):
        trecho = self.codigo.split(".login-footer a:hover", 1)[1][:400]
        self.assertIn("text-decoration: underline !important", trecho)


if __name__ == "__main__":
    unittest.main()
