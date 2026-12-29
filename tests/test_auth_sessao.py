import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import auth_sessao


class _ErroAuth(Exception):
    def __init__(self, mensagem, status=None, code=None):
        super().__init__(mensagem)
        self.status = status
        self.code = code


class TestClassificarErroRefresh(unittest.TestCase):
    def test_token_invalido_apaga_cookie(self):
        self.assertEqual(
            auth_sessao.classificar_erro_refresh(
                _ErroAuth("Invalid Refresh Token: Refresh Token Not Found", 400)
            ),
            "invalido",
        )
        self.assertEqual(
            auth_sessao.classificar_erro_refresh(
                _ErroAuth("invalid_grant", 400, code="refresh_token_already_used")
            ),
            "invalido",
        )
        self.assertEqual(
            auth_sessao.classificar_erro_refresh(_ErroAuth("Session not found", 401)),
            "invalido",
        )

    def test_falha_transitoria_mantem_cookie(self):
        self.assertEqual(
            auth_sessao.classificar_erro_refresh(Exception("Connection timed out")),
            "transitorio",
        )
        self.assertEqual(
            auth_sessao.classificar_erro_refresh(_ErroAuth("Bad Gateway", 502)),
            "transitorio",
        )
        self.assertEqual(
            auth_sessao.classificar_erro_refresh(_ErroAuth("Service Unavailable", 503)),
            "transitorio",
        )

    def test_erro_desconhecido_mantem_cookie(self):
        self.assertEqual(
            auth_sessao.classificar_erro_refresh(Exception("algo inesperado")),
            "transitorio",
        )
        self.assertEqual(auth_sessao.classificar_erro_refresh(None), "transitorio")


if __name__ == "__main__":
    unittest.main()
