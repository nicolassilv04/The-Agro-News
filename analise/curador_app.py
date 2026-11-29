"""
curador_app.py — Painel do Curador Editorial do The Agro News.
Executar com: streamlit run analise/curador_app.py (a partir da raiz do projeto)
Sprint 4 — The Agro News.
"""

from __future__ import annotations

import sys
import sqlite3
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

DB_PATH = BASE_DIR / "data" / "tan_news.db"

logger = logging.getLogger("analise.curador_app")

# ---------------------------------------------------------------------------
# Migrações suaves — garante colunas da Sprint 4
# ---------------------------------------------------------------------------
NOVAS_COLUNAS = [
    ("texto_final",           "TEXT"),
    ("polymarket_pergunta",   "TEXT"),
    ("polymarket_prob_sim",   "INTEGER"),
    ("polymarket_prob_nao",   "INTEGER"),
    ("polymarket_gatilho",    "TEXT"),
    ("macro_tema",            "TEXT"),
    ("aprovado_curador",      "INTEGER DEFAULT 0"),
]

def _migrar_colunas() -> None:
    """Adiciona colunas novas à tabela artigos se ainda não existirem."""
    if not DB_PATH.exists():
        return
    try:
        with sqlite3.connect(DB_PATH) as con:
            cur = con.execute("PRAGMA table_info(artigos)")
            existentes = {row[1] for row in cur.fetchall()}
            for col_name, col_type in NOVAS_COLUNAS:
                if col_name not in existentes:
                    con.execute(
                        f"ALTER TABLE artigos ADD COLUMN {col_name} {col_type}"
                    )
            con.commit()
    except Exception as exc:
        logger.warning("Migração de colunas falhou: %s", exc)


# ---------------------------------------------------------------------------
# Funções auxiliares de banco
# ---------------------------------------------------------------------------

def get_db_connection() -> sqlite3.Connection:
    """Retorna conexão SQLite com row_factory configurada."""
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    return con


def salvar_texto(artigo_id: int, texto: str) -> None:
    """Salva texto_final no banco para o artigo dado."""
    try:
        with get_db_connection() as con:
            con.execute(
                "UPDATE artigos SET texto_final=? WHERE id=?",
                (texto, artigo_id),
            )
            con.commit()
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
        with get_db_connection() as con:
            con.execute(
                """UPDATE artigos
                   SET polymarket_pergunta=?,
                       polymarket_prob_sim=?,
                       polymarket_prob_nao=?,
                       polymarket_gatilho=?
                   WHERE id=?""",
                (pergunta, prob_sim, prob_nao, gatilho, artigo_id),
            )
            con.commit()
    except Exception as exc:
        st.error(f"Erro ao salvar Polymarket: {exc}")


def _carregar_artigo_central(artigo_id: int) -> Dict[str, Any]:
    """Carrega todos os campos de um artigo pelo ID."""
    with get_db_connection() as con:
        row = con.execute(
            "SELECT * FROM artigos WHERE id=?", (artigo_id,)
        ).fetchone()
    return dict(row) if row else {}


def _top5_clusters_scorer(data_ref: date) -> List[Dict[str, Any]]:
    """
    Fallback: carrega top-5 clusters únicos por macro_tema do banco,
    ranqueados por score (diversidade * 3 + volume * 1).
    """
    inicio = datetime.combine(data_ref, datetime.min.time())
    fim = inicio + timedelta(hours=24)
    query = """
        SELECT
            cluster_id,
            COUNT(*) AS volume_total,
            COUNT(DISTINCT portal_nome) AS diversidade,
            AVG(COALESCE(intensidade_sentimento, 0)) AS intensidade_media,
            GROUP_CONCAT(DISTINCT portal_nome) AS portais,
            GROUP_CONCAT(DISTINCT COALESCE(macro_tema,'')) AS macro_temas
        FROM artigos
        WHERE cluster_id IS NOT NULL
          AND publicado_em >= ?
          AND publicado_em < ?
        GROUP BY cluster_id
        ORDER BY (COUNT(DISTINCT portal_nome)*3.0 + COUNT(*)*1.0) DESC
    """
    with get_db_connection() as con:
        rows = con.execute(query, (inicio.isoformat(), fim.isoformat())).fetchall()

    vistos_macro: set = set()
    selecionados: List[Dict[str, Any]] = []

    for row in rows:
        r = dict(row)
        macro = (r.get("macro_temas") or "").split(",")[0].strip() or "geral"
        if macro not in vistos_macro or len(selecionados) < 5:
            vistos_macro.add(macro)
            r["macro_tema_display"] = macro
            r["score"] = r["diversidade"] * 3.0 + r["volume_total"] * 1.0
            # Busca artigo central (primeiro artigo do cluster)
            artigo = con.execute(
                """SELECT * FROM artigos
                   WHERE cluster_id=? AND publicado_em >= ? AND publicado_em < ?
                   ORDER BY intensidade_sentimento DESC NULLS LAST LIMIT 1""",
                (r["cluster_id"], inicio.isoformat(), fim.isoformat()),
            ).fetchone()
            if artigo:
                r.update({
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
            else:
                continue
            selecionados.append(r)
            if len(selecionados) == 5:
                break

    return selecionados


def _carregar_edicao_diaria_tabela(data_ref: date) -> Optional[List[Dict[str, Any]]]:
    """Tenta carregar da tabela edicao_diaria. Retorna None se não existir."""
    with get_db_connection() as con:
        tabelas = {
            row[0]
            for row in con.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        }
        if "edicao_diaria" not in tabelas:
            return None
        rows = con.execute(
            """SELECT
                   ed.posicao,
                   ed.cluster_id,
                   ed.artigo_central_id,
                   ed.macro_tema,
                   ed.score,
                   ed.aprovado AS edicao_aprovada,
                   a.titulo,
                   a.lead,
                   a.corpo_texto,
                   a.sentimento,
                   a.intensidade_sentimento,
                   a.justificativa_sentimento,
                   a.texto_final,
                   a.polymarket_pergunta,
                   a.polymarket_prob_sim,
                   a.polymarket_prob_nao,
                   a.polymarket_gatilho,
                   a.aprovado_curador,
                   (
                       SELECT GROUP_CONCAT(DISTINCT a2.portal_nome)
                       FROM artigos a2
                       WHERE a2.cluster_id = ed.cluster_id
                   ) AS portais,
                   (
                       SELECT COUNT(DISTINCT a2.portal_nome)
                       FROM artigos a2
                       WHERE a2.cluster_id = ed.cluster_id
                   ) AS diversidade_fontes,
                   (
                       SELECT COUNT(*)
                       FROM artigos a2
                       WHERE a2.cluster_id = ed.cluster_id
                   ) AS volume_total
               FROM edicao_diaria ed
               LEFT JOIN artigos a ON ed.artigo_central_id = a.id
               WHERE ed.data_edicao = ?
               ORDER BY ed.posicao ASC
               LIMIT 5""",
            (data_ref.isoformat(),),
        ).fetchall()
    if not rows:
        return None
    result = []
    for row in rows:
        d = dict(row)
        portais_raw = d.get("portais") or ""
        portais_list = [p.strip() for p in portais_raw.split(",") if p.strip()]
        result.append({
            "cluster_id": d.get("cluster_id"),
            "score": d.get("score") or 0.0,
            "diversidade": d.get("diversidade_fontes") or 0,
            "volume_total": d.get("volume_total") or 0,
            "portais": portais_list,
            "macro_tema_display": d.get("macro_tema") or "geral",
            "artigo_central_id": d.get("artigo_central_id"),
            "artigo_central_titulo": d.get("titulo"),
            "artigo_central_lead": d.get("lead"),
            "artigo_central_corpo": d.get("corpo_texto") or "",
            "sentimento_predominante": d.get("sentimento"),
            "intensidade_sentimento": d.get("intensidade_sentimento") or 0,
            "justificativa_sentimento": d.get("justificativa_sentimento") or "",
            "texto_final": d.get("texto_final") or "",
            "polymarket_pergunta": d.get("polymarket_pergunta") or "",
            "polymarket_prob_sim": d.get("polymarket_prob_sim") if d.get("polymarket_prob_sim") is not None else 50,
            "polymarket_prob_nao": d.get("polymarket_prob_nao") if d.get("polymarket_prob_nao") is not None else 50,
            "polymarket_gatilho": d.get("polymarket_gatilho") or "",
            "aprovado_curador": d.get("aprovado_curador") or d.get("edicao_aprovada") or 0,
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
    if not DB_PATH.exists():
        return 0, 0, 0
    inicio = datetime.combine(data_ref, datetime.min.time())
    fim = inicio + timedelta(hours=24)
    with get_db_connection() as con:
        total = con.execute(
            "SELECT COUNT(*) FROM artigos WHERE publicado_em >= ? AND publicado_em < ?",
            (inicio.isoformat(), fim.isoformat()),
        ).fetchone()[0]
        clusters = con.execute(
            """SELECT COUNT(DISTINCT cluster_id) FROM artigos
               WHERE cluster_id IS NOT NULL AND publicado_em >= ? AND publicado_em < ?""",
            (inicio.isoformat(), fim.isoformat()),
        ).fetchone()[0]
        aprovados = con.execute(
            """SELECT COUNT(DISTINCT cluster_id) FROM artigos
               WHERE aprovado_curador=1 AND publicado_em >= ? AND publicado_em < ?""",
            (inicio.isoformat(), fim.isoformat()),
        ).fetchone()[0]
    return total, clusters, aprovados


def _aprovar_todos(stories: List[Dict[str, Any]], data_ref: Optional[date] = None) -> None:
    """Marca aprovado_curador=1 para todos os artigos centrais, na edicao_diaria e na tabela edicoes."""
    ids = [s["artigo_central_id"] for s in stories if s.get("artigo_central_id")]
    if not ids:
        return
    with get_db_connection() as con:
        placeholders = ",".join("?" * len(ids))
        con.execute(
            f"UPDATE artigos SET aprovado_curador=1 WHERE id IN ({placeholders})",
            ids,
        )
        if data_ref is not None:
            tabelas = {
                row[0]
                for row in con.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                ).fetchall()
            }
            if "edicao_diaria" in tabelas:
                con.execute(
                    "UPDATE edicao_diaria SET aprovado=1 WHERE data_edicao=?",
                    (data_ref.isoformat(),),
                )
            if "edicoes" in tabelas:
                con.execute(
                    "UPDATE edicoes SET status='aprovado_curador' WHERE data_edicao=?",
                    (data_ref.isoformat(),),
                )
        con.commit()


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

st.set_page_config(
    page_title="TAN — Painel do Curador Editorial",
    page_icon="🌾",
    layout="wide",
)

# Migrações suaves
_migrar_colunas()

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
st.caption(f"Edição de {data_ref.strftime('%d/%m/%Y')} · Banco: `{DB_PATH}`")
st.divider()

# ---------------------------------------------------------------------------
# Carrega stories
# ---------------------------------------------------------------------------

if not DB_PATH.exists():
    st.error(f"Banco de dados não encontrado: `{DB_PATH}`")
    st.info("Execute a coleta e o pipeline ML antes de abrir o painel.")
    st.stop()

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
                from coleta.db import DatabaseManager
                db_mgr = DatabaseManager(db_path=DB_PATH)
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
    f"Banco: `{DB_PATH.name}` · "
    f"App: `analise/curador_app.py`"
)
