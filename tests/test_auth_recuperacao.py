import pathlib
import unittest

import auth_recuperacao as ar

APP = pathlib.Path(__file__).resolve().parents[1] / "app.py"


class TestInterpretarRetorno(unittest.TestCase):
    def test_fragmento_recovery_vira_sessao(self):
        retorno = ar.interpretar_retorno_recuperacao(
            fragmento="access_token=abc&refresh_token=def&type=recovery"
        )
        self.assertEqual(retorno["tipo"], "sessao")
        self.assertEqual(retorno["access_token"], "abc")
        self.assertEqual(retorno["refresh_token"], "def")

    def test_fragmento_signup_nao_e_recuperacao(self):
        retorno = ar.interpretar_retorno_recuperacao(
            fragmento="access_token=abc&refresh_token=def&type=signup"
        )
        self.assertEqual(retorno["tipo"], "nenhum")

    def test_codigo_pkce(self):
        retorno = ar.interpretar_retorno_recuperacao(query={"code": "xyz"})
        self.assertEqual(retorno, {"tipo": "codigo", "code": "xyz"})

    def test_token_hash_recovery(self):
        retorno = ar.interpretar_retorno_recuperacao(
            query={"token_hash": "h1", "type": "recovery"}
        )
        self.assertEqual(retorno["tipo"], "token_hash")

    def test_erro_link_expirado(self):
        retorno = ar.interpretar_retorno_recuperacao(
            fragmento="error=access_denied&error_code=otp_expired"
        )
        self.assertEqual(retorno["tipo"], "erro")

    def test_token_hash_pkce_sem_auth_action(self):
        # Caso real do Thiago (31/12): URL so com
        # ?token_hash=pkce_<hash>&type=recovery, sem auth_action.
        retorno = ar.interpretar_retorno_recuperacao(
            query="token_hash=pkce_abc123&type=recovery"
        )
        self.assertEqual(retorno["tipo"], "token_hash")
        self.assertEqual(retorno["token_hash"], "pkce_abc123")

    def test_recovery_sem_token_e_erro(self):
        retorno = ar.interpretar_retorno_recuperacao(
            query={"type": "recovery"}
        )
        self.assertEqual(retorno["tipo"], "erro")

    def test_impressao_nao_expoe_token(self):
        retorno = ar.interpretar_retorno_recuperacao(
            query="token_hash=pkce_segredo&type=recovery"
        )
        impressao = ar.impressao_retorno(retorno)
        self.assertTrue(impressao)
        self.assertNotIn("segredo", impressao)
        self.assertEqual(impressao, ar.impressao_retorno(retorno))
        self.assertEqual(ar.impressao_retorno({"tipo": "nenhum"}), "")

    def test_visita_normal(self):
        self.assertEqual(
            ar.interpretar_retorno_recuperacao()["tipo"], "nenhum"
        )
        self.assertEqual(
            ar.interpretar_retorno_recuperacao(fragmento="")["tipo"],
            "nenhum",
        )


class TestValidarNovaSenha(unittest.TestCase):
    def test_vazia(self):
        self.assertIsNotNone(ar.validar_nova_senha("", ""))

    def test_curta(self):
        self.assertIn("6 caracteres", ar.validar_nova_senha("12345", "12345"))

    def test_diferentes(self):
        self.assertIn("não conferem", ar.validar_nova_senha("123456", "123457"))

    def test_valida(self):
        self.assertIsNone(ar.validar_nova_senha("123456", "123456"))


class TestIntegracaoApp(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.codigo = APP.read_text(encoding="utf-8")

    def test_tela_nova_senha_sem_abas(self):
        self.assertIn('"recuperar", "confirmar", "nova_senha"', self.codigo)
        self.assertIn('"Nova senha"', self.codigo)
        self.assertIn("Salvar nova senha", self.codigo)

    def test_sessao_e_atualizacao(self):
        self.assertIn("supabase.auth.set_session(", self.codigo)
        self.assertIn("exchange_code_for_session(", self.codigo)
        self.assertIn("verify_otp(", self.codigo)
        trecho = self.codigo.split("form_nova_senha", 1)[1][:3000]
        self.assertIn('update_user(', trecho)
        self.assertIn('"password": _nova_senha', trecho)

    def test_fragmento_apagado_da_url(self):
        self.assertIn("history.replaceState", self.codigo)
        self.assertIn("window.top", self.codigo)
        self.assertIn("janela.location.hash", self.codigo)

    def test_link_expirado_oferece_novo(self):
        self.assertIn("Pedir novo link de recuperação", self.codigo)
        self.assertIn("expirou ou já foi usado", self.codigo)

    def test_query_do_topo_lida_por_js(self):
        # A query do link fica na janela do topo (iframe): o JS le
        # location.search e entrega como "busca" ao app.
        self.assertIn("location.search", self.codigo)
        self.assertIn('busca: busca.replace', self.codigo)
        self.assertIn('query=_leitura_retorno.get("busca", "")', self.codigo)
        self.assertIn("impressao_retorno", self.codigo)

    def test_redirect_com_marcador(self):
        self.assertIn("auth_action=nova_senha", self.codigo)


if __name__ == "__main__":
    unittest.main()


class TestDecidirAcaoRetorno(unittest.TestCase):
    def test_retorno_novo_estabelece(self):
        retorno = ar.interpretar_retorno_recuperacao(
            query="token_hash=pkce_abc&type=recovery"
        )
        self.assertEqual(ar.decidir_acao_retorno(retorno, ""), "estabelecer")
        self.assertEqual(
            ar.decidir_acao_retorno(retorno, "outra"), "estabelecer"
        )

    def test_mesmo_link_restaura_tela_sem_reverificar(self):
        retorno = ar.interpretar_retorno_recuperacao(
            query="token_hash=pkce_abc&type=recovery"
        )
        impressao = ar.impressao_retorno(retorno)
        self.assertEqual(
            ar.decidir_acao_retorno(retorno, impressao), "restaurar_tela"
        )

    def test_visita_normal_ignora(self):
        self.assertEqual(
            ar.decidir_acao_retorno({"tipo": "nenhum"}, ""), "ignorar"
        )
        self.assertEqual(ar.decidir_acao_retorno(None, ""), "ignorar")
