"""
Suíte de testes de integração ponta a ponta — The Agro News.
Cobre:
  1. Integração Persona Gemini com o pipeline diário
  2. Validação editorial Pydantic e auditoria de qualidade
  3. Exportação e sincronização SQLite -> Portal Astro (SSG)
  4. Bloqueio editorial (não publicação de matérias não aprovadas)
  5. Idempotência e integridade das categorias e dados de demonstração
"""

from __future__ import annotations

import json
import shutil
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import MagicMock, patch

RAIZ = Path(__file__).resolve().parents[1]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from coleta.db import DatabaseManager
from analise.exportador_astro import (
    ExportadorAstro,
    ValidadorSchemaAstro,
    normalizar_categoria,
    normalizar_slug,
    CATEGORIAS_VALIDAS,
)
from Persona.gerar_materia import (
    gerar_materia_para_dados,
    _auditar,
)
from Persona.system_prompt import NewsletterArticle
from scripts.pipeline_diario import PipelineDiarioOrquestrador
from tests.db_support import migrate_sqlite_schema


class TestIntegracaoAstro(unittest.TestCase):
    """Testa a exportação de edições aprovadas do SQLite para o formato do portal Astro."""

    def setUp(self):
        self.tmp_dir = Path(tempfile.mkdtemp(prefix="tan_astro_test_"))
        self.news_dir = self.tmp_dir / "news"
        self.editions_dir = self.tmp_dir / "editions"
        self.exportador = ExportadorAstro(
            news_dir=self.news_dir,
            editions_dir=self.editions_dir,
        )

    def tearDown(self):
        shutil.rmtree(self.tmp_dir, ignore_errors=True)

    def test_bloqueio_edicao_nao_aprovada(self):
        """Edição com status 'aguardando_aprovacao_curador' não pode ser exportada."""
        edicao_pendente = {
            "data_edicao": "2026-11-28",
            "status": "aguardando_aprovacao_curador",
            "titulo": "Edição Não Aprovada",
            "conteudo_json": {"topicos": [{"titulo": "Topico 1"}]},
        }
        with self.assertRaises(PermissionError):
            self.exportador.exportar_edicao(edicao_pendente)

    def test_exportacao_edicao_aprovada_com_sucesso(self):
        """Edição com status aprovado deve ser exportada respeitando o schema do Astro."""
        topicos = [
            {
                "cluster_id": "cluster-2026-11-28-0001",
                "titulo": "Preço da soja dispara no porto de Paranaguá",
                "resumao": "A saca de soja atingiu R$ 145 com compras aquecidas da China.",
                "o_que_aconteceu": "O mercado físico registrou alta firme nas principais praças do Paraná.",
                "o_que_muda_pra_voce": "O produtor que reteve produto agora tem janela lucrativa de venda.",
                "e_agora": "Consulte sua cooperativa e avalie travar parte dos contratos futuros.",
                "fechamento": "Mercado aquecido é oportunidade que não espera.",
                "categoria": "Mercado e Cotações",
                "sentimento": "POSITIVO",
                "intensidade_sentimento": 85,
                "score": 18.5,
                "portais": ["Canal Rural", "Notícias Agrícolas"],
                "polymarket": {
                    "pergunta": "A soja em Paranaguá fechará acima de R$ 145 até sexta?",
                    "prob_sim": 65,
                    "prob_nao": 35,
                    "gatilho_resolucao": "Fechamento Cepea na sexta",
                },
            },
            {
                "cluster_id": "cluster-2026-11-28-0002",
                "titulo": "Chuvas volumosas atingem o Cerrado e aceleram plantio",
                "resumao": "Umidade no solo atinge níveis ideais para a instalação da safra de verão.",
                "o_que_aconteceu": "Precipitações acima de 60mm foram registradas em Goiás e Mato Grosso.",
                "o_que_muda_pra_voce": "Reduz o risco de replantio e estabiliza o calendário agrícola.",
                "e_agora": None,
                "fechamento": "Água na hora certa é garantia de bom início.",
                "categoria": "Clima e Safra",
                "sentimento": "POSITIVO",
                "intensidade_sentimento": 90,
                "score": 15.0,
                "portais": ["Globo Rural", "Agroclima"],
                "polymarket": {
                    "pergunta": "O plantio em Mato Grosso passará de 90% até domingo?",
                    "prob_sim": 80,
                    "prob_nao": 20,
                    "gatilho_resolucao": "Boletim IMEA",
                },
            },
        ]

        edicao_aprovada = {
            "data_edicao": "2026-11-28",
            "status": "aprovado_curador",
            "titulo": "The Agro News — Edição de 28/11/2026",
            "resumo": "As principais notícias do agro nacional.",
            "conteudo_json": {"topicos": topicos},
        }

        res = self.exportador.exportar_edicao(edicao_aprovada)
        self.assertEqual(res["status"], "SUCESSO")
        self.assertEqual(len(res["noticias_exportadas"]), 2)

        # Verificar arquivo da edição
        ed_file = self.editions_dir / "edition-2026-11-28.json"
        self.assertTrue(ed_file.exists())
        ed_json = json.loads(ed_file.read_text(encoding="utf-8"))
        ValidadorSchemaAstro.validar_edition(ed_json)
        self.assertEqual(ed_json["id"], "edition-2026-11-28")
        self.assertEqual(len(ed_json["news"]), 2)

        # Verificar arquivos das notícias
        for n_id in res["noticias_exportadas"]:
            n_file = self.news_dir / f"{n_id}.json"
            self.assertTrue(n_file.exists())
            n_json = json.loads(n_file.read_text(encoding="utf-8"))
            ValidadorSchemaAstro.validar_news(n_json)
            self.assertIn(n_json["category"], CATEGORIAS_VALIDAS)
            self.assertIn(n_json["nlp"]["sentiment"], {"positive", "negative", "neutral"})

    def test_sentimento_ausente_e_omitido_no_contrato_nlp(self):
        edicao = {
            "data_edicao": "2026-11-30",
            "status": "aprovado",
            "conteudo_json": {
                "topicos": [
                    {
                        "titulo": "Notícia sem classificação de sentimento",
                        "resumao": "Resumo editorial de teste.",
                        "categoria": "Agricultura",
                    }
                ]
            },
        }

        self.exportador.exportar_edicao(edicao)
        news_path = self.news_dir / "real-news-2026-11-30-1.json"
        news = json.loads(news_path.read_text(encoding="utf-8"))
        self.assertNotIn("sentiment", news["nlp"])

        news["nlp"]["sentiment"] = None
        with self.assertRaisesRegex(ValueError, "Sentimento inválido"):
            ValidadorSchemaAstro.validar_news(news)

    def test_idempotencia_sem_duplicacao(self):
        """Exportar a mesma edição 2 vezes deve manter exatamente os mesmos arquivos sem duplicatas."""
        edicao = {
            "data_edicao": "2026-11-29",
            "status": "aprovado",
            "titulo": "Edição Idempotente",
            "conteudo_json": {
                "topicos": [
                    {
                        "cluster_id": "cluster-1",
                        "titulo": "Notícia única de teste",
                        "resumao": "Resumo teste.",
                        "categoria": "Pecuária",
                        "sentimento": "NEUTRO",
                    }
                ]
            },
        }

        # Primeira exportação
        res1 = self.exportador.exportar_edicao(edicao)
        # Segunda exportação
        res2 = self.exportador.exportar_edicao(edicao)

        self.assertEqual(res1["noticias_exportadas"], res2["noticias_exportadas"])
        news_files = list(self.news_dir.glob("*.json"))
        self.assertEqual(len(news_files), 1)

    def test_mapeamento_categorias_e_slugs(self):
        """Todos os macrotemas devem mapear para categorias aceitas pelo Astro."""
        mapeamentos = [
            ("Mercado e Cotações", "mercado"),
            ("Clima e Safra", "clima"),
            ("Políticas e Financiamento", "politica"),
            ("Pecuária", "pecuaria"),
            ("Insumos e Tecnologia", "tecnologia"),
            ("Geral", "agricultura"),
            ("Sustentabilidade", "sustentabilidade"),
        ]
        for macro, esperado in mapeamentos:
            cat = normalizar_categoria(macro)
            self.assertEqual(cat, esperado)
            self.assertIn(cat, CATEGORIAS_VALIDAS)

        slug = normalizar_slug("Atenção! Soja & Milho sobem 10% no Paraná.")
        self.assertEqual(slug, "atencao-soja-milho-sobem-10-no-parana")


class TestIntegracaoPersona(unittest.TestCase):
    """Testa a integração da Persona Gemini e sua auditoria editorial."""

    def test_geracao_persona_com_mock(self):
        """Simula resposta do Gemini e valida a auditoria editorial Pydantic."""
        resposta_simulada = {
            "titulo": "China compra soja à vontade e o preço agradece",
            "resumao": "A China fechou compra de 470 mil toneladas de soja americana, e esse apetite fez o preço subir quase 10% no Brasil.",
            "o_que_aconteceu": "O USDA, o departamento de agricultura dos Estados Unidos que monitora o mercado global de grãos, confirmou a venda de quase meio milhão de toneladas. Por aqui, o reflexo foi imediato na ponta: em Sorriso, no Mato Grosso, a saca fechou setembro cotada a R$ 142, engatando uma subida firme de quase 10% no mês. Em Passo Fundo, no Rio Grande do Sul, a cotação acompanhou o ritmo e encostou nos R$ 137. É como quando o comprador maior da região resolve arrematar todos os lotes da feirinha logo cedo: os preços sobem na hora para todo mundo.",
            "o_que_muda_pra_voce": "Se você ainda tem soja guardada no armazém ou na cooperativa, essa valorização abre uma janela favorável para desovar lotes com margem melhor. Para quem já está preparando as máquinas para o plantio da safra nova, esse fôlego nas cotações ajuda a amortecer os custos com adubos e sementes, que continuam pesando no bolso da família. Quem vendeu tudo na baixa agora lamenta, mas quem guardou tem motivo para respirar aliviado.",
            "e_agora": "Procure a sua cooperativa ou o corretor de confiança até o fim da semana para simular os preços no balcão e travar os lotes necessários para cobrir os custos imediatos da safra.",
            "fechamento": "O mercado sobe quando a China resolve sair de casa. Aproveite enquanto o vizinho está com fome.",
        }

        mock_client = MagicMock()
        mock_response = MagicMock()
        mock_response.text = json.dumps(resposta_simulada, ensure_ascii=False)
        mock_client.models.generate_content.return_value = mock_response

        resultado = gerar_materia_para_dados(
            cluster="Mercado e Cotações",
            titulo="China compra soja em Chicago e preços disparam",
            lead="Preços sobem no porto de Paranaguá após compras internacionais.",
            corpo="Texto detalhado sobre as cotações de soja e demanda externa.",
            relacionadas=["Soja em alta no Rio Grande do Sul"],
            data="29/11/2026",
            client=mock_client,
        )

        self.assertIn("artigo", resultado)
        artigo: NewsletterArticle = resultado["artigo"]
        self.assertEqual(artigo.titulo, resposta_simulada["titulo"])

        auditoria = resultado["auditoria"]
        self.assertEqual(auditoria["status"], "[APROVADO]")
        self.assertTrue(auditoria["checks"]["titulo_ate_10_palavras"])
        self.assertTrue(auditoria["checks"]["resumao_ate_25_palavras"])
        self.assertTrue(auditoria["checks"]["tamanho_entre_180_e_300"])

    def test_rejeicao_auditoria_resumao_longo(self):
        """Artigo que excede limite de palavras no resumão deve ser reprovado na auditoria."""
        artigo_invalido = NewsletterArticle(
            titulo="Título curto",
            resumao="Este é um resumão propositalmente gigantesco feito com muitas palavras para garantir que ultrapasse o limite de vinte e cinco palavras estabelecido pela regra editorial oficial da newsletter diária The News Agro.",
            o_que_aconteceu="Fatos claros e diretos em três frases sucintas com uma analogia simples sobre a roça.",
            o_que_muda_pra_voce="O pequeno produtor sentirá o reflexo direto no bolso na compra dos fertilizantes.",
            e_agora=None,
            fechamento=None,
        )
        audit = _auditar(artigo_invalido)
        self.assertEqual(audit["status"], "[REPROVADO]")
        self.assertFalse(audit["checks"]["resumao_ate_25_palavras"])


class TestSincronizacaoBanco(unittest.TestCase):
    """Testa a integridade e sincronização de estados no SQLite."""

    def setUp(self):
        self.tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self.tmp.close()
        self.db_path = Path(self.tmp.name)
        migrate_sqlite_schema(self.db_path)
        self.db = DatabaseManager(db_path=self.db_path)

    def tearDown(self):
        for s in ("", "-wal", "-shm"):
            p = Path(str(self.db_path) + s)
            if p.exists():
                try:
                    p.unlink()
                except OSError:
                    pass

    def test_sincronizacao_completa_de_aprovacao(self):
        """sincronizar_aprovacao_edicao deve atualizar edicoes, edicao_diaria e artigos simultaneamente."""
        # Inserir artigo
        self.db.inserir_artigo(
            portal_nome="Canal Rural",
            url="https://example.com/artigo-sinc-1",
            titulo="Artigo Central Teste",
            lead="Lead teste",
            corpo_texto="Corpo teste",
        )
        with self.db.get_connection() as conn:
            artigo = conn.execute("SELECT id FROM artigos LIMIT 1").fetchone()
            assert artigo is not None
            artigo_id = artigo["id"]

        data_ed = "2026-11-29"
        # Inserir edicao_diaria
        self.db.salvar_edicao_diaria(
            data_edicao=data_ed,
            stories=[
                {
                    "posicao": 1,
                    "cluster_id": "cluster-1",
                    "artigo_central_id": artigo_id,
                    "macro_tema": "Mercado e Cotações",
                    "score": 15.0,
                }
            ],
        )

        # Inserir edicoes
        self.db.salvar_edicao(
            data_edicao=data_ed,
            conteudo_json={"topicos": []},
            status="aguardando_aprovacao_curador",
        )

        # Sincronizar aprovação
        self.db.sincronizar_aprovacao_edicao(data_ed, novo_status="aprovado_curador")

        # Verificar todos os 3 registros
        ed = self.db.obter_edicao_por_data(data_ed)
        assert ed is not None
        self.assertEqual(ed["status"], "aprovado_curador")

        stories = self.db.obter_edicao_diaria(data_ed)
        assert stories is not None
        self.assertEqual(stories[0]["aprovado"], 1)

        with self.db.get_connection() as conn:
            art = conn.execute("SELECT aprovado_curador FROM artigos WHERE id=?", (artigo_id,)).fetchone()
            assert art is not None
            self.assertEqual(art["aprovado_curador"], 1)


class TestPipelineDiarioGuards(unittest.TestCase):
    def test_editorial_date_override_accepts_iso_and_brazilian_formats(self):
        from scripts.pipeline_diario import _data_edicao

        self.assertEqual(_data_edicao("2026-11-29"), date(2026, 11, 29))
        self.assertEqual(_data_edicao("29/11/2026"), date(2026, 11, 29))
        with self.assertRaisesRegex(ValueError, "YYYY-MM-DD ou DD/MM/YYYY"):
            _data_edicao("29-11-2026")

    def test_existing_edition_prevents_duplicate_daily_generation(self):
        db = MagicMock()
        db.obter_edicao_por_data.return_value = {"id": 123}
        with patch("scripts.pipeline_diario.require_production_pipeline_authorization"):
            result = PipelineDiarioOrquestrador(db=db).executar_ciclo(
                data_edicao_override="2026-11-29"
            )

        self.assertEqual(result["status"], "EDICAO_JA_EXISTENTE")
        self.assertEqual(result["edicao_id"], 123)
        db.obter_edicao_por_data.assert_called_once_with("2026-11-29")
        db.obter_artigos_ultimas_24h.assert_not_called()


if __name__ == "__main__":
    unittest.main()
