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
        self.assertIn('"_admin_resetar_senha_{_uid_linha}"', self.codigo)
        self.assertIn('"acao": "resetar_senha"', self.codigo)

    def test_confirmacao_em_modal_com_email(self):
        self.assertIn('"titulo": "🔑 Resetar senha"', self.codigo)
        self.assertIn('"label": "Enviar e-mail de recuperação"', self.codigo)

    def test_envio_pelo_mesmo_caminho_da_recuperacao(self):
        self.assertRegex(
            self.codigo,
            r"enviar_recuperacao_senha\(\s+_email_pendente",
        )


class AlturaPlanoBotoesAdminTest(unittest.TestCase):
    """Campo Plano na mesma altura dos botões de ação (aba Usuários)."""

    @classmethod
    def setUpClass(cls):
        with open("app.py", encoding="utf-8") as arquivo:
            cls.codigo = arquivo.read()

    def test_select_e_botoes_com_altura_fixa_igual(self):
        bloco = self.codigo.split("Campo Plano na mesma altura", 1)[1][:2600]
        self.assertEqual(bloco.count("height: 28px !important;"), 7)
        self.assertEqual(bloco.count("max-height: 28px !important;"), 2)

    def test_altura_alcanca_estrutura_interna_e_desabilitados(self):
        # Regressão: seletor antigo não alcançava o contêiner interno
        # do select (BaseWeb) nem o botão desabilitado, que continuavam
        # maiores que os demais controles da linha.
        bloco = self.codigo.split("Campo Plano na mesma altura", 1)[1][:2600]
        self.assertIn('div[data-baseweb="select"] > div > div', bloco)
        self.assertIn('div[data-testid="stSelectbox"] > div', bloco)
        self.assertIn("button:disabled", bloco)
        self.assertIn('button[data-testid^="stBaseButton"]:disabled', bloco)

    def test_linha_da_planilha_compacta(self):
        bloco = self.codigo.split("Linha baixa", 1)[1][:700]
        self.assertIn('[data-testid="stElementContainer"]', bloco)
        self.assertIn("margin: 0 !important;", bloco)
        self.assertIn('[data-testid="stMarkdownContainer"] p', bloco)

    def test_espaco_vertical_restante_da_linha_zerado(self):
        # Regressão: mesmo com contêineres zerados, sobrava espaço
        # acima/abaixo dos controles — padding vertical da coluna,
        # rótulo recolhido do select, invólucros dos widgets e a
        # linha do checkbox Admin empurravam a altura da linha.
        bloco = self.codigo.split("Espaço vertical restante", 1)[1][:1800]
        self.assertIn('div[data-testid="stWidgetLabel"]', bloco)
        self.assertIn("display: none !important;", bloco)
        self.assertIn('div[data-testid="stCheckbox"] label', bloco)
        self.assertIn("height: 28px !important;", bloco)
        self.assertIn("padding: 0 8px;", self.codigo)


    def test_regressao_texto_admin_e_divisorias(self):
        # Regressão do PR #87: o display:none genérico de
        # stWidgetLabel escondia o texto "Admin" do checkbox, e
        # align-items:center quebrava as divisórias entre colunas
        # e desalinhava E-mail/Desde dos controles.
        self.assertIn(
            'div[data-testid="stSelectbox"] div[data-testid="stWidgetLabel"]',
            self.codigo,
        )
        self.assertNotIn(
            '.st-key-admin_planilha_usuarios div[data-testid="stWidgetLabel"] {',
            self.codigo,
        )
        self.assertIn("align-items: stretch !important;", self.codigo)
        self.assertIn("justify-content: center !important;", self.codigo)
        self.assertIn(
            "height:28px;display:flex;align-items:center;", self.codigo
        )

    def test_coluna_desde_estreita_e_linha_sem_espaco_vertical(self):
        # Pedido do Thiago: Desde é data curta e sobrava largura;
        # o espaço liberado vai para E-mail/Ações, no cabeçalho e
        # nas linhas, e os invólucros do Streamlit não somam mais
        # altura acima/abaixo dos controles de 28px.
        self.assertEqual(
            self.codigo.count("st.columns([3.0, 0.8, 0.9, 0.7, 3.55])"), 2
        )
        bloco = self.codigo.split(
            "Espaço vertical que ainda sobrava", 1
        )[1][:2200]
        self.assertIn("stVerticalBlockBorderWrapper", bloco)
        self.assertIn("stMarkdownContainer", bloco)
        self.assertIn("max-height: 28px !important;", bloco)
        # Cabeçalho Admin sem ícone, a pedido do Thiago.
        self.assertIn('"Admin", "Ações"', self.codigo)
        self.assertNotIn("Admin ✎", self.codigo)
        # Todos os dados da linha centrados na vertical.
        bloco_centro = self.codigo.split(
            "Todos os dados da linha centrados", 1
        )[1][:1400]
        self.assertIn("align-items: center !important;", bloco_centro)
        self.assertIn("align-self: center !important;", bloco_centro)

    def test_plano_no_mesmo_centro_e_fonte_da_linha(self):
        # Regressão (captura 31/12): Plano acima de textos/botões e
        # espaço sobrando em cima da linha. O rótulo do select é
        # <label data-testid="stWidgetLabel"> (não div) e cada
        # coluna centrava um invólucro de altura diferente.
        bloco = self.codigo.split("Plano por cima dos demais", 1)[1][:2200]
        self.assertIn(
            'label[data-testid="stWidgetLabel"]', bloco
        )
        self.assertIn("height: 36px !important;", bloco)
        self.assertIn("height: 28px !important;", bloco)
        self.assertIn("align-items: center !important;", bloco)
        # Fonte das linhas 1px menor (14 -> 13), cabeçalho em 14.
        self.assertIn("font-size: 12px;", self.codigo)
        self.assertIn("font-weight:700;font-size:14px;", self.codigo)

    def test_linha_ainda_menor(self):
        # Pedido do Thiago (captura 31/12): a linha ainda podia
        # ficar menor — 44px -> 36px e controles 32px -> 28px,
        # tudo centrado, fonte das linhas em 12px.
        bloco = self.codigo.split("Plano por cima dos demais", 1)[1][:2200]
        self.assertIn("height: 36px !important;", bloco)
        self.assertIn("max-height: 36px !important;", bloco)
        self.assertIn("height: 28px !important;", bloco)
        self.assertNotIn("height: 44px !important;", bloco)
        self.assertIn("font-size: 12px;", self.codigo)
    def test_linha_travada_sem_espaco_em_cima(self):
        # Captura 31/12 apos PR #95: espaco em cima da linha e
        # Plano acima do centro. Bloco, coluna e contêineres
        # travados nos mesmos 36px, tudo centrado.
        bloco = self.codigo.split("Linha travada de verdade", 1)[1][:2600]
        self.assertIn("max-height: 36px !important;", bloco)
        self.assertIn("justify-content: center !important;", bloco)
        self.assertIn("align-self: center !important;", bloco)
        self.assertIn("margin-top: auto !important;", bloco)

    def test_campo_plano_refeito_select_nativo(self):
        # Captura 31/12 apos PR #96: Plano ainda por cima da linha.
        # Campo refeito como select nativo (componente v2), 28px
        # centrado na linha de 36px, fonte das linhas 12px.
        self.assertIn("def _campo_plano_admin(", self.codigo)
        self.assertIn('"admin_campo_plano"', self.codigo)
        self.assertIn('class="campo-plano"', self.codigo)
        self.assertIn("height: 28px", self.codigo)
        self.assertIn('setStateValue("plano", select.value)', self.codigo)
        self.assertIn("_plano_editado = _campo_plano_admin(", self.codigo)
        self.assertIn("font-size: 12px;", self.codigo)

    def test_linha_justa_nos_dados(self):
        # Captura 31/12 apos PR #97: campo Plano corrigido, mas a
        # linha travada em 36px ainda maior que os controles de
        # 28px. Linha com minimo de 32px, sem teto fixo (e-mail
        # longo em duas linhas cresce so o necessario), tudo
        # centrado e fonte das linhas em 12px.
        bloco = self.codigo.split("Linha justa nos dados", 1)[1][:2200]
        self.assertIn("min-height: 32px !important;", bloco)
        self.assertIn("max-height: none !important;", bloco)
        self.assertIn("min-height: 28px !important;", bloco)
        self.assertIn("align-items: center !important;", bloco)
        self.assertIn(
            ":host { display: flex; align-items: center; height: 28px; }",
            self.codigo,
        )
        self.assertIn("font-size: 12px;", self.codigo)

    def test_divisorias_verticais_continuas(self):
        # Captura 31/12 apos PR #98: espaco acima dos dados e
        # divisorias verticais incompletas (nao chegam ao topo da
        # linha). O align-items:center do bloco horizontal vencia
        # o stretch e a coluna ficava mais baixa que a linha; os
        # seletores de filho direto nao alcancavam o involucro
        # entre a coluna e o bloco vertical. Agora linha estica
        # as colunas e todos os involucros ocupam a altura
        # inteira, so o conteudo centra.
        bloco = self.codigo.split(
            "Divisorias verticais incompletas", 1
        )[1][:3600]
        self.assertIn("align-items: stretch !important;", bloco)
        self.assertIn("align-self: stretch !important;", bloco)
        self.assertIn(
            '[data-testid="stColumn"] '
            '[data-testid="stVerticalBlockBorderWrapper"]',
            bloco,
        )
        self.assertIn("height: 100% !important;", bloco)
        self.assertIn("justify-content: center !important;", bloco)
        self.assertIn("row-gap: 0 !important;", bloco)
