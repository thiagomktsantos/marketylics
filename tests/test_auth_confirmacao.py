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
        self.assertIn('"Confirmar e-mail"', APP)
        self.assertIn("Reenviar o e-mail de ", APP)
        self.assertIn("reenviar_confirmacao_email(", APP)
        self.assertIn("_email_pendente\n                                            )", APP)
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


class TestContagemCooldown(unittest.TestCase):
    def test_fim_usa_espera_do_servidor(self):
        self.assertEqual(ac.fim_cooldown(1000, 47), 1047)

    def test_fim_sem_espera_usa_60s(self):
        self.assertEqual(ac.fim_cooldown(1000), 1000 + ac.COOLDOWN_ENVIO_SEGUNDOS)
        self.assertEqual(ac.COOLDOWN_ENVIO_SEGUNDOS, 60)
        self.assertEqual(ac.fim_cooldown(1000, None), 1060)
        self.assertEqual(ac.fim_cooldown(1000, 0), 1060)

    def test_restante_arredonda_para_cima_e_zera(self):
        self.assertEqual(ac.segundos_restantes_cooldown(1060, 1000), 60)
        self.assertEqual(ac.segundos_restantes_cooldown(1060, 1059.2), 1)
        self.assertEqual(ac.segundos_restantes_cooldown(1060, 1060), 0)
        self.assertEqual(ac.segundos_restantes_cooldown(1060, 2000), 0)
        self.assertEqual(ac.segundos_restantes_cooldown(None, 1000), 0)

    def test_rotulo_botao_com_contagem(self):
        self.assertEqual(
            ac.rotulo_botao_cooldown("Reenviar e-mail de confirmação", 42),
            "Aguarde 42s para enviar novamente",
        )
        self.assertEqual(
            ac.rotulo_botao_cooldown("Reenviar e-mail de confirmação", 0),
            "Reenviar e-mail de confirmação",
        )

    def test_telas_desativam_botao_com_contagem(self):
        # Reenvio/recuperação e Administração: botão desativado durante a
        # contagem, fragmento de 1s e espera vinda do servidor.
        self.assertIn('run_every="1s"', APP)
        self.assertIn("disabled=_restante_modo > 0", APP)
        self.assertIn("_cooldown_confirmar_email", APP)
        self.assertIn("_cooldown_recuperar_email", APP)
        self.assertIn("_cooldown_admin_confirmacao_", APP)
        self.assertIn("_cooldown_admin_resetar_", APP)
        self.assertIn("segundos_espera_envio(e)", APP)


class TestContaJaVerificada(unittest.TestCase):
    def test_normalizar_estado_conta(self):
        self.assertEqual(ac.normalizar_estado_conta("confirmada"), ac.CONTA_CONFIRMADA)
        self.assertEqual(ac.normalizar_estado_conta(" Pendente "), ac.CONTA_PENDENTE)
        self.assertEqual(ac.normalizar_estado_conta("inexistente"), ac.CONTA_INEXISTENTE)
        self.assertIsNone(ac.normalizar_estado_conta(None))
        self.assertIsNone(ac.normalizar_estado_conta("outro"))

    def test_mensagem_ja_verificada_sem_promessa_de_email(self):
        mensagem = ac.mensagem_conta_ja_verificada()
        self.assertIn("já está verificada", mensagem)
        self.assertIn("nenhum e-mail novo foi enviado", mensagem)
        self.assertIn("Faça login", mensagem)

    def test_app_consulta_estado_antes_do_reenvio(self):
        self.assertIn("estado_confirmacao_email", APP)
        self.assertIn("mensagem_conta_ja_verificada", APP)
        self.assertIn("20261231_estado_confirmacao_email.sql", APP)

    def test_migracao_estado_restrita(self):
        migracao = (
            RAIZ / "supabase" / "migrations"
            / "20261231_estado_confirmacao_email.sql"
        ).read_text(encoding="utf-8")
        self.assertIn("estado_confirmacao_email", migracao)
        self.assertIn("security definer", migracao)
        self.assertIn("grant execute", migracao)
        self.assertIn("email_confirmado_em", migracao)
