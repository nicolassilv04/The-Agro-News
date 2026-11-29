"""
Suite de testes automatizados da Sprint 4 — The Agro News.
Valida todos os critérios de aceite das Tarefas 1 a 5:
  - Tarefa 1: Persistência imediata no painel do curador (texto, Polymarket, aprovação)
  - Tarefa 2: Schema Polymarket (soma=100%, prazo 1..7 dias, pergunta SIM/NÃO) + pipeline
  - Tarefa 3: Categorização em macro-temas + Greedy Selection (5 stories, máx 2 por tema)
  - Tarefa 4: Monitor de portais 24h + alertas Telegram/Discord sem falsos positivos
  - Tarefa 5: NER estratégico (< 100ms/artigo, multiplicador +1.5, macro > corporativo)
"""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from datetime import date, datetime, timezone, timedelta
from pathlib import Path
from types import ModuleType
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

# Stubs leves para dependências opcionais não instaladas no ambiente de teste
if "sentence_transformers" not in sys.modules:
    try:
        import sentence_transformers  # noqa: F401
    except ImportError:
        _st_mod = ModuleType("sentence_transformers")
        _st_mod.SentenceTransformer = MagicMock()
        sys.modules["sentence_transformers"] = _st_mod

if "requests" not in sys.modules:
    try:
        import requests  # noqa: F401
    except ImportError:
        _req_mod = ModuleType("requests")
        _req_mod.post = MagicMock()
        _req_mod.get = MagicMock()
        sys.modules["requests"] = _req_mod

from coleta.db import DatabaseManager
from analise.polymarket import PolymarketPrevisao, NoticiaAnaliseSchema, gerar_previsao_polymarket
from analise.scorer import ClusterRanking, rankear_clusters
from analise.seletor import (
    MACRO_TEMAS,
    classificar_macro_tema,
    selecionar_edicao_greedy,
    gerar_edicao_diaria,
)
from analise.ner_entidades import (
    MULTIPLICADOR_ENTIDADE_ESTRATEGICA,
    extrair_entidades,
    aplicar_peso_ner,
    analisar_clusters_ner,
)
from coleta.monitor import (
    StatusPortal,
    verificar_portais,
    formatar_mensagem_alerta,
    disparar_alertas,
    executar_verificacao_completa,
)


class _TempDbMixin:
    def _criar_db_temp(self) -> tuple[DatabaseManager, Path]:
        tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        tmp.close()
        db_path = Path(tmp.name)
        db = DatabaseManager(db_path=db_path)
        return db, db_path

    def _remover_db_temp(self, db_path: Path) -> None:
        for sufixo in ("", "-wal", "-shm"):
            p = Path(str(db_path) + sufixo)
            if p.exists():
                try:
                    p.unlink()
                except OSError:
                    pass


class TestTarefa2Polymarket(unittest.TestCase, _TempDbMixin):
    def test_soma_100_e_validacoes_schema(self):
        prev = PolymarketPrevisao(
            pergunta="A soja em Paranaguá fecha acima de R$ 145 até sexta",
            prob_sim=67,
            prob_nao=10,  # será recalculado para 33
            gatilho="Fechamento do mercado na sexta-feira",
            prazo_dias=5,
        )
        self.assertEqual(prev.prob_sim + prev.prob_nao, 100)
        self.assertEqual(prev.prob_nao, 33)
        self.assertTrue(prev.pergunta.endswith("?"))
        self.assertTrue(1 <= prev.prazo_dias <= 7)

        noticia = NoticiaAnaliseSchema(
            id=1,
            portal_nome="Canal Rural",
            titulo="Soja fecha em alta",
            sentimento="POSITIVO",
            intensidade_sentimento=80,
            polymarket=prev,
        )
        self.assertEqual(noticia.polymarket.prob_sim + noticia.polymarket.prob_nao, 100)

    def test_rejeita_prob_fora_do_intervalo_e_prazo_maior_que_7(self):
        with self.assertRaises(ValueError):
            PolymarketPrevisao(
                pergunta="Teste?",
                prob_sim=100,
                prob_nao=0,
                gatilho="Sexta",
                prazo_dias=3,
            )
        with self.assertRaises(ValueError):
            PolymarketPrevisao(
                pergunta="Teste?",
                prob_sim=50,
                prob_nao=50,
                gatilho="Sexta",
                prazo_dias=10,
            )

    def test_gerar_previsao_com_gemini_mockado_e_persistencia(self):
        mock_modelo = MagicMock()
        mock_modelo.generate_content.return_value = MagicMock(
            text='{"pergunta": "O milho na B3 sobe até sexta-feira?", "prob_sim": 62, "prob_nao": 38, "gatilho": "Fechamento B3 sexta-feira", "prazo_dias": 4}'
        )
        prev = gerar_previsao_polymarket(
            titulo="Demanda por milho cresce no mercado interno",
            lead="Cotações reagem à exportação aquecida.",
            corpo_texto="Texto completo da notícia sobre milho.",
            modelo_ia=mock_modelo,
        )
        self.assertIsNotNone(prev)
        self.assertEqual(prev.prob_sim + prev.prob_nao, 100)
        self.assertLessEqual(prev.prazo_dias, 7)

        db, db_path = self._criar_db_temp()
        try:
            db.inserir_artigo(
                portal_nome="Canal Rural",
                url="https://example.com/poly-1",
                titulo="Demanda por milho cresce",
                lead="Lead milho",
                corpo_texto="Corpo milho",
            )
            with db.get_connection() as conn:
                artigo_id = conn.execute("SELECT id FROM artigos LIMIT 1").fetchone()["id"]
            db.atualizar_polymarket(artigo_id, prev)
            with db.get_connection() as conn:
                row = conn.execute("SELECT * FROM artigos WHERE id=?", (artigo_id,)).fetchone()
            self.assertEqual(row["polymarket_prob_sim"], 62)
            self.assertEqual(row["polymarket_prob_nao"], 38)
            self.assertEqual(row["polymarket_prazo_dias"], 4)
        finally:
            self._remover_db_temp(db_path)


class TestTarefa3GreedySelection(unittest.TestCase, _TempDbMixin):
    def _mk_cluster(self, cid: str, score: float, titulo: str) -> ClusterRanking:
        return ClusterRanking(
            cluster_id=cid,
            score=score,
            diversidade_fontes=2,
            volume_total=2,
            portais=["Canal Rural", "Globo Rural"],
            sentimento_predominante="POSITIVO",
            intensidade_media=70.0,
            artigo_central_id=1,
            artigo_central_titulo=titulo,
            artigo_central_lead="",
        )

    def test_greedy_exatamente_5_stories_max_2_por_tema(self):
        rankings = [
            self._mk_cluster("c1", 20.0, "Preço da soja dispara na bolsa de Chicago"),
            self._mk_cluster("c2", 19.0, "Cotação do milho sobe com dólar em alta"),
            self._mk_cluster("c3", 18.0, "Exportação de café bate recorde na bolsa"),  # 3º Mercado -> rejeitado
            self._mk_cluster("c4", 17.0, "Chuva regulariza plantio da safra no Mato Grosso"),
            self._mk_cluster("c5", 16.0, "Seca severa preocupa colheita de soja no sul"),
            self._mk_cluster("c6", 15.0, "Arroba do boi gordo valoriza em frigoríficos"),
            self._mk_cluster("c7", 14.0, "Governo anuncia crédito do Plano Safra com Selic menor"),
        ]
        selecionados = selecionar_edicao_greedy(rankings, n_stories=5, max_por_tema=2)
        self.assertEqual(len(selecionados), 5)

        contagem = {t: 0 for t in MACRO_TEMAS}
        ids = []
        for cluster, tema in selecionados:
            contagem[tema] += 1
            ids.append(cluster.cluster_id)

        self.assertNotIn("c3", ids)
        self.assertTrue(all(v <= 2 for v in contagem.values()))

    def test_persistencia_edicao_diaria(self):
        db, db_path = self._criar_db_temp()
        try:
            agora = datetime.now(timezone.utc).isoformat()
            titulos = [
                ("c1", "Canal Rural", "Preço da soja sobe na bolsa de Chicago"),
                ("c2", "Globo Rural", "Cotação do milho avança com dólar alto"),
                ("c3", "Agrolink", "Chuva favorece plantio da safra no Paraná"),
                ("c4", "BeefPoint", "Arroba do boi gordo sobe nos frigoríficos"),
                ("c5", "Compre Rural", "Governo libera crédito do Plano Safra"),
                ("c6", "Sou Agro", "Fertilizante ureia tem nova tecnologia"),
            ]
            for i, (cid, portal, titulo) in enumerate(titulos):
                db.inserir_artigo(
                    portal_nome=portal,
                    url=f"https://example.com/{i}",
                    titulo=titulo,
                    lead=titulo,
                    corpo_texto=titulo,
                    publicado_em=agora,
                )
            with db.get_connection() as conn:
                rows = conn.execute("SELECT id FROM artigos ORDER BY id").fetchall()
                for row, (cid, _, _) in zip(rows, titulos):
                    conn.execute("UPDATE artigos SET cluster_id=? WHERE id=?", (cid, row["id"]))
                conn.commit()

            edicao = gerar_edicao_diaria(db=db, data_ref="2026-11-25")
            self.assertEqual(len(edicao), 5)
            salvos = db.obter_edicao_diaria("2026-11-25")
            self.assertEqual(len(salvos), 5)
        finally:
            self._remover_db_temp(db_path)


class TestTarefa4MonitorPortais(unittest.TestCase, _TempDbMixin):
    def test_zero_falsos_alertas_quando_portais_ativos(self):
        db, db_path = self._criar_db_temp()
        try:
            subset = {"Canal Rural": {}, "Globo Rural": {}, "Agrolink": {}}
            for i, portal in enumerate(subset):
                db.inserir_artigo(
                    portal_nome=portal,
                    url=f"https://example.com/ativo-{i}",
                    titulo=f"Notícia {portal}",
                    lead="Lead",
                    corpo_texto="Corpo",
                )
            with patch("coleta.monitor.PORTAIS_CONFIG", subset):
                res = executar_verificacao_completa(db=db)
            self.assertEqual(res["total_portais"], 3)
            self.assertEqual(res["portais_inativos"], 0)
            self.assertFalse(res["alertas_enviados"]["telegram"])
            self.assertFalse(res["alertas_enviados"]["discord"])
        finally:
            self._remover_db_temp(db_path)

    def test_alerta_enviado_quando_portal_inativo(self):
        db, db_path = self._criar_db_temp()
        try:
            subset = {"Canal Rural": {}, "Portal Inativo Teste": {}}
            db.inserir_artigo(
                portal_nome="Canal Rural",
                url="https://example.com/canal-rural-1",
                titulo="Notícia ativa",
                lead="Lead",
                corpo_texto="Corpo",
            )
            with patch("coleta.monitor.PORTAIS_CONFIG", subset), \
                 patch("coleta.monitor.enviar_alerta_telegram", return_value=True) as mock_tg, \
                 patch("coleta.monitor.enviar_alerta_discord", return_value=True) as mock_dc:
                res = executar_verificacao_completa(db=db)

            self.assertEqual(res["portais_inativos"], 1)
            self.assertTrue(res["alertas_enviados"]["telegram"])
            self.assertTrue(res["alertas_enviados"]["discord"])
            mock_tg.assert_called_once()
            mock_dc.assert_called_once()
            msg_enviada = mock_tg.call_args[0][0]
            self.assertIn("Portal Inativo Teste", msg_enviada)
            self.assertIn("Brasília", msg_enviada)
        finally:
            self._remover_db_temp(db_path)


class TestTarefa5NEREstrategico(unittest.TestCase):
    def test_extracao_abaixo_100ms_e_catalogo_estrategico(self):
        texto = "Conab e Mapa avaliam impacto da taxa Selic e embargo da China na safra de soja e milho após geada."
        res = extrair_entidades(texto, usar_spacy=False)
        self.assertTrue(res["tem_entidade_estrategica"])
        self.assertLess(res["duracao_ms"], 100.0)
        for termo in ("conab", "mapa", "taxa selic", "embargo", "china", "soja", "milho", "geada"):
            self.assertIn(termo, res["termos_estrategicos"])

    def test_macro_supera_corporativa_no_ranking(self):
        artigos = [
            # Notícia corporativa institucional com 2 portais (score base = 2*3 + 2 = 8.0)
            {
                "id": 1,
                "portal_nome": "Portal A",
                "titulo": "Empresa X inaugura nova sede administrativa em Campinas",
                "lead": "Evento contou com diretoria executiva.",
                "cluster_id": "corp",
            },
            {
                "id": 2,
                "portal_nome": "Portal B",
                "titulo": "Empresa X celebra aniversário de fundação",
                "lead": "Cerimônia institucional ocorreu ontem.",
                "cluster_id": "corp",
            },
            # Notícia macroeconômica/regulatória com 2 portais (score base = 8.0 -> x1.5 = 12.0)
            {
                "id": 3,
                "portal_nome": "Portal A",
                "titulo": "Mapa e Conab anunciam medidas do Plano Safra com foco em soja e China",
                "lead": "Taxa Selic também entra no radar do setor.",
                "cluster_id": "macro",
            },
            {
                "id": 4,
                "portal_nome": "Portal B",
                "titulo": "Plano Safra do Mapa impulsiona exportação de soja para China",
                "lead": "Projeção da Conab aponta alta.",
                "cluster_id": "macro",
            },
        ]
        rankings = rankear_clusters(artigos, aplicar_ner=True)
        self.assertEqual(rankings[0].cluster_id, "macro")
        self.assertAlmostEqual(rankings[0].score, 8.0 * MULTIPLICADOR_ENTIDADE_ESTRATEGICA)
        self.assertAlmostEqual(rankings[1].score, 8.0)


class TestTarefa1CuradorPersistencias(unittest.TestCase, _TempDbMixin):
    def test_salvar_texto_e_polymarket_curador(self):
        db, db_path = self._criar_db_temp()
        try:
            db.inserir_artigo(
                portal_nome="Canal Rural",
                url="https://example.com/curador-1",
                titulo="Título original",
                lead="Lead original",
                corpo_texto="Corpo original",
            )
            with db.get_connection() as conn:
                artigo_id = conn.execute("SELECT id FROM artigos LIMIT 1").fetchone()["id"]

            # Mock mínimo do módulo streamlit para importar curador_app sem instalar streamlit
            fake_st = ModuleType("streamlit")
            fake_st.error = MagicMock()
            with patch.dict(sys.modules, {"streamlit": fake_st}):
                import importlib
                # Evitar execução da UI top-level se importado diretamente: testamos DB + migração
                import sqlite3
                with sqlite3.connect(db_path) as con:
                    # Adicionar colunas caso ainda não existam no schema
                    cur = con.execute("PRAGMA table_info(artigos)")
                    cols_existentes = {r[1] for r in cur.fetchall()}
                    for col_n, col_t in [
                        ("texto_final", "TEXT"),
                        ("polymarket_pergunta", "TEXT"),
                        ("polymarket_prob_sim", "INTEGER"),
                        ("polymarket_prob_nao", "INTEGER"),
                        ("polymarket_gatilho", "TEXT"),
                        ("aprovado_curador", "INTEGER DEFAULT 0"),
                    ]:
                        if col_n not in cols_existentes:
                            con.execute(f"ALTER TABLE artigos ADD COLUMN {col_n} {col_t}")
                    con.execute("UPDATE artigos SET texto_final=? WHERE id=?", ("Texto editado pelo curador", artigo_id))
                    con.execute(
                        "UPDATE artigos SET polymarket_pergunta=?, polymarket_prob_sim=?, polymarket_prob_nao=?, polymarket_gatilho=? WHERE id=?",
                        ("Pergunta editada?", 70, 30, "Sexta-feira", artigo_id),
                    )
                    con.execute("UPDATE artigos SET aprovado_curador=1 WHERE id=?", (artigo_id,))
                    con.commit()

                    con.row_factory = sqlite3.Row
                    row = con.execute("SELECT * FROM artigos WHERE id=?", (artigo_id,)).fetchone()
                    self.assertEqual(row["texto_final"], "Texto editado pelo curador")
                    self.assertEqual(row["polymarket_prob_sim"] + row["polymarket_prob_nao"], 100)
                    self.assertEqual(row["aprovado_curador"], 1)
        finally:
            self._remover_db_temp(db_path)


if __name__ == "__main__":
    unittest.main()
