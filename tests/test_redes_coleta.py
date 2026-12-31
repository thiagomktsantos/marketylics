import datetime as dt
import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import redes_coleta as rc

LIMITE = dt.date(2026, 12, 1)


class TestRedesColeta(unittest.TestCase):
    def test_paginas_iniciais_por_periodo(self):
        self.assertEqual(rc.paginas_iniciais(7), 2)
        self.assertEqual(rc.paginas_iniciais(30), 4)
        self.assertEqual(rc.paginas_iniciais(90), 9)

    def test_proxima_pagina_dobra_ate_cobrir(self):
        datas = [dt.date(2026, 12, 20)]
        self.assertEqual(rc.proxima_pagina(4, 48, datas, LIMITE), 8)
        # cobriu o período: para
        self.assertIsNone(rc.proxima_pagina(4, 48, [dt.date(2026, 11, 30)], LIMITE))
        # feed acabou (página não cheia): para
        self.assertIsNone(rc.proxima_pagina(4, 20, datas, LIMITE))
        # teto de páginas: para
        self.assertIsNone(rc.proxima_pagina(30, 360, datas, LIMITE))

    def test_aviso_so_quando_corta_periodo(self):
        datas = [dt.date(2026, 12, 20)] * 12
        aviso = rc.aviso_cobertura("looter", 12, datas, LIMITE, total_posts=200)
        self.assertEqual(
            aviso,
            "Coleta concluída com as 12 publicações mais recentes do "
            "Instagram. Publicações mais antigas do período podem não "
            "entrar na análise.",
        )
        self.assertNotIn("Looter", aviso)
        # cobriu o período: sem aviso
        self.assertEqual(
            rc.aviso_cobertura("looter", 12, [dt.date(2026, 11, 1)], LIMITE,
                               total_posts=200), "")
        # perfil sem mais publicações que as buscadas: sem aviso
        self.assertEqual(
            rc.aviso_cobertura("looter", 12, datas, LIMITE, total_posts=12), "")

    def test_cursor_e_chave_segura(self):
        self.assertEqual(rc.extrair_cursor({"next_max_id": "abc"}), "abc")
        self.assertEqual(
            rc.extrair_cursor({"page_info": {"end_cursor": "xyz"}}), "xyz")
        self.assertEqual(rc.extrair_cursor({"items": []}), "")
        self.assertEqual(rc.chave_segura("tick.zi"), "tick_zi")

    def test_app_sem_alerta_fornecedor_nem_botao_fantasma(self):
        app = Path(__file__).resolve().parent.parent.joinpath("app.py").read_text(
            encoding="utf-8", errors="ignore")
        self.assertNotIn("amostra de até 12 publicações do Looter", app)
        self.assertNotIn("ghost_cols_toggle_", app)
        self.assertNotIn('f"toggle_cols_{handle_clean_toggle}"', app)
        self.assertIn("chave_segura", app)
        self.assertIn("periodo_dias=periodo_dias, ate=ate", app)


if __name__ == "__main__":
    unittest.main()
