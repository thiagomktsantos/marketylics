import pathlib
import types
import unittest

import auth_confirmacao as ac

RAIZ = pathlib.Path(__file__).resolve().parents[1]
APP = (RAIZ / "app.py").read_text(encoding="utf-8")
MIGRACAO = (
    RAIZ / "supabase" / "migrations" / "20261231_confirmacao_cadastro_admin.sql"
).read_text(encoding="utf-8")


class ErroAuth(Exception):
    def __init__(self, mensagem, code=None, status=None):
        super().__init__(mensagem)
        self.code = code
        self.status = status


class TestCooldown(unittest.TestCase):
    def test_intervalo_minimo_detectado_com_segundos(self):
        erro = ErroAuth(
            "For security purposes, you can only request this after 47 seconds.",
            code="over_email_send_rate_limit",
            status=429,
        )
        self.assertTrue(ac.erro_limite_envio_email(erro))
        self.assertEqual(ac.segundos_espera_envio(erro), 47)
        mensagem = ac.mensagem_erro_envio_email(erro, "confirmacao")
        self.assertIn("Aguarde 47 segundos", mensagem)
        self.assertIn("spam", mensagem)

    def test_limite_por_hora_sem_segundos(self):
        erro = ErroAuth("email rate limit exceeded", status=429)
        self.assertTrue(ac.erro_limite_envio_email(erro))
        self.assertIn(
            "Muitas solicitações de recuperação em pouco tempo",
            ac.mensagem_erro_envio_email(erro, "recuperacao"),
        )

    def test_erro_comum_nao_e_limite(self):
        erro = ErroAuth("invalid login credentials", status=400)
        self.assertFalse(ac.erro_limite_envio_email(erro))


class TestClassificarCadastro(unittest.TestCase):
    def test_pendente_sem_sessao_com_identity(self):
        user = types.SimpleNamespace(identities=[object()])
        self.assertEqual(
            ac.classificar_retorno_cadastro(user, None), ac.CADASTRO_PENDENTE
        )
        self.assertIn("spam", ac.mensagem_cadastro(ac.CADASTRO_PENDENTE))
        self.assertIn("1 minuto", ac.mensagem_cadastro(ac.CADASTRO_PENDENTE))

    def test_ja_existe_sem_identities(self):
        user = types.SimpleNamespace(identities=[])
        self.assertEqual(
            ac.classificar_retorno_cadastro(user, None), ac.CADASTRO_JA_EXISTE
        )
        self.assertIn(
            "nenhum e-mail novo foi enviado",
            ac.mensagem_cadastro(ac.CADASTRO_JA_EXISTE),
        )

    def test_confirmada_com_sessao_e_sem_usuario(self):
        user = types.SimpleNamespace(identities=[object()])
        self.assertEqual(
            ac.classificar_retorno_cadastro(user, object()),
            ac.CADASTRO_CONFIRMADA,
        )
        self.assertEqual(
            ac.classificar_retorno_cadastro(None, None),
            ac.CADASTRO_SEM_USUARIO,
        )

    def test_mensagem_reenvio_explica_motivos(self):
        mensagem = ac.mensagem_reenvio_confirmacao()
        self.assertIn("já foi confirmada", mensagem)
        self.assertIn("menos de 1 minuto", mensagem)
        self.assertIn("spam", mensagem)

    def test_erro_cadastro_sem_detalhe_interno(self):
        erro = ErroAuth("User already registered", code="user_already_exists")
        self.assertIn("já tem uma conta", ac.mensagem_erro_cadastro(erro))
        generico = ac.mensagem_erro_cadastro(ErroAuth("smtp 535 segredo"))
        self.assertNotIn("535", generico)


class TestIntegracaoApp(unittest.TestCase):
    def test_cadastro_classifica_e_loga_estado(self):
        self.assertIn("classificar_retorno_cadastro", APP)
        self.assertIn("[AUTH-CADASTRO] retorno do cadastro", APP)
        self.assertIn("[AUTH-CADASTRO] falha ao criar conta", APP)
        self.assertNotIn('st.error(f"Erro: {err}")', APP)

    def test_admin_mostra_pendente_e_reenvia(self):
        self.assertIn("email_confirmado_em", APP)
        self.assertIn("Confirmação pendente", APP)
        self.assertIn('"Reenviar confirmação"', APP)
        self.assertIn("reenviar_confirmacao_email(\n                                                    _email_pendente", APP)
        self.assertIn("20261231_confirmacao_cadastro_admin.sql", APP)

    def test_migracao_cria_perfil_no_cadastro(self):
        self.assertIn("email_confirmado_em", MIGRACAO)
        self.assertIn("after insert on auth.users", MIGRACAO)
        self.assertIn("email_confirmed_at", MIGRACAO)
        self.assertIn("on conflict (user_id) do nothing", MIGRACAO)

    def test_confirmacao_pendente(self):
        self.assertTrue(ac.confirmacao_pendente(None))
        self.assertFalse(ac.confirmacao_pendente("2026-12-31T00:00:00Z"))


if __name__ == "__main__":
    unittest.main()
