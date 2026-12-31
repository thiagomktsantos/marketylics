import pathlib
import unittest

RAIZ = pathlib.Path(__file__).resolve().parent.parent
FONTE = (RAIZ / "app.py").read_text(encoding="utf-8")


class TestLoginRecuperacaoSemAbas(unittest.TestCase):
    def test_modo_decidido_antes_das_abas(self):
        # Regressão: ocultar as abas via CSS (div:first-child do stTabs)
        # dependia da estrutura interna do Streamlit e as abas
        # Já tenho conta/Criar conta voltaram a aparecer na recuperação.
        pos_modo = FONTE.index('_login_modo = st.session_state.get("_login_modo"')
        pos_abas = FONTE.index('aba = st.tabs(["Já tenho conta", "Criar conta"])')
        self.assertLess(pos_modo, pos_abas)
        self.assertIn("_modo_sem_abas", FONTE)
        self.assertNotIn(
            'div[data-testid="stTabs"] > div:first-child { display: none', FONTE
        )

    def test_cadastro_nao_renderiza_sem_abas(self):
        self.assertIn("if _modo_sem_abas:\n                pass", FONTE.replace("\r\n", "\n"))

    def test_voltar_ao_login_com_seta(self):
        self.assertIn('st.button("← Voltar ao login"', FONTE)
        self.assertIn("=== '← Voltar ao login';", FONTE)

    def test_submit_login_definido_antes_dos_modos_sem_abas(self):
        # Regressão: na tela Nova senha o formulário de login não é
        # renderizado, mas "if submit_login" roda sempre — sem o
        # padrão antes dos modos, NameError (captura 31/12/2026).
        fonte = FONTE.replace("\r\n", "\n")
        pos_padrao = fonte.index("            submit_login = False")
        pos_nova_senha = fonte.index('if _login_modo == "nova_senha"')
        pos_uso = fonte.index("            if submit_login:")
        self.assertLess(pos_padrao, pos_nova_senha)
        self.assertLess(pos_padrao, pos_uso)


if __name__ == "__main__":
    unittest.main()
