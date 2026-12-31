import pathlib
import unittest


class TestFaviconMemoria(unittest.TestCase):
    def test_icone_reduzido_e_em_cache(self):
        # Queda de 30/12/2026 21:59: favicon 7087x7087 decodificado a
        # cada rerun (~151 MB) levou o pai a 2.938 MB sem traceback.
        fonte = pathlib.Path("app.py").read_text(encoding="utf-8")
        self.assertIn("@st.cache_resource(show_spinner=False)\ndef _icone_pagina():", fonte.replace("\r\n", "\n"))
        self.assertIn("_img.thumbnail((128, 128))", fonte)
        self.assertNotIn('_page_icon = _PILImage.open("images/favicon.jpg")', fonte)


if __name__ == "__main__":
    unittest.main()
