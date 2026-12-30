import pathlib
import unittest

APP = pathlib.Path(__file__).resolve().parents[1] / "app.py"


class TestRecuperacaoSenhaEmail(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.codigo = APP.read_text(encoding="utf-8")

    def test_reset_com_redirect_explicito(self):
        trecho = self.codigo.split("def enviar_recuperacao_senha", 1)[1][:900]
        self.assertIn("reset_password_for_email(", trecho)
        self.assertIn('"redirect_to": _url_retorno_auth()', trecho)

    def test_causa_vai_para_log_interno(self):
        self.assertIn("[AUTH-RECUPERACAO] falha ao enviar e-mail", self.codigo)
        self.assertIn("[AUTH-CONFIRMACAO] falha ao reenviar e-mail", self.codigo)
        self.assertIn("def _descricao_erro_auth", self.codigo)

    def test_limite_envio_tem_mensagem_propria(self):
        self.assertIn("over_email_send_rate_limit", self.codigo)
        self.assertIn("Muitas solicitações de recuperação em pouco tempo", self.codigo)

    def test_url_retorno_padrao_plataforma(self):
        self.assertIn("https://marketylics.streamlit.app/", self.codigo)
        self.assertIn('AUTH_REDIRECT_URL', self.codigo)


if __name__ == "__main__":
    unittest.main()
