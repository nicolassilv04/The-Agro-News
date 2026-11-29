"""
Bateria de testes automatizados para validação dos critérios de aceite:
1. Agendador em background com disparos a cada 3 horas.
2. Verificação prévia no banco para não reprocessar links já existentes.
3. Sistema de log registrando horários de início e término, volume de matérias coletadas e exceções.
4. Autonomia de 48h e integridade dos dados (sem duplicação de URLs).
5. Suporte ao catálogo expandido de ~50 fontes segmentadas por verticais (Brasil, Pecuária, Business, International).
Sprint 2 - Dupla A (Card 8.7).
"""

import os
import shutil
import tempfile
import unittest
import logging
from datetime import datetime, timezone, timedelta
from pathlib import Path
from unittest.mock import MagicMock, patch

from apscheduler.triggers.interval import IntervalTrigger

from coleta.config import PORTAIS_CONFIG, INTERVALO_HORAS_PADRAO
from coleta.db import DatabaseManager
from coleta.scrapers import ArticleCandidate, ScrapedArticle, AgroScraper
from coleta.pipeline import PipelineColeta
from coleta.agendador import AgendadorColeta, configurar_logging
from tests.db_support import migrate_sqlite_schema


class TestColetaAgendador(unittest.TestCase):

    def setUp(self):
        # Cria diretório temporário para banco e logs isolados
        self.temp_dir = tempfile.mkdtemp()
        self.db_path = Path(self.temp_dir) / "test_tan.db"
        migrate_sqlite_schema(self.db_path)
        self.db = DatabaseManager(db_path=self.db_path)

    def tearDown(self):
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    # --------------------------------------------------------------------------
    # 1. VALIDAÇÃO DO CATÁLOGO DE ~50 SITES E VERTICAIS
    # --------------------------------------------------------------------------
    def test_catalogo_expandido_possui_pelo_menos_50_fontes(self):
        """Valida se o catálogo de fontes foi expandido para pelo menos 50 portais confiáveis."""
        total_portais = len(PORTAIS_CONFIG)
        self.assertGreaterEqual(
            total_portais,
            50,
            f"O catálogo deveria ter pelo menos 50 fontes, mas possui {total_portais}.",
        )

    def test_distribuicao_equilibrada_das_verticais(self):
        """Valida se as 4 verticais pretendidas possuem cobertura significativa."""
        categorias = [cfg.get("categoria") for cfg in PORTAIS_CONFIG.values()]
        self.assertGreaterEqual(categorias.count("brasil"), 10, "Vertical Brasil insuficiente")
        self.assertGreaterEqual(categorias.count("pecuaria"), 10, "Vertical Pecuária insuficiente")
        self.assertGreaterEqual(categorias.count("business"), 10, "Vertical Business insuficiente")
        self.assertGreaterEqual(categorias.count("international"), 10, "Vertical International insuficiente")

    # --------------------------------------------------------------------------
    # 2. TESTES DO AGENDADOR (APScheduler a cada 3 horas)
    # --------------------------------------------------------------------------
    def test_agendador_configurado_para_tres_horas(self):
        """Valida se o agendador configura o intervalo padrão de 3 horas."""
        agendador = AgendadorColeta(intervalo_horas=3, db_manager=self.db)
        self.assertEqual(agendador.intervalo_horas, 3)

        # Simula a adição do job no scheduler
        trigger = IntervalTrigger(hours=agendador.intervalo_horas)
        job = agendador.scheduler.add_job(
            func=agendador.executar_tarefa_agendada,
            trigger=trigger,
            id="job_test",
        )
        self.assertIsNotNone(job)
        self.assertEqual(job.trigger.interval.total_seconds(), 3 * 3600)

    # --------------------------------------------------------------------------
    # 3. TESTES DE VERIFICAÇÃO PRÉVIA E NÃO-DUPLICAÇÃO DE URLS
    # --------------------------------------------------------------------------
    def test_verificacao_previa_identifica_urls_existentes(self):
        """Valida que o banco e o método de triagem identificam URLs já salvas."""
        url_teste = "https://theagribiz.com/mercado/soja-alta-historica"
        self.assertFalse(self.db.url_existe(url_teste))

        # Insere a matéria
        inserido = self.db.inserir_artigo(
            portal_nome="TheAgriBiz",
            url=url_teste,
            titulo="Soja bate recorde histórico",
            lead="Preços sobem impulsionados pela demanda chinesa",
            corpo_texto="O mercado de grãos registrou movimentação atípica...",
            categoria="business",
            idioma="pt",
        )
        self.assertTrue(inserido)

        # Verificação prévia agora deve retornar True
        self.assertTrue(self.db.url_existe(url_teste))

        # Teste de busca em lote
        lote_candidato = [
            url_teste,
            "https://theagribiz.com/mercado/milho-exportacoes",
            "https://agfeed.com.br/boi-gordo-valorizacao",
        ]
        existentes = self.db.obter_urls_existentes(lote_candidato)
        self.assertIn(url_teste, existentes)
        self.assertEqual(len(existentes), 1)

    def test_banco_bloqueia_duplicatas_sem_gerar_excecao(self):
        """Valida que reinserir a mesma URL é ignorado sem travar o pipeline."""
        url = "https://agfeed.com.br/noticia-exemplo-01"

        ok1 = self.db.inserir_artigo(
            portal_nome="AgFeed",
            url=url,
            titulo="Primeira versão",
            lead="Lead 1",
            corpo_texto="Corpo 1",
            categoria="business",
        )
        self.assertTrue(ok1)

        # Tentativa de duplicata: deve retornar False e não estourar erro
        ok2 = self.db.inserir_artigo(
            portal_nome="AgFeed",
            url=url,
            titulo="Segunda versão com mesmo link",
            lead="Lead 2",
            corpo_texto="Corpo 2",
            categoria="business",
        )
        self.assertFalse(ok2)

        # Total no banco deve ser rigorosamente 1
        stats = self.db.obter_estatisticas()
        self.assertEqual(stats["total_artigos"], 1)

    def test_pipeline_descarta_links_existentes_antes_da_extracao(self):
        """
        Valida que o pipeline faz a triagem prévia: não chama o scraper pesado
        para matérias que já constam no banco de dados.
        """
        url_existente = "https://canalrural.com.br/noticia-1"
        url_nova = "https://canalrural.com.br/noticia-2"

        # Cadastra previamente url_existente no banco
        self.db.inserir_artigo(
            portal_nome="Canal Rural",
            url=url_existente,
            titulo="Notícia 1",
            lead="Lead 1",
            corpo_texto="Corpo 1",
            categoria="brasil",
        )

        # Mock do scraper
        mock_scraper = MagicMock(spec=AgroScraper)
        mock_scraper.descobrir_candidatos.return_value = [
            ArticleCandidate("Canal Rural", url_existente, "Notícia 1", categoria="brasil"),
            ArticleCandidate("Canal Rural", url_nova, "Notícia 2 Nova", categoria="brasil"),
        ]

        # O scraper só deve ser chamado para extrair a nova!
        mock_scraper.extrair_artigo.return_value = ScrapedArticle(
            portal_nome="Canal Rural",
            url=url_nova,
            titulo="Notícia 2 Nova",
            lead="Lead 2",
            corpo_texto="Texto completo da matéria 2",
            categoria="brasil",
        )

        pipeline = PipelineColeta(db=self.db, scraper=mock_scraper)

        with patch("coleta.pipeline.PORTAIS_CONFIG", {"Canal Rural": {"categoria": "brasil"}}):
            metricas = pipeline.executar_ciclo()

        # Verificações
        self.assertEqual(metricas["total_encontradas"], 2)
        self.assertEqual(metricas["total_ignoradas"], 1)
        self.assertEqual(metricas["total_novas"], 1)

        # Garantir que extrair_artigo foi chamado apenas 1 vez (para a URL nova)
        self.assertEqual(mock_scraper.extrair_artigo.call_count, 1)
        chamada_arg = mock_scraper.extrair_artigo.call_args[0][0]
        self.assertEqual(chamada_arg.url, url_nova)

    # --------------------------------------------------------------------------
    # 4. TESTES DO SISTEMA DE LOG, AUDITORIA E REGISTRO DE MÉTRICAS
    # --------------------------------------------------------------------------
    def test_sistema_de_log_registra_horarios_volume_e_status(self):
        """Valida o registro de início, fim, volume de matérias e auditoria."""
        mock_scraper = MagicMock(spec=AgroScraper)
        mock_scraper.descobrir_candidatos.return_value = [
            ArticleCandidate("BeefPoint", "https://beefpoint.com.br/noticia-a", "A", categoria="pecuaria"),
            ArticleCandidate("BeefPoint", "https://beefpoint.com.br/noticia-b", "B", categoria="pecuaria"),
        ]
        mock_scraper.extrair_artigo.side_effect = [
            ScrapedArticle("BeefPoint", "https://beefpoint.com.br/noticia-a", "A", "Lead A", "Corpo A", categoria="pecuaria"),
            ScrapedArticle("BeefPoint", "https://beefpoint.com.br/noticia-b", "B", "Lead B", "Corpo B", categoria="pecuaria"),
        ]

        pipeline = PipelineColeta(db=self.db, scraper=mock_scraper)

        with patch("coleta.pipeline.PORTAIS_CONFIG", {"BeefPoint": {"categoria": "pecuaria"}}):
            metricas = pipeline.executar_ciclo()

        self.assertIsNotNone(metricas["inicio_em"])
        self.assertIsNotNone(metricas["fim_em"])
        self.assertGreaterEqual(metricas["duracao_segundos"], 0.0)
        self.assertEqual(metricas["total_novas"], 2)
        self.assertEqual(metricas["status"], "SUCESSO")

        # Verifica auditoria persistida no banco
        stats = self.db.obter_estatisticas()
        ultima = stats["ultima_execucao"]
        self.assertIsNotNone(ultima)
        self.assertEqual(ultima["total_novas"], 2)
        self.assertEqual(ultima["status"], "SUCESSO")
        self.assertIn("pecuaria", stats["artigos_por_categoria"])

    def test_resiliencia_e_captura_de_excecoes_sem_abortar_pipeline(self):
        """
        Valida que falhas temporárias em portais são tratadas como exceções controladas
        e o pipeline continua executando os demais portais com tolerância total a falhas.
        """
        mock_scraper = MagicMock(spec=AgroScraper)

        def side_effect_descobrir(portal_nome, limite=10):
            if portal_nome == "PortalComErro":
                raise ConnectionError("Timeout de conexão na rede remota")
            return [ArticleCandidate(portal_nome, "https://portal.com/n1", "Notícia Normal", categoria="brasil")]

        mock_scraper.descobrir_candidatos.side_effect = side_effect_descobrir
        mock_scraper.extrair_artigo.return_value = ScrapedArticle(
            "PortalNormal", "https://portal.com/n1", "T", "L", "Texto", categoria="brasil"
        )

        pipeline = PipelineColeta(db=self.db, scraper=mock_scraper)

        config_portais = {
            "PortalComErro": {"categoria": "brasil"},
            "PortalNormal": {"categoria": "brasil"},
        }

        with patch("coleta.pipeline.PORTAIS_CONFIG", config_portais):
            metricas = pipeline.executar_ciclo()

        # O pipeline NÃO explodiu, capturou o erro e continuou
        self.assertEqual(metricas["total_erros"], 1)
        self.assertEqual(metricas["total_novas"], 1)
        self.assertEqual(metricas["status"], "ERRO_PARCIAL")

        # Verifica que o erro foi registrado na tabela de auditoria
        stats = self.db.obter_estatisticas()
        self.assertEqual(stats["ultima_execucao"]["total_erros"], 1)
        self.assertEqual(stats["ultima_execucao"]["status"], "ERRO_PARCIAL")

    # --------------------------------------------------------------------------
    # 5. SIMULAÇÃO DE CRITÉRIO DE ACEITE: 48 HORAS ININTERRUPTAS
    # --------------------------------------------------------------------------
    def test_simulacao_autonoma_48_horas_sem_duplicacao(self):
        """
        Simula a execução ininterrupta de 48 horas (16 ciclos consecutivos a cada 3 horas).
        Garante que:
        - O pipeline executa todos os 16 ciclos com sucesso e sem travamentos.
        - Notícias que aparecem em múltiplos ciclos não são duplicadas.
        - O volume no banco cresce de forma condizente e controlada.
        """
        ciclos_48h = 48 // 3  # 16 ciclos
        mock_scraper = MagicMock(spec=AgroScraper)

        # Simulação: No ciclo 0 aparecem notícias A, B, C.
        # No ciclo 1 aparecem A (repetida), B (repetida), D (nova).
        # A cada ciclo subsequente, aparecem 2 matérias repetidas e 1 matéria nova.
        historico_novas_criadas = []

        def side_effect_ciclo(portal_nome, limite=10):
            # Obtém qual é o número do ciclo simulado via chamada
            ciclo_atual = len(mock_scraper.descobrir_candidatos.mock_calls) - 1
            urls_rodada = [
                f"https://agro.com/perene-01",  # sempre presente
                f"https://agro.com/noticia-ciclo-{ciclo_atual}",  # nova neste ciclo
            ]
            return [
                ArticleCandidate(portal_nome, u, f"Titulo {u}", categoria="brasil")
                for u in urls_rodada
            ]

        mock_scraper.descobrir_candidatos.side_effect = side_effect_ciclo
        mock_scraper.extrair_artigo.side_effect = lambda cand: ScrapedArticle(
            cand.portal_nome, cand.url, cand.titulo_sugerido, "Lead", "Texto longo do artigo", categoria=cand.categoria
        )

        pipeline = PipelineColeta(db=self.db, scraper=mock_scraper)

        with patch("coleta.pipeline.PORTAIS_CONFIG", {"AgroSimulado": {"categoria": "brasil"}}):
            for i in range(ciclos_48h):
                resumo = pipeline.executar_ciclo()
                if i == 0:
                    # No 1º ciclo, tanto a perene quanto a notícia do ciclo 0 entram
                    self.assertEqual(resumo["total_novas"], 2)
                    self.assertEqual(resumo["total_ignoradas"], 0)
                else:
                    # Nos ciclos seguintes, a perene é IGNORADA e apenas a do ciclo novo entra
                    self.assertEqual(resumo["total_novas"], 1)
                    self.assertEqual(resumo["total_ignoradas"], 1)

        # Total esperado no banco: 1 perene + 16 notícias específicas = 17 artigos únicos
        stats = self.db.obter_estatisticas()
        self.assertEqual(stats["total_artigos"], 17)

        # Verificar se as 16 execuções de auditoria foram registradas no banco
        with self.db.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT COUNT(*) AS total_exec FROM coleta_execucoes;")
            total_exec = cursor.fetchone()["total_exec"]
            self.assertEqual(total_exec, 16)


if __name__ == "__main__":
    unittest.main()
