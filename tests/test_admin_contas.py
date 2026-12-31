import unittest

import admin_contas


class PodeGerenciarContaTest(unittest.TestCase):
    def test_usuario_comum_pode(self):
        pode, motivo = admin_contas.pode_gerenciar_conta(
            "admin-1", {"user_id": "user-2", "is_admin": False}
        )
        self.assertTrue(pode)
        self.assertEqual(motivo, "")

    def test_nao_pode_a_si_mesmo(self):
        pode, motivo = admin_contas.pode_gerenciar_conta(
            "admin-1", {"user_id": "admin-1", "is_admin": True}
        )
        self.assertFalse(pode)
        self.assertIn("própria conta", motivo)

    def test_nao_pode_outro_admin(self):
        pode, motivo = admin_contas.pode_gerenciar_conta(
            "admin-1", {"user_id": "admin-2", "is_admin": True}
        )
        self.assertFalse(pode)
        self.assertIn("remova o Admin", motivo)

    def test_sem_identificacao(self):
        self.assertFalse(admin_contas.pode_gerenciar_conta("", {"user_id": "x"})[0])
        self.assertFalse(admin_contas.pode_gerenciar_conta("a", {})[0])
        self.assertFalse(admin_contas.pode_gerenciar_conta("a", None)[0])


class ConfirmacaoExclusaoTest(unittest.TestCase):
    def test_email_exato(self):
        self.assertTrue(
            admin_contas.confirmacao_exclusao_valida(
                "contato@fitia.fit", "contato@fitia.fit"
            )
        )

    def test_ignora_maiusculas_e_espacos(self):
        self.assertTrue(
            admin_contas.confirmacao_exclusao_valida(
                "contato@fitia.fit", "  Contato@Fitia.FIT "
            )
        )

    def test_email_diferente_ou_vazio(self):
        self.assertFalse(
            admin_contas.confirmacao_exclusao_valida("a@b.com", "outro@b.com")
        )
        self.assertFalse(admin_contas.confirmacao_exclusao_valida("a@b.com", ""))
        self.assertFalse(admin_contas.confirmacao_exclusao_valida("", ""))


if __name__ == "__main__":
    unittest.main()


class ResetarSenhaAdminTest(unittest.TestCase):
    """Botão Resetar senha na aba Usuários (Administração).

    A tela inteira não roda aqui; o teste trava o contrato no código:
    botão por usuário, confirmação em modal e envio pelo mesmo caminho
    da recuperação da tela de login (link abre a tela de nova senha).
    """

    @classmethod
    def setUpClass(cls):
        with open("app.py", encoding="utf-8") as arquivo:
            cls.codigo = arquivo.read()

    def test_botao_resetar_senha_por_usuario(self):
        self.assertIn('"Resetar senha"', self.codigo)
        self.assertIn('"acao": "resetar_senha"', self.codigo)
        self.assertIn('"acao": "resetar_senha"', self.codigo)

    def test_confirmacao_em_modal_com_email(self):
        self.assertIn('"titulo": "🔑 Resetar senha"', self.codigo)
        self.assertIn('"label": "Enviar e-mail de recuperação"', self.codigo)

    def test_envio_pelo_mesmo_caminho_da_recuperacao(self):
        self.assertRegex(
            self.codigo,
            r"enviar_recuperacao_senha\(\s+_email_pendente",
        )


class TabelaUsuariosAdminTest(unittest.TestCase):
    """Tabela de Usuários refeita no padrão HTML das outras tabelas.

    Captura 31/12 apos PR #99: colunas do Streamlit com CSS
    empilhado deixavam divisorias verticais incompletas e espaco
    acima dos dados, enquanto as outras tabelas da Administracao
    (HTML de tabelas_admin.py) estavam certinhas. A tabela virou
    um unico componente com <table> de verdade.
    """

    @classmethod
    def setUpClass(cls):
        with open("app.py", encoding="utf-8") as arquivo:
            cls.codigo = arquivo.read()

    def test_tabela_html_unica_sem_colunas_streamlit(self):
        self.assertIn("def _tabela_usuarios_admin(", self.codigo)
        self.assertIn('"admin_tabela_usuarios"', self.codigo)
        self.assertIn('<table class="tabela">', self.codigo)
        self.assertNotIn("admin_planilha_usuarios", self.codigo)
        self.assertNotIn("st.columns([3.0, 0.8, 0.9, 0.7, 3.55])", self.codigo)

    def test_padrao_visual_das_outras_tabelas(self):
        # Cabecalho escuro com divisoria branca, linha horizontal
        # #d9dee7, moldura #e6eaf0, fonte 12px nas linhas e 14px
        # no cabecalho, controles de 28px centrados na celula.
        bloco = self.codigo.split("def _tabela_usuarios_admin(", 1)[1][:6000]
        self.assertIn("background: #16283f", bloco)
        self.assertIn("border-right: 1px solid rgba(255,255,255,0.28)", bloco)
        self.assertIn("border-bottom: 1px solid #d9dee7", bloco)
        self.assertIn("border: 1px solid #e6eaf0", bloco)
        self.assertIn("font-size: 12px", bloco)
        self.assertIn("font-size: 14px", bloco)
        self.assertIn("vertical-align: middle", bloco)
        self.assertIn("height: 28px", bloco)

    def test_larguras_email_larga_plano_estreita(self):
        self.assertIn('<col style="width:33.5%">', self.codigo)
        self.assertIn('<col style="width:10%">', self.codigo)

    def test_edicoes_e_acoes_validadas_no_servidor(self):
        self.assertIn('setStateValue("edicoes"', self.codigo)
        self.assertIn('setStateValue("acao"', self.codigo)
        self.assertIn("_admin_tabela_acao_seq", self.codigo)
        self.assertIn('"_admin_acao_pendente"', self.codigo)
        # Plano/Admin editados revalidados antes de virar registro.
        self.assertIn("if _plano_editado not in _planos.PLANOS:", self.codigo)
        self.assertIn("if not isinstance(_admin_editado, bool):", self.codigo)

    def test_selos_e_botoes_preservados(self):
        for texto in (
            "Bloqueado", "Confirmação pendente", "(você)",
            "Bloquear", "Excluir", "Resetar senha", "Confirmar e-mail",
            "rotulo_botao_cooldown",
        ):
            self.assertIn(texto, self.codigo)
