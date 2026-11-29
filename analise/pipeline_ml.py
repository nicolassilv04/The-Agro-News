"""
Orquestrador do pipeline de análise ML do The Agro News.
Coordena os quatro blocos da Sprint 3/4:
  1. Geração de embeddings + clusterização DBSCAN
  2. Análise de sentimento agro (Gemini Few-Shot)
  3. Score e ranking de clusters das últimas 24h
  4. Seleção greedy da edição diária (5 stories, Sprint 4)

Uso via CLI:
  python -m analise.pipeline_ml --run         # Processa artigos pendentes
  python -m analise.pipeline_ml --rank-24h    # Exibe ranking das últimas 24h
  python -m analise.pipeline_ml --status      # Exibe estatísticas do banco

Sprint 3/4 — The Agro News.
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Dict, Any, Optional

# Ajustar path para importações do projeto
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from coleta.db import DatabaseManager
from coleta.config import (
    require_production_pipeline_authorization,
    require_production_read_url,
)
from analise.embeddings import (
    gerar_texto_indexavel,
    gerar_embeddings,
    embedding_para_json,
)
from analise.clusterizador import gerar_resultados_cluster
from analise.sentimento import classificar_sentimentos_lote
from analise.scorer import rankear_clusters, imprimir_ranking

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("analise.pipeline_ml")


# ---------------------------------------------------------------------------
# Pipeline principal
# ---------------------------------------------------------------------------

class PipelineML:
    """
    Orquestrador do ciclo completo de análise ML:
      Artigos pendentes → Embeddings → DBSCAN → Sentimento → Score → Banco
    """

    def __init__(self, db: Optional[DatabaseManager] = None):
        self.db = db or DatabaseManager()

    def executar(
        self,
        analisar_sentimento: bool = True,
        limite_sentimento: Optional[int] = None,
    ) -> Dict[str, Any]:
        """
        Executa o pipeline completo de análise ML.

        Args:
            analisar_sentimento: Se True, chama a API Gemini para classificar sentimento.
            limite_sentimento: Limita o número de artigos para classificação de sentimento
                               (None = todos). Útil para controlar custos da API.

        Returns:
            Dict com métricas do ciclo de execução.
        """
        require_production_pipeline_authorization()
        inicio = time.perf_counter()
        metricas: Dict[str, Any] = {
            "inicio_em": datetime.now(timezone.utc).isoformat(),
            "artigos_pendentes": 0,
            "clusters_formados": 0,
            "artigos_com_sentimento": 0,
            "duracao_embedding_s": 0.0,
            "duracao_dbscan_s": 0.0,
            "duracao_sentimento_s": 0.0,
            "duracao_total_s": 0.0,
            "status": "SUCESSO",
        }

        # ----------------------------------------------------------------
        # 1. Carregar artigos pendentes
        # ----------------------------------------------------------------
        logger.info("=== PIPELINE ML — INÍCIO ===")
        artigos = self.db.obter_artigos_pendentes_ml()
        metricas["artigos_pendentes"] = len(artigos)

        if not artigos:
            logger.info("Nenhum artigo pendente para processamento ML.")
            metricas["status"] = "SEM_DADOS"
            metricas["duracao_total_s"] = round(time.perf_counter() - inicio, 2)
            return metricas

        logger.info("Artigos pendentes para processamento: %d", len(artigos))

        # ----------------------------------------------------------------
        # 2. Gerar embeddings
        # ----------------------------------------------------------------
        t_emb = time.perf_counter()
        textos = [
            gerar_texto_indexavel(
                a.get("titulo", ""),
                a.get("lead"),
                a.get("corpo_texto"),
            )
            for a in artigos
        ]

        embeddings = gerar_embeddings(textos)
        metricas["duracao_embedding_s"] = round(time.perf_counter() - t_emb, 2)
        logger.info("Embeddings gerados em %.2fs", metricas["duracao_embedding_s"])

        # ----------------------------------------------------------------
        # 3. Clusterização DBSCAN
        # ----------------------------------------------------------------
        t_dbscan = time.perf_counter()
        artigo_ids = [a["id"] for a in artigos]
        resultados_cluster = gerar_resultados_cluster(artigo_ids, embeddings)
        metricas["duracao_dbscan_s"] = round(time.perf_counter() - t_dbscan, 2)

        clusters_unicos = len({r.cluster_id for r in resultados_cluster})
        metricas["clusters_formados"] = clusters_unicos
        logger.info(
            "DBSCAN concluído em %.2fs → %d clusters formados",
            metricas["duracao_dbscan_s"], clusters_unicos,
        )

        # Persistir cluster_id e embedding em lote
        registros_lote = [
            {
                "id": r.artigo_id,
                "cluster_id": r.cluster_id,
                "embedding_json": embedding_para_json(embeddings[pos]),
            }
            for pos, r in enumerate(resultados_cluster)
        ]
        self.db.atualizar_cluster_e_embedding_lote(registros_lote)
        logger.info("cluster_id e embeddings persistidos no banco.")

        # ----------------------------------------------------------------
        # 4. Análise de sentimento (opcional — chama API Gemini)
        # ----------------------------------------------------------------
        if analisar_sentimento:
            artigos_para_sentimento = artigos
            if limite_sentimento is not None:
                artigos_para_sentimento = artigos[:limite_sentimento]

            logger.info(
                "Iniciando análise de sentimento para %d artigos...",
                len(artigos_para_sentimento),
            )
            t_sent = time.perf_counter()

            resultados_sentimento = classificar_sentimentos_lote(artigos_para_sentimento)

            for artigo_id, resultado in resultados_sentimento.items():
                self.db.atualizar_sentimento(
                    artigo_id=artigo_id,
                    sentimento=resultado.classificacao,
                    intensidade=resultado.intensidade,
                    justificativa=resultado.justificativa,
                )

            metricas["artigos_com_sentimento"] = len(resultados_sentimento)
            metricas["duracao_sentimento_s"] = round(time.perf_counter() - t_sent, 2)
            logger.info(
                "Sentimento classificado em %.2fs para %d artigos.",
                metricas["duracao_sentimento_s"], len(resultados_sentimento),
            )

            # ------------------------------------------------------------
            # 5. Geração de previsões Polymarket (artigos centrais)
            # ------------------------------------------------------------
            logger.info("=== PASSO 5: Polymarket ===")
            t_poly = time.perf_counter()
            from analise.polymarket import gerar_previsoes_lote

            centrais_ids = {r.artigo_id for r in resultados_cluster if r.e_central}
            artigos_para_poly = [a for a in artigos_para_sentimento if a["id"] in centrais_ids]
            if not artigos_para_poly:
                artigos_para_poly = artigos_para_sentimento

            previsoes = gerar_previsoes_lote(artigos_para_poly)
            for artigo_id, prev in previsoes.items():
                self.db.atualizar_polymarket(artigo_id, prev)

            metricas["artigos_com_polymarket"] = len(previsoes)
            metricas["duracao_polymarket_s"] = round(time.perf_counter() - t_poly, 2)
            logger.info(
                "Polymarket gerado em %.2fs para %d artigos.",
                metricas["duracao_polymarket_s"], len(previsoes),
            )

        # ----------------------------------------------------------------
        # 6. Seleção Greedy da Edição Diária (Sprint 4)
        # ----------------------------------------------------------------
        logger.info("=== PASSO 6: Seleção Greedy ===")
        from analise.seletor import gerar_edicao_diaria

        edicao = gerar_edicao_diaria(db=self.db)
        metricas["stories_selecionados"] = len(edicao)

        # ----------------------------------------------------------------
        # 7. Finalização
        # ----------------------------------------------------------------
        metricas["duracao_total_s"] = round(time.perf_counter() - inicio, 2)
        logger.info(
            "=== PIPELINE ML — CONCLUÍDO | Duração total: %.2fs | Status: %s ===",
            metricas["duracao_total_s"], metricas["status"],
        )

        return metricas

    def gerar_ranking_24h(self, top_n: int = 20) -> None:
        """
        Carrega artigos das últimas 24h, calcula score e exibe o ranking.
        Meta de performance: < 5 segundos.
        """
        t_inicio = time.perf_counter()
        logger.info("Gerando ranking de clusters das últimas 24h...")

        artigos = self.db.obter_artigos_ultimas_24h()

        if not artigos:
            print("Nenhum artigo encontrado nas últimas 24 horas.")
            return

        ranking = rankear_clusters(artigos)
        duracao = time.perf_counter() - t_inicio

        imprimir_ranking(ranking, top_n=top_n)
        print(f"\n[OK] Ranking gerado em {duracao:.3f}s ({len(artigos)} artigos, {len(ranking)} clusters)")

        if duracao > 5.0:
            logger.warning(
                "ATENÇÃO: Ranking levou %.2fs (meta: < 5s). Considere otimizar queries ou cache de embeddings.",
                duracao,
            )

    def exibir_status(self) -> None:
        """Exibe estatísticas gerais do banco de dados."""
        stats = self.db.obter_estatisticas()
        print("\n" + "=" * 50)
        print("  STATUS DO BANCO — The Agro News ML")
        print("=" * 50)
        print(f"  Total de artigos  : {stats['total_artigos']}")
        print(f"  Por portal        : {stats['artigos_por_portal']}")
        print(f"  Por categoria     : {stats['artigos_por_categoria']}")
        if stats.get("ultima_execucao"):
            ue = stats["ultima_execucao"]
            print(f"  Última coleta     : {ue.get('inicio_em', 'N/A')} ({ue.get('status')})")
        print("=" * 50)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Pipeline ML do The Agro News — Sprint 3",
        formatter_class=argparse.RawTextHelpFormatter,
    )
    grupo = parser.add_mutually_exclusive_group(required=True)
    grupo.add_argument(
        "--run",
        action="store_true",
        help="Executa o pipeline completo (embedding + DBSCAN + sentimento) para artigos pendentes.",
    )
    grupo.add_argument(
        "--run-sem-sentimento",
        action="store_true",
        help="Executa apenas embedding + DBSCAN, sem chamadas à API Gemini.",
    )
    grupo.add_argument(
        "--rank-24h",
        action="store_true",
        help="Exibe o ranking de clusters das últimas 24 horas.",
    )
    grupo.add_argument(
        "--status",
        action="store_true",
        help="Exibe estatísticas do banco de dados.",
    )
    parser.add_argument(
        "--top",
        type=int,
        default=20,
        help="Número de clusters a exibir no ranking (padrão: 20).",
    )
    parser.add_argument(
        "--limite-sentimento",
        type=int,
        default=None,
        help="Limita o número de artigos para análise de sentimento (controla custo da API).",
    )
    parser.add_argument("--confirm-write", action="store_true")
    parser.add_argument("--confirm-production-write", action="store_true")
    parser.add_argument("--confirm-production-read", action="store_true")
    return parser


def main() -> None:
    parser = _build_parser()
    args = parser.parse_args()

    write_operation = args.run or args.run_sem_sentimento
    environment = os.getenv("TAN_ENV")
    if write_operation:
        if not args.confirm_write:
            parser.error("operações de escrita exigem --confirm-write.")
        if environment == "production":
            if not args.confirm_production_write:
                parser.error("production exige --confirm-production-write.")
            try:
                require_production_pipeline_authorization()
            except RuntimeError as exc:
                parser.error(str(exc))
    elif environment == "production":
        if not args.confirm_production_read:
            parser.error("consultas em production exigem --confirm-production-read.")
        try:
            require_production_read_url()
        except (RuntimeError, ValueError) as exc:
            parser.error(str(exc))

    pipeline = PipelineML()

    if args.run:
        metricas = pipeline.executar(
            analisar_sentimento=True,
            limite_sentimento=args.limite_sentimento,
        )
        print("\nMétricas do ciclo:")
        for k, v in metricas.items():
            print(f"  {k}: {v}")

    elif args.run_sem_sentimento:
        metricas = pipeline.executar(analisar_sentimento=False)
        print("\nMétricas do ciclo:")
        for k, v in metricas.items():
            print(f"  {k}: {v}")

    elif args.rank_24h:
        pipeline.gerar_ranking_24h(top_n=args.top)

    elif args.status:
        pipeline.exibir_status()


if __name__ == "__main__":
    main()
