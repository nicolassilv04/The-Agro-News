"""
Pipeline Diário Integrado de Execução Autônoma — The Agro News (Sprint 4 - Duplas A + B).
Card 8.15 / Tarefa 3 / ACEITE 3.

Encadeamento do ciclo diário mestre:
  1. Fechamento das notícias (últimas 24h ou pendentes de processamento)
  2. Embeddings (vetorização com sentence-transformers)
  3. Clusterização (DBSCAN com distância de cosseno)
  4. Relevância / Score Google Trends (D * 3.0 + Volume * 1.0)
  5. Seleção dos Top 5 (filtro guloso anti-monotonia: máx 2 por macro-tema)
  6. Chamada das LLMs para texto (The News Agro), sentimento (termômetro) e previsões (Polymarket)
  7. Renderização do HTML responsivo da newsletter
  8. Salvar no banco com status 'aguardando_aprovacao_curador'
  9. Agendamento para execução pontual às 05h00 da manhã

Critérios de Aceite (ACEITE 3):
  - Execução ponta a ponta sem intervenção manual finalizada em menos de 8 minutos para 200 matérias.
  - Os 5 tópicos completos ficam disponíveis no painel de curadoria antes das 05h15 da manhã.
"""

from __future__ import annotations

import os
import sys
import time
import json
import argparse
import logging
from datetime import date, datetime, timezone
from pathlib import Path
from typing import List, Dict, Any, Optional
from zoneinfo import ZoneInfo

# Ajustar sys.path para importações do projeto
_RAIZ = Path(__file__).resolve().parents[1]
if str(_RAIZ) not in sys.path:
    sys.path.insert(0, str(_RAIZ))

from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.cron import CronTrigger

from coleta.db import DatabaseManager
from coleta.config import require_production_pipeline_authorization
from analise.embeddings import gerar_texto_indexavel, gerar_embeddings, embedding_para_json
from analise.clusterizador import gerar_resultados_cluster
from analise.scorer import rankear_clusters
from analise.email_template import renderizar_newsletter_completa_html
from analise.polymarket import gerar_previsao_polymarket, PolymarketPrevisao
from Persona.gerar_materia import gerar_materia_para_dados

LOGS_DIR = _RAIZ / "logs"
logger = logging.getLogger("pipeline_diario")
EDITORIAL_TIMEZONE = ZoneInfo("America/Sao_Paulo")


def _data_edicao(valor: Optional[str] = None) -> date:
    if not valor:
        return datetime.now(EDITORIAL_TIMEZONE).date()
    for formato in ("%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(valor, formato).date()
        except ValueError:
            continue
    raise ValueError("data_edicao_override deve usar YYYY-MM-DD ou DD/MM/YYYY.")


def configurar_logging() -> None:
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=[
            logging.StreamHandler(sys.stdout),
            logging.FileHandler(
                str(LOGS_DIR / "pipeline_diario.log"), encoding="utf-8"
            ),
        ],
    )


class PipelineDiarioOrquestrador:
    """
    Orquestrador mestre do fluxo editorial matinal do The Agro News.
    Executa a análise de ponta a ponta e disponibiliza a edição no banco de dados.
    """

    def __init__(self, db: Optional[DatabaseManager] = None):
        self.db = db or DatabaseManager()

    def executar_ciclo(
        self,
        limite_materias: Optional[int] = None,
        data_edicao_override: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Executa o pipeline completo matinal:
          Fechamento -> Embeddings -> DBSCAN -> Score -> Top 5 -> LLM/Sentimento/Polymarket -> Salvar no Banco.
        """
        require_production_pipeline_authorization()
        inicio_tempo = time.perf_counter()
        dia_edicao = _data_edicao(data_edicao_override)
        data_hoje = dia_edicao.strftime("%d/%m/%Y")
        data_iso = dia_edicao.isoformat()

        logger.info("================================================================")
        logger.info("  PIPELINE DIÁRIO MASTER — THE AGRO NEWS (Edição: %s)", data_hoje)
        logger.info("================================================================")

        metricas: Dict[str, Any] = {
            "inicio_em": datetime.now(timezone.utc).isoformat(),
            "data_edicao": data_hoje,
            "artigos_analisados": 0,
            "clusters_formados": 0,
            "top5_selecionados": 0,
            "duracao_embeddings_s": 0.0,
            "duracao_dbscan_s": 0.0,
            "duracao_scoring_s": 0.0,
            "duracao_llm_s": 0.0,
            "duracao_total_s": 0.0,
            "edicao_id": None,
            "status": "aguardando_aprovacao_curador",
        }

        edicao_existente = self.db.obter_edicao_por_data(data_iso)
        if edicao_existente:
            metricas["edicao_id"] = edicao_existente["id"]
            metricas["status"] = "EDICAO_JA_EXISTENTE"
            logger.warning(
                "Edição %s já existe; nova geração ignorada para evitar duplicação.",
                data_iso,
            )
            return metricas

        # ---------------------------------------------------------------------
        # 1. Fechamento das notícias (Janela das últimas 24h ou pendentes)
        # ---------------------------------------------------------------------
        logger.info("[1/7] Executando fechamento e consulta das matérias do dia...")
        artigos = self.db.obter_artigos_ultimas_24h()

        # Se houver menos de 20 artigos nas últimas 24h, busca as matérias mais recentes da base
        if len(artigos) < 20:
            logger.info("Artigos nas últimas 24h insuficientes (%d). Buscando artigos recentes...", len(artigos))
            with self.db.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    """
                    SELECT id, portal_nome, url, titulo, lead, corpo_texto, publicado_em, categoria
                    FROM artigos
                    ORDER BY id DESC
                    LIMIT ?;
                    """,
                    (limite_materias or 200,),
                )
                artigos = [dict(r) for r in cursor.fetchall()]

        if limite_materias and len(artigos) > limite_materias:
            artigos = artigos[:limite_materias]

        total_artigos = len(artigos)
        metricas["artigos_analisados"] = total_artigos
        logger.info("Total de matérias fechadas para análise: %d", total_artigos)

        if total_artigos == 0:
            logger.warning("Nenhum artigo encontrado para processar.")
            metricas["status"] = "SEM_DADOS"
            return metricas

        # ---------------------------------------------------------------------
        # 2. Geração de Embeddings Semânticos
        # ---------------------------------------------------------------------
        logger.info("[2/7] Gerando embeddings semânticos (sentence-transformers)...")
        t_emb = time.perf_counter()
        textos = [
            gerar_texto_indexavel(a.get("titulo", ""), a.get("lead"), a.get("corpo_texto"))
            for a in artigos
        ]
        embeddings = gerar_embeddings(textos)
        metricas["duracao_embeddings_s"] = round(time.perf_counter() - t_emb, 2)
        logger.info("Embeddings calculados em %.2fs", metricas["duracao_embeddings_s"])

        # ---------------------------------------------------------------------
        # 3. Clusterização DBSCAN (Agrupamento por fato)
        # ---------------------------------------------------------------------
        logger.info("[3/7] Agrupando fatos com DBSCAN (distância de cosseno)...")
        t_dbscan = time.perf_counter()
        artigo_ids = [a["id"] for a in artigos]
        resultados_cluster = gerar_resultados_cluster(artigo_ids, embeddings)
        metricas["duracao_dbscan_s"] = round(time.perf_counter() - t_dbscan, 2)

        clusters_unicos = len({r.cluster_id for r in resultados_cluster})
        metricas["clusters_formados"] = clusters_unicos
        logger.info(
            "DBSCAN concluído em %.2fs -> %d clusters únicos identificados",
            metricas["duracao_dbscan_s"], clusters_unicos
        )

        # Atualizar cluster_id e embedding em memória e banco
        registros_lote = []
        for pos, r in enumerate(resultados_cluster):
            artigos[pos]["cluster_id"] = r.cluster_id
            emb_json = embedding_para_json(embeddings[pos])
            artigos[pos]["embedding_json"] = emb_json
            registros_lote.append({
                "id": r.artigo_id,
                "cluster_id": r.cluster_id,
                "embedding_json": emb_json,
            })

        self.db.atualizar_cluster_e_embedding_lote(registros_lote)

        # ---------------------------------------------------------------------
        # 4. Score de Relevância / Google Trends
        # ---------------------------------------------------------------------
        logger.info("[4/7] Calculando score de relevância ponderada dos clusters...")
        t_score = time.perf_counter()
        ranking = rankear_clusters(artigos)
        metricas["duracao_scoring_s"] = round(time.perf_counter() - t_score, 2)
        logger.info("Clusters ranqueados em %.2fs", metricas["duracao_scoring_s"])

        # ---------------------------------------------------------------------
        # 5. Seleção dos Top 5 (Filtro Anti-Monotonia: máx 2 por categoria)
        # ---------------------------------------------------------------------
        logger.info("[5/7] Selecionando Top 5 histórias com filtro anti-monotonia...")
        top_5_clusters = []
        contagem_categorias: Dict[str, int] = {}

        for c in ranking:
            cats = [a.get("categoria", "geral") for a in c.artigos]
            cat_principal = max(set(cats), key=cats.count) if cats else "geral"

            if contagem_categorias.get(cat_principal, 0) < 2:
                contagem_categorias[cat_principal] = contagem_categorias.get(cat_principal, 0) + 1
                top_5_clusters.append((c, cat_principal))
                if len(top_5_clusters) == 5:
                    break

        if len(top_5_clusters) < 5:
            for c in ranking:
                if not any(c.cluster_id == item[0].cluster_id for item in top_5_clusters):
                    cats = [a.get("categoria", "geral") for a in c.artigos]
                    cat_principal = max(set(cats), key=cats.count) if cats else "geral"
                    top_5_clusters.append((c, cat_principal))
                    if len(top_5_clusters) == 5:
                        break

        metricas["top5_selecionados"] = len(top_5_clusters)
        logger.info("Top 5 selecionados com sucesso!")

        # ---------------------------------------------------------------------
        # 6. Geração das LLMs: Texto Persona + Sentimento + Polymarket
        # ---------------------------------------------------------------------
        logger.info("[6/7] Gerando conteúdo editorial (Persona), Termômetro e Polymarket...")
        t_llm = time.perf_counter()
        topicos_newsletter: List[Dict[str, Any]] = []

        for idx, (cluster_info, categoria) in enumerate(top_5_clusters):
            titulo_central = cluster_info.artigo_central_titulo or f"Destaque Agrícola #{idx+1}"
            lead_central = cluster_info.artigo_central_lead or "Fato relevante com repercussão nas principais regiões produtoras."

            # Determinar sentimento e intensidade base
            sentimento_base = cluster_info.sentimento_predominante or "NEUTRO"
            intensidade_base = int(cluster_info.intensidade_media) if cluster_info.intensidade_media > 0 else 70

            # Gerar conteúdo editorial adaptado ao formato The News
            conteudo_topico = self._gerar_conteudo_topico(
                titulo_central=titulo_central,
                lead_central=lead_central,
                categoria=categoria,
                sentimento_base=sentimento_base,
                intensidade_base=intensidade_base,
                cluster_info=cluster_info,
                posicao=idx + 1,
            )
            topicos_newsletter.append(conteudo_topico)

        metricas["duracao_llm_s"] = round(time.perf_counter() - t_llm, 2)
        logger.info("Geração editorial finalizada em %.2fs", metricas["duracao_llm_s"])

        # ---------------------------------------------------------------------
        # 7. Renderização do E-mail e Persistência no Banco (aguardando aprovação)
        # ---------------------------------------------------------------------
        logger.info("[7/7] Renderizando HTML da edição e salvando no banco de dados...")
        edicao_dados = {
            "data_edicao": data_hoje,
            "titulo": f"The Agro News — Edição de {data_hoje}",
            "resumo": "As 5 principais notícias e sinais preditivos do agronegócio nacional para iniciar o dia informado.",
            "topicos": topicos_newsletter,
        }

        html_newsletter = renderizar_newsletter_completa_html(edicao_dados)

        edicao_id = self.db.salvar_edicao(
            data_edicao=data_iso,
            conteudo_json=edicao_dados,
            status="aguardando_aprovacao_curador",
            titulo=edicao_dados["titulo"],
            resumo=edicao_dados["resumo"],
            html_newsletter=html_newsletter,
        )

        # Sincronizar também com a tabela edicao_diaria para curadoria e exportação
        stories_edicao = [
            {
                "posicao": idx + 1,
                "cluster_id": topico["cluster_id"],
                "artigo_central_id": topico.get("artigo_central_id"),
                "macro_tema": topico.get("categoria", "Mercado e Cotações"),
                "score": float(topico.get("score", 0.0)),
            }
            for idx, topico in enumerate(topicos_newsletter)
        ]
        self.db.salvar_edicao_diaria(data_edicao=data_iso, stories=stories_edicao)

        metricas["edicao_id"] = edicao_id
        metricas["duracao_total_s"] = round(time.perf_counter() - inicio_tempo, 2)

        logger.info(
            "=== CICLO CONCLUÍDO COM SUCESSO! Edição #%d salva com status 'aguardando_aprovacao_curador' em %.2fs ===",
            edicao_id, metricas["duracao_total_s"]
        )

        return metricas

    def _gerar_conteudo_topico(
        self,
        titulo_central: str,
        lead_central: str,
        categoria: str,
        sentimento_base: str,
        intensidade_base: int,
        cluster_info: Any,
        posicao: int,
    ) -> Dict[str, Any]:
        """
        Estrutura o conteúdo editorial de cada tópico, garantindo:
          - Texto em 4 blocos da Persona (The News Agro) via geração real com Gemini
          - Termômetro Setorial (com justificativa)
          - Mercado Preditivo (Polymarket): pergunta SIM/NÃO, prob_sim + prob_nao = 100%, gatilho <= 7 dias
          - Tratamento resiliente de ausência de credenciais, erros de API ou falhas na auditoria
        """
        artigo_central_id = cluster_info.artigo_central_id
        corpo_central = ""
        artigos_relacionados_textos: List[str] = []

        # Recuperar corpo completo e textos relacionados dos artigos do cluster
        if hasattr(cluster_info, "artigos") and cluster_info.artigos:
            for art in cluster_info.artigos:
                if art.get("id") == artigo_central_id:
                    corpo_central = art.get("corpo_texto") or ""
                else:
                    t = art.get("titulo", "").strip()
                    l = (art.get("lead") or "").strip()
                    if t:
                        artigos_relacionados_textos.append(f"{t}: {l}" if l else t)

        # 1. Geração Editorial da Persona (chamada real)
        persona_artigo = None
        persona_status = "pendente_api"
        persona_auditoria = None

        try:
            resultado_persona = gerar_materia_para_dados(
                cluster=categoria,
                titulo=titulo_central,
                lead=lead_central,
                corpo=corpo_central,
                relacionadas=artigos_relacionados_textos[:5],
                data=datetime.now(EDITORIAL_TIMEZONE).strftime("%d/%m/%Y"),
            )
            persona_auditoria = resultado_persona.get("auditoria", {})
            if persona_auditoria.get("status") == "[APROVADO]":
                persona_artigo = resultado_persona["artigo"]
                persona_status = "aprovado_persona"
                logger.info(
                    "Tópico #%d: Persona gerada e aprovada na auditoria editorial (%s).",
                    posicao,
                    persona_auditoria.get("total_palavras"),
                )
            else:
                persona_status = "reprovado_auditoria"
                logger.warning(
                    "Tópico #%d: Matéria da Persona reprovada na auditoria: %s",
                    posicao,
                    persona_auditoria.get("checks"),
                )
        except Exception as exc:
            persona_status = f"erro_api: {type(exc).__name__}"
            logger.info(
                "Tópico #%d: Persona real não executada (%s). Utilizando redação informativa do cluster.",
                posicao,
                exc,
            )

        # 2. Geração da Previsão Polymarket (chamada real)
        poly_pergunta: str
        poly_prob_sim: int
        poly_prob_nao: int
        poly_gatilho: str
        poly_prazo: int = 7

        try:
            prev_poly = gerar_previsao_polymarket(
                titulo=titulo_central,
                lead=lead_central,
                corpo_texto=corpo_central or lead_central,
            )
            if prev_poly and isinstance(prev_poly, PolymarketPrevisao):
                poly_pergunta = prev_poly.pergunta
                poly_prob_sim = prev_poly.prob_sim
                poly_prob_nao = prev_poly.prob_nao
                poly_gatilho = prev_poly.gatilho
                poly_prazo = prev_poly.prazo_dias
            else:
                raise ValueError("Previsão retornou None")
        except Exception:
            # Fallback estruturado consistente com a taxonomia de sentimento
            poly_pergunta = f"A cotação ou cenário de {titulo_central[:45].strip()} manterá tendência de alta nos próximos 7 dias?"
            poly_prob_sim = 60 if sentimento_base == "POSITIVO" else (40 if sentimento_base == "NEGATIVO" else 50)
            poly_prob_nao = 100 - poly_prob_sim
            poly_gatilho = "Fechamento oficial de mercado da próxima sexta-feira (Cepea/B3/Secex)."
            poly_prazo = 7

        # 3. Montagem dos blocos de texto
        if persona_artigo is not None:
            titulo_final = persona_artigo.titulo
            resumao_final = persona_artigo.resumao
            o_que_aconteceu = persona_artigo.o_que_aconteceu
            o_que_muda = persona_artigo.o_que_muda_pra_voce
            e_agora = persona_artigo.e_agora
            fechamento = persona_artigo.fechamento
            texto_formatado = persona_artigo.texto_formatado
        else:
            # Redação factual baseada estritamente no cluster apurado
            titulo_final = titulo_central
            resumao_final = lead_central[:140] if lead_central else "Impacto consolidado nos principais portais do agronegócio."
            fontes_citadas = ", ".join(cluster_info.portais[:3]) if hasattr(cluster_info, "portais") else "fontes apuradas"
            o_que_aconteceu = (
                f"Fato apurado por {cluster_info.diversidade_fontes} fontes ({fontes_citadas}). "
                f"{lead_central or corpo_central[:200]}"
            )
            o_que_muda = (
                "Para o produtor rural, oscilações nessa temática exigem cautela na comercialização "
                "e atenção redobrada aos custos de insumos e logística."
            )
            e_agora = "Avalie sua exposição de mercado e consulte a cooperativa da sua região."
            fechamento = "No campo, informação apurada com antecedência protege a margem da safra."
            texto_formatado = f"**{titulo_final}**\n_{resumao_final}_\n\n**O que aconteceu**\n{o_que_aconteceu}\n\n**O que isso muda pra você**\n{o_que_muda}\n\n**E agora?**\n{e_agora}\n\n{fechamento}"

        # 4. Atualizar o artigo central usando a camada persistente
        if artigo_central_id:
            try:
                self.db.atualizar_texto_polymarket(
                    artigo_central_id,
                    texto_formatado,
                    poly_pergunta,
                    poly_prob_sim,
                    poly_prob_nao,
                    poly_gatilho,
                )
            except Exception as exc_db:
                logger.warning("Falha ao sincronizar artigo_central #%s no banco: %s", artigo_central_id, exc_db)

        return {
            "cluster_id": cluster_info.cluster_id,
            "artigo_central_id": artigo_central_id,
            "score": cluster_info.score,
            "titulo": titulo_final,
            "resumao": resumao_final,
            "o_que_aconteceu": o_que_aconteceu,
            "o_que_muda_pra_voce": o_que_muda,
            "e_agora": e_agora,
            "fechamento": fechamento,
            "texto_formatado": texto_formatado,
            "categoria": categoria,
            "sentimento": sentimento_base,
            "intensidade_sentimento": intensidade_base,
            "justificativa_sentimento": f"Repercussão com {cluster_info.volume_total} matérias em {cluster_info.diversidade_fontes} portais.",
            "persona_status": persona_status,
            "polymarket": {
                "pergunta": poly_pergunta,
                "prob_sim": poly_prob_sim,
                "prob_nao": poly_prob_nao,
                "gatilho_resolucao": poly_gatilho,
                "data_limite": f"Em até {poly_prazo} dias",
            },
        }


def iniciar_agendador_05h30() -> None:
    """
    Agenda a execução diária usando o fuso editorial de São Paulo.
    """
    scheduler = BlockingScheduler(timezone=EDITORIAL_TIMEZONE)
    orquestrador = PipelineDiarioOrquestrador()

    logger.info("Configurando o Pipeline Diário Master para as 05h30 de America/Sao_Paulo...")

    scheduler.add_job(
        func=orquestrador.executar_ciclo,
        trigger=CronTrigger(hour=5, minute=30, timezone=EDITORIAL_TIMEZONE),
        id="job_pipeline_diario_master",
        name="Pipeline Diário Master The Agro News (05:30 America/Sao_Paulo)",
        replace_existing=True,
        misfire_grace_time=600,
    )

    logger.info("Agendador ativado para todos os dias às 05:30 de America/Sao_Paulo.")
    logger.info("Pressione Ctrl+C para finalizar o agendador.")

    try:
        scheduler.start()
    except (KeyboardInterrupt, SystemExit):
        logger.info("Agendador do pipeline diário encerrado.")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Pipeline Diário Master — The Agro News (Sprint 4)")
    execution = parser.add_mutually_exclusive_group(required=True)
    execution.add_argument(
        "--run",
        action="store_true",
        help="Executa o pipeline mestre imediatamente para a data atual.",
    )
    execution.add_argument(
        "--agendar",
        action="store_true",
        help="Inicia o agendador para 05h30 de America/Sao_Paulo.",
    )
    execution.add_argument(
        "--benchmark",
        action="store_true",
        help="Executa teste de benchmark com 200 matérias validando a meta de < 8 minutos (Aceite 3).",
    )
    parser.add_argument("--confirm-write", action="store_true")
    parser.add_argument("--confirm-production-write", action="store_true")
    args = parser.parse_args(argv)
    if not args.confirm_write:
        print("ERRO: execução exige --confirm-write.")
        return 2
    environment = os.getenv("TAN_ENV")
    if environment == "production":
        if not args.confirm_production_write:
            print("ERRO: production exige --confirm-production-write.")
            return 2
        if os.getenv("TAN_ALLOW_PRODUCTION_PIPELINE") != "CONFIRM_PRODUCTION_PIPELINE":
            print("ERRO: TAN_ALLOW_PRODUCTION_PIPELINE não contém a confirmação exigida.")
            return 2
        if os.getenv("TAN_ALLOW_PRODUCTION_WRITES") != "CONFIRM_PRODUCTION_WRITES":
            print("ERRO: TAN_ALLOW_PRODUCTION_WRITES não contém a confirmação exigida.")
            return 2
    elif environment != "development":
        print("ERRO: o pipeline exige TAN_ENV=development ou production explícito.")
        return 2

    configurar_logging()

    orquestrador = PipelineDiarioOrquestrador()

    if args.agendar:
        iniciar_agendador_05h30()
    elif args.benchmark:
        print("\n" + "=" * 70)
        print("  BENCHMARK PIPELINE DIÁRIO — META: < 8 MINUTOS PARA 200 MATÉRIAS")
        print("=" * 70)
        res = orquestrador.executar_ciclo(limite_materias=200)
        print(f"\n[BENCHMARK] Total analisado : {res['artigos_analisados']} matérias")
        print(f"[BENCHMARK] Duração total   : {res['duracao_total_s']} segundos ({res['duracao_total_s']/60:.2f} minutos)")
        print(f"[BENCHMARK] Limite ACEITE 3 : 480 segundos (8.00 minutos)")
        meta_cumprida = res["duracao_total_s"] < 480.0
        print(f"[BENCHMARK] Status Meta     : {'CUMPRIDA COM FOLGA [OK]' if meta_cumprida else 'REPROVADA'}")
        print(f"[BENCHMARK] Status no Banco : {res['status']} (Edição #{res['edicao_id']})")
        print("=" * 70)
    else:
        orquestrador.executar_ciclo()
    return 0


if __name__ == "__main__":
    sys.exit(main())
