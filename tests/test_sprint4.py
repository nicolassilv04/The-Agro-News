"""
Suite de testes automatizados para a Sprint 4 (Tarefas 1, 2 e 3 / Aceites 1, 2 e 3).
The Agro News — AgroSentimento News.
"""

import re
import unittest
import tempfile
import shutil
from pathlib import Path
from unittest.mock import patch

from analise.email_template import (
    renderizar_termometro_html,
    renderizar_polymarket_html,
    renderizar_newsletter_completa_html,
    COLOR_TERM_GREEN,
    COLOR_TERM_RED,
    COLOR_TERM_GRAY,
)
from analise.email_service import EmailService, enviar_edicao_teste
from coleta.db import DatabaseManager
from tests.db_support import migrate_sqlite_schema


class TestSprint4Aceite1(unittest.TestCase):
    """
    Testes do ACEITE 1:
      - Ausência de scripts JS ou CSS externos.
      - Termômetro horizontal tricolor (Verde, Vermelho, Cinza) com %.
      - Polymarket card com SIM/NÃO % e gatilho.
      - Renderização responsiva.
    """

    def setUp(self):
        self.edicao_mock = {
            "data_edicao": "26/11/2026",
            "titulo": "The Agro News — Teste Unitário",
            "resumo": "Edição de validação para testes unitários.",
            "topicos": [
                {
                    "cluster_id": "cluster-01",
                    "titulo": "Soja em alta com compras chinesas na CBOT",
                    "resumao": "Preços disparam nos portos com apetite de compra da China.",
                    "o_que_aconteceu": "A Bolsa de Chicago registrou forte alta impulsionada por compras asiáticas.",
                    "o_que_muda_pra_voce": "Produtores com grãos no armazém encontram boa janela de venda com prêmios valorizados.",
                    "e_agora": "Monitore os preços nos portos antes de fechar novos contratos.",
                    "fechamento": "Quando a China compra, o agro comemora.",
                    "categoria": "MERCADO",
                    "sentimento": "POSITIVO",
                    "intensidade_sentimento": 85,
                    "justificativa_sentimento": "Alta nos preços de exportação gera ganho direto ao produtor.",
                    "polymarket": {
                        "pergunta": "A saca de soja fechará acima de R$ 140,00 no porto de Paranaguá até sexta-feira?",
                        "prob_sim": 65,
                        "prob_nao": 35,
                        "gatilho_resolucao": "Indicador Cepea/Esalq no porto de Paranaguá na sexta-feira às 18h.",
                        "data_limite": "29/11/2026",
                    },
                }
            ],
        }

    def test_ausencia_total_js_e_css_externo(self):
        """Valida que o HTML não possui tags <script> nem links para CSS externo."""
        html = renderizar_newsletter_completa_html(self.edicao_mock)
        self.assertNotIn("<script", html.lower(), "E-mail não pode conter tags <script>.")
        self.assertNotIn("javascript:", html.lower(), "E-mail não pode conter pseudo-protocolo javascript:.")
        self.assertNotIn('<link rel="stylesheet"', html.lower(), "E-mail não pode conter folhas de estilo externas.")

    def test_termometro_tricolor_e_percentual(self):
        """Valida a presença das três cores e marcações percentuais no Termômetro."""
        html_term = renderizar_termometro_html(
            sentimento="POSITIVO",
            intensidade=80,
            justificativa="Cenário favorável para o produtor.",
        )
        # Verificar cores Verde, Vermelho e Cinza
        self.assertIn(COLOR_TERM_GREEN, html_term)
        self.assertIn(COLOR_TERM_RED, html_term)
        self.assertIn(COLOR_TERM_GRAY, html_term)

        # Verificar legenda percentual
        self.assertIn("Positivo", html_term)
        self.assertIn("Neutro", html_term)
        self.assertIn("Negativo", html_term)
        self.assertIn("TERMÔMETRO SETORIAL", html_term)

    def test_polymarket_botoes_sim_nao_e_gatilho(self):
        """Valida os botões SIM % e NÃO % com soma 100% e gatilho de resolução."""
        html_poly = renderizar_polymarket_html(
            pergunta="A saca de soja superará R$ 140 até sexta?",
            prob_sim=65,
            prob_nao=35,
            gatilho_resolucao="Fechamento do Cepea às 18h.",
            data_limite="28/11/2026",
        )
        self.assertIn("SIM", html_poly)
        self.assertIn("65%", html_poly)
        self.assertIn("NÃO", html_poly)
        self.assertIn("35%", html_poly)
        self.assertIn("Gatilho:", html_poly)
        self.assertIn("Fechamento do Cepea às 18h.", html_poly)

    def test_email_service_disparo_simulado(self):
        """Valida o serviço de e-mail com simulação local (Dry-Run)."""
        with tempfile.TemporaryDirectory() as temp_dir:
            with patch("analise.email_service.LOGS_DIR", Path(temp_dir)):
                service = EmailService(provider="simulado")
                res = service.disparar_edicao(
                    edicao_data=self.edicao_mock,
                    destinatarios=["teste@theagronews.com.br"],
                )
                self.assertTrue(res["sucesso"])
                self.assertEqual(res["provedor"], "simulado (dry-run)")
                self.assertTrue(Path(res["preview_path"]).exists())


class TestSprint4BancoEDiario(unittest.TestCase):
    """
    Testes do ACEITE 2 e ACEITE 3:
      - Tabela de edições e status 'aguardando_aprovacao_curador'.
    """

    def setUp(self):
        self.temp_dir = tempfile.mkdtemp()
        db_path = Path(self.temp_dir) / "test_sprint4.db"
        migrate_sqlite_schema(db_path)
        self.db = DatabaseManager(db_path=db_path)

    def tearDown(self):
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_persistencia_edicao_banco(self):
        db = self.db
        edicao_id = db.salvar_edicao(
            data_edicao="2026-11-26",
            conteudo_json={"teste": True, "topicos": 5},
            status="aguardando_aprovacao_curador",
            titulo="Edição Teste",
        )
        self.assertGreater(edicao_id, 0)

        # Recuperar edição
        edicao = db.obter_edicao_por_data("2026-11-26")
        self.assertIsNotNone(edicao)
        self.assertEqual(edicao["status"], "aguardando_aprovacao_curador")
        self.assertEqual(edicao["titulo"], "Edição Teste")

        # Atualizar status
        sucesso = db.atualizar_status_edicao(edicao_id, "aprovado_enviado")
        self.assertTrue(sucesso)


if __name__ == "__main__":
    unittest.main()
