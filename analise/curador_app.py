"""
curador_app.py — Painel do Curador Editorial do The Agro News.
Executar com: streamlit run analise/curador_app.py (a partir da raiz do projeto)
Sprint 4 — The Agro News.
"""

from __future__ import annotations

import sys
import logging
from pathlib import Path
from datetime import date, datetime, timedelta
from typing import List, Dict, Any, Optional

# ---------------------------------------------------------------------------
# Path setup — garante que imports do projeto funcionem
# ---------------------------------------------------------------------------
BASE_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE_DIR))

import streamlit as st
from coleta.db import DatabaseManager

db_manager: Optional[DatabaseManager] = None

logger = logging.getLogger("analise.curador_app")


def obter_db_manager() -> DatabaseManager:
    global db_manager
    if db_manager is None:
        db_manager = DatabaseManager()
    return db_manager


# ---------------------------------------------------------------------------
# Funções auxiliares de banco
# ---------------------------------------------------------------------------


def salvar_texto(artigo_id: int, texto: str) -> None:
    """Salva texto_final no banco para o artigo dado."""
    try:
        obter_db_manager().salvar_texto_final(artigo_id, texto)
    except Exception as exc:
        st.error(f"Erro ao salvar texto: {exc}")


def salvar_polymarket(
    artigo_id: int,
    pergunta: str,
    prob_sim: int,
    gatilho: str,
) -> None:
    """Salva dados Polymarket no banco para o artigo dado."""
    prob_nao = 100 - prob_sim
    try:
        obter_db_manager().salvar_campos_polymarket(
            artigo_id, pergunta, prob_sim, prob_nao, gatilho
        )
    except Exception as exc:
        st.error(f"Erro ao salvar Polymarket: {exc}")


def _carregar_artigo_central(artigo_id: int) -> Dict[str, Any]:
    """Carrega todos os campos de um artigo pelo ID."""
    return obter_db_manager().obter_artigo_por_id(artigo_id) or {}


def _top5_clusters_scorer(data_ref: date) -> List[Dict[str, Any]]:
    """
    Fallback: carrega top-5 clusters únicos por macro_tema do banco,
    ranqueados por score (diversidade * 3 + volume * 1).
    """
    inicio = datetime.combine(data_ref, datetime.min.time())
    fim = inicio + timedelta(hours=24)
    rows = obter_db_manager().obter_artigos_periodo(inicio, fim)
    clusters: Dict[str, List[Dict[str, Any]]] = {}
    for row in rows:
        cluster_id = row.get("cluster_id")
        if cluster_id:
            clusters.setdefault(str(cluster_id), []).append(row)

    selecionados: List[Dict[str, Any]] = []
    ranking = []
    for cluster_id, artigos in clusters.items():
        portais = sorted({str(a["portal_nome"]) for a in artigos if a.get("portal_nome")})
        macro = next((str(a["macro_tema"]) for a in artigos if a.get("macro_tema")), "geral")
        score = len(portais) * 3.0 + len(artigos)
        ranking.append((score, cluster_id, artigos, portais, macro))

    for score, cluster_id, artigos, portais, macro in sorted(ranking, reverse=True):
        artigo = max(
            artigos,
            key=lambda a: int(a.get("intensidade_sentimento") or 0),
        )
        selecionados.append({
            "cluster_id": cluster_id,
            "macro_tema_display": macro,
            "score": score,
            "diversidade": len(portais),
            "volume_total": len(artigos),
            "portais": portais,
            "artigo_central_id": artigo["id"],
            "artigo_central_titulo": artigo["titulo"],
            "artigo_central_lead": artigo["lead"],
            "artigo_central_corpo": artigo["corpo_texto"] or "",
            "sentimento_predominante": artigo["sentimento"],
            "intensidade_sentimento": artigo["intensidade_sentimento"] or 0,
            "justificativa_sentimento": artigo["justificativa_sentimento"] or "",
            "texto_final": artigo["texto_final"] or "",
            "polymarket_pergunta": artigo["polymarket_pergunta"] or "",
            "polymarket_prob_sim": artigo["polymarket_prob_sim"] or 50,
            "polymarket_prob_nao": artigo["polymarket_prob_nao"] or 50,
            "polymarket_gatilho": artigo["polymarket_gatilho"] or "",
            "aprovado_curador": artigo["aprovado_curador"] or 0,
        })
        if len(selecionados) == 5:
            break

    return selecionados


def _carregar_edicao_diaria_tabela(data_ref: date) -> Optional[List[Dict[str, Any]]]:
    """Tenta carregar da tabela edicao_diaria. Retorna None se não existir."""
    db = obter_db_manager()
    if not db.tabela_existe("edicao_diaria"):
        return None
    rows = db.obter_edicao_diaria(data_ref.isoformat())
    if not rows:
        return None
    result = []
    for row in rows:
        d = dict(row)
        artigo = db.obter_artigo_por_id(d["artigo_central_id"]) if d.get("artigo_central_id") else None
        artigo = artigo or {}
        artigos_cluster = db.obter_artigos_por_cluster(d["cluster_id"])
        portais_list = sorted({
            str(a["portal_nome"])
            for a in artigos_cluster
            if a.get("portal_nome")
        })
        result.append({
            "cluster_id": d.get("cluster_id"),
            "score": d.get("score") or 0.0,
            "diversidade": len(portais_list),
            "volume_total": len(artigos_cluster),
            "portais": portais_list,
            "macro_tema_display": d.get("macro_tema") or "geral",
            "artigo_central_id": d.get("artigo_central_id"),
            "artigo_central_titulo": artigo.get("titulo"),
            "artigo_central_lead": artigo.get("lead"),
            "artigo_central_corpo": artigo.get("corpo_texto") or "",
            "sentimento_predominante": artigo.get("sentimento"),
            "intensidade_sentimento": artigo.get("intensidade_sentimento") or 0,
            "justificativa_sentimento": artigo.get("justificativa_sentimento") or "",
            "texto_final": artigo.get("texto_final") or "",
            "polymarket_pergunta": artigo.get("polymarket_pergunta") or "",
            "polymarket_prob_sim": artigo.get("polymarket_prob_sim") if artigo.get("polymarket_prob_sim") is not None else 50,
            "polymarket_prob_nao": artigo.get("polymarket_prob_nao") if artigo.get("polymarket_prob_nao") is not None else 50,
            "polymarket_gatilho": artigo.get("polymarket_gatilho") or "",
            "aprovado_curador": artigo.get("aprovado_curador") or d.get("aprovado") or 0,
        })
    return result or None


def carregar_edicao_diaria(data_ref: date) -> List[Dict[str, Any]]:
    """
    Carrega os 5 stories do dia.
    Tenta tabela edicao_diaria; fallback para top-5 clusters do scorer.
    """
    dados = _carregar_edicao_diaria_tabela(data_ref)
    if dados:
        return dados
    return _top5_clusters_scorer(data_ref)


def _metricas_sidebar(data_ref: date) -> tuple[int, int, int]:
    """Retorna (total_artigos_24h, clusters_unicos, aprovados)."""
    inicio = datetime.combine(data_ref, datetime.min.time())
    fim = inicio + timedelta(hours=24)
    metricas = obter_db_manager().obter_metricas_periodo(inicio, fim)
    return (
        metricas["total_artigos"],
        metricas["clusters_unicos"],
        metricas["aprovados"],
    )


def _aprovar_todos(stories: List[Dict[str, Any]], data_ref: Optional[date] = None) -> None:
    """Marca aprovado_curador=1 para todos os artigos centrais, na edicao_diaria e na tabela edicoes."""
    ids = [s["artigo_central_id"] for s in stories if s.get("artigo_central_id")]
    if not ids:
        return
    if data_ref is not None:
        obter_db_manager().sincronizar_aprovacao_edicao(data_ref.isoformat())
    else:
        obter_db_manager().aprovar_artigos(ids)


# ---------------------------------------------------------------------------
# Utilitários de exibição
# ---------------------------------------------------------------------------

SENTIMENTO_ICONE = {
    "POSITIVO": "🟢",
    "NEGATIVO": "🔴",
    "NEUTRO": "⚪",
}


def _icone_sentimento(sentimento: Optional[str]) -> str:
    s = (sentimento or "NEUTRO").upper()
    return SENTIMENTO_ICONE.get(s, "⚪")


# ---------------------------------------------------------------------------
# Inicialização da página
# ---------------------------------------------------------------------------

def main() -> None:
    st.set_page_config(
        page_title="TAN — Painel do Curador Editorial",
        page_icon="🌾",
        layout="wide",
    )

    # ---------------------------------------------------------------------------
    # Sidebar
    # ---------------------------------------------------------------------------

    with st.sidebar:
        st.title("🌾 TAN — Curador")
        st.divider()

        data_ref: date = st.date_input(
            "📅 Data de referência",
            value=date.today(),
            max_value=date.today(),
        )

        st.divider()

        if st.button("🔄 Reprocessar Pipeline", use_container_width=True):
            with st.spinner("Rodando pipeline ML…"):
                try:
                    from analise.pipeline_ml import PipelineML
                    pipeline = PipelineML()
                    pipeline.executar()
                    st.success("Pipeline concluído!")
                    st.rerun()
                except Exception as exc:
                    st.error(f"Erro no pipeline: {exc}")

        st.divider()
        st.subheader("📊 Resumo do dia")

        total_art, total_clust, total_aprov = _metricas_sidebar(data_ref)
        col_a, col_b = st.columns(2)
        col_a.metric("Artigos 24h", total_art)
        col_b.metric("Clusters", total_clust)
        st.metric("✅ Aprovados", total_aprov)

    # ---------------------------------------------------------------------------
    # Título principal
    # ---------------------------------------------------------------------------

    st.title("🌾 TAN — Painel do Curador Editorial")
    tipo_banco = "PostgreSQL/Neon" if obter_db_manager().is_postgres else "SQLite local"
    st.caption(f"Edição de {data_ref.strftime('%d/%m/%Y')} · Banco: `{tipo_banco}`")
    st.divider()

    # ---------------------------------------------------------------------------
    # Carrega stories
    # ---------------------------------------------------------------------------

    stories = carregar_edicao_diaria(data_ref)

    if not stories:
        st.warning(
            "Nenhum cluster encontrado para a data selecionada. "
            "Tente reprocessar o pipeline ou selecione outra data."
        )
        st.stop()

    # ---------------------------------------------------------------------------
    # Verifica se edição já foi aprovada (todos os stories aprovados)
    # ---------------------------------------------------------------------------
    todos_aprovados = all(s.get("aprovado_curador", 0) == 1 for s in stories)

    # ---------------------------------------------------------------------------
    # Renderiza os 5 stories
    # ---------------------------------------------------------------------------

    for idx, story in enumerate(stories, start=1):
        artigo_id = story.get("artigo_central_id")
        titulo = story.get("artigo_central_titulo") or f"Story {idx}"
        lead = story.get("artigo_central_lead") or ""
        corpo = story.get("artigo_central_corpo") or ""
        sentimento = (story.get("sentimento_predominante") or "NEUTRO").upper()
        intensidade = float(story.get("intensidade_sentimento") or 0)
        justificativa = story.get("justificativa_sentimento") or ""
        texto_final = story.get("texto_final") or ""
        portais = story.get("portais") or []
        score = story.get("score", 0)
        macro_tema = story.get("macro_tema_display") or "geral"
        poly_pergunta = story.get("polymarket_pergunta") or ""
        poly_prob_sim = int(story.get("polymarket_prob_sim") or 50)
        poly_gatilho = story.get("polymarket_gatilho") or ""

        # Fallback para texto exibível
        texto_exibir = texto_final or (
            lead + ("\n\n" + corpo[:300] + "…" if corpo else "")
        )

        st.subheader(f"Story {idx} — {titulo}")
        st.caption(f"Cluster `{story.get('cluster_id')}` · Macro-tema: **{macro_tema}**")

        # ------------------------------------------------------------------
        # 1. Texto da matéria (editável)
        # ------------------------------------------------------------------
        chave_texto = f"texto_story_{idx}_{artigo_id}"
        if chave_texto not in st.session_state:
            st.session_state[chave_texto] = texto_exibir

        novo_texto = st.text_area(
            "📝 Texto da matéria",
            value=st.session_state[chave_texto],
            height=150,
            key=chave_texto,
            help="Edite o texto aqui. As alterações são salvas automaticamente ao sair do campo.",
        )

        # Salva automaticamente se houve mudança
        if novo_texto != texto_exibir and artigo_id:
            salvar_texto(artigo_id, novo_texto)

        # ------------------------------------------------------------------
        # 2. Barra de Sentimento
        # ------------------------------------------------------------------
        icone = _icone_sentimento(sentimento)
        col_sent, col_prog = st.columns([1, 2])
        with col_sent:
            st.metric(
                label=f"{icone} Sentimento",
                value=sentimento,
            )
        with col_prog:
            st.write("**Intensidade**")
            progress_val = max(0.0, min(1.0, intensidade / 100.0))
            st.progress(progress_val)
            st.caption(f"{intensidade:.1f} / 100")

        if justificativa:
            st.caption(f"💬 {justificativa}")

        # ------------------------------------------------------------------
        # 3. Card Polymarket
        # ------------------------------------------------------------------
        with st.expander("📊 Previsão Polymarket", expanded=False):
            chave_perg = f"poly_perg_{idx}_{artigo_id}"
            chave_sim = f"poly_sim_{idx}_{artigo_id}"
            chave_gatilho = f"poly_gatilho_{idx}_{artigo_id}"

            if chave_perg not in st.session_state:
                st.session_state[chave_perg] = poly_pergunta
            if chave_sim not in st.session_state:
                st.session_state[chave_sim] = poly_prob_sim
            if chave_gatilho not in st.session_state:
                st.session_state[chave_gatilho] = poly_gatilho

            nova_pergunta = st.text_input(
                "❓ Pergunta Polymarket",
                value=st.session_state[chave_perg],
                key=chave_perg,
                placeholder="Ex: Soja vai atingir R$180/saca até março?",
            )

            col_sim, col_nao = st.columns(2)
            with col_sim:
                novo_prob_sim = st.number_input(
                    "✅ Prob. SIM (%)",
                    min_value=0,
                    max_value=100,
                    value=st.session_state[chave_sim],
                    step=1,
                    key=chave_sim,
                )
            with col_nao:
                prob_nao_calc = 100 - int(novo_prob_sim)
                st.metric("❌ Prob. NÃO (%)", value=prob_nao_calc)

            novo_gatilho = st.text_input(
                "⚡ Gatilho / Evento-chave",
                value=st.session_state[chave_gatilho],
                key=chave_gatilho,
                placeholder="Ex: Boletim USDA de dezembro",
            )

            if int(novo_prob_sim) + prob_nao_calc != 100:
                st.error("⚠️ prob_sim + prob_nao deve ser igual a 100!")

            # Salva Polymarket automaticamente se houve mudança
            if artigo_id and (
                nova_pergunta != poly_pergunta
                or int(novo_prob_sim) != poly_prob_sim
                or novo_gatilho != poly_gatilho
            ):
                salvar_polymarket(artigo_id, nova_pergunta, int(novo_prob_sim), novo_gatilho)

        # ------------------------------------------------------------------
        # 4. Metadados
        # ------------------------------------------------------------------
        portais_str = ", ".join(portais) if isinstance(portais, list) else str(portais)
        st.info(
            f"🏢 **Portais:** {portais_str}  |  "
            f"📈 **Score:** {score:.1f}  |  "
            f"🗂️ **Macro-tema:** {macro_tema}"
        )

        st.divider()

    # ---------------------------------------------------------------------------
    # Botão de aprovação final
    # ---------------------------------------------------------------------------

    st.subheader("✅ Aprovação da Edição")

    if todos_aprovados:
        st.success("✅ **Edição Aprovada** — Pronto para envio e publicação.")
        col_exp1, col_exp2 = st.columns([2, 1])
        with col_exp1:
            if st.button("🚀 Exportar Edição para o Portal Astro (SSG)", type="primary", use_container_width=True):
                try:
                    from analise.exportador_astro import ExportadorAstro
                    db_mgr = obter_db_manager()
                    edicao_dados = db_mgr.obter_edicao_por_data(data_ref.isoformat())
                    if not edicao_dados:
                        # Montar a partir dos stories da edicao_diaria se a tabela edicoes ainda não tiver sido salva
                        topicos_montados = []
                        for st_item in stories:
                            topicos_montados.append({
                                "cluster_id": st_item.get("cluster_id"),
                                "titulo": st_item.get("artigo_central_titulo"),
                                "resumao": st_item.get("artigo_central_lead"),
                                "o_que_aconteceu": st_item.get("artigo_central_lead"),
                                "o_que_muda_pra_voce": st_item.get("texto_final") or "Acompanhe as oscilações de mercado e cotações.",
                                "e_agora": "Consulte sua cooperativa ou corretora.",
                                "fechamento": "No campo, informação antecipada protege a margem.",
                                "categoria": st_item.get("macro_tema_display", "Mercado e Cotações"),
                                "sentimento": st_item.get("sentimento_predominante", "NEUTRO"),
                                "intensidade_sentimento": int(st_item.get("intensidade_sentimento", 70)),
                                "score": st_item.get("score", 10.0),
                                "portais": st_item.get("portais", []),
                                "polymarket": {
                                    "pergunta": st_item.get("polymarket_pergunta"),
                                    "prob_sim": st_item.get("polymarket_prob_sim", 50),
                                    "prob_nao": st_item.get("polymarket_prob_nao", 50),
                                    "gatilho_resolucao": st_item.get("polymarket_gatilho"),
                                },
                            })
                        edicao_dados = {
                            "data_edicao": data_ref.isoformat(),
                            "status": "aprovado_curador",
                            "titulo": f"The Agro News — Edição de {data_ref.strftime('%d/%m/%Y')}",
                            "resumo": "As 5 principais notícias do agronegócio nacional.",
                            "conteudo_json": {"topicos": topicos_montados},
                        }
                    exp = ExportadorAstro()
                    res = exp.exportar_edicao(edicao_dados, forcar_status=True)
                    st.success(f"🎉 Exportação realizada com sucesso! {len(res['noticias_exportadas'])} notícias sincronizadas para o portal.")
                except Exception as exc:
                    st.error(f"Erro ao exportar para o Astro: {exc}")
    else:
        if st.button(
            "✅ Salvar Alterações e Aprovar Envio",
            type="primary",
            use_container_width=True,
        ):
            _aprovar_todos(stories, data_ref=data_ref)
            st.success("🎉 Edição aprovada! Pronto para envio.")
            st.rerun()

    # ---------------------------------------------------------------------------
    # Footer
    # ---------------------------------------------------------------------------
    st.caption(
        "The Agro News · Sprint 4 · "
        f"Banco: `{'PostgreSQL/Neon' if obter_db_manager().is_postgres else 'SQLite local'}` · "
        f"App: `analise/curador_app.py`"
    )

if __name__ == "__main__":
    main()
