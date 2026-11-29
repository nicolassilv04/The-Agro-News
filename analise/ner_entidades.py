"""
Módulo de NER (Named Entity Recognition) com spaCy pt_core_news_lg.
Extrai entidades estratégicas de artigos agrícolas e aplica multiplicador +1.5
no score de clusters com menções a entidades cruciais.
Sprint 4 — The Agro News.
Aceite: extração < 100ms/artigo, entidades macro > corporativas no ranking.
"""

from __future__ import annotations

import json
import logging
import threading
import time
from typing import TYPE_CHECKING, Any, Dict, List, Optional, Tuple

if TYPE_CHECKING:
    from analise.scorer import ClusterRanking

logger = logging.getLogger("analise.ner_entidades")


# ---------------------------------------------------------------------------
# Catálogo de entidades estratégicas
# ---------------------------------------------------------------------------

ENTIDADES_ESTRATEGICAS: Dict[str, List[str]] = {
    # Órgãos e instituições-chave
    "orgaos": [
        "mapa", "conab", "embrapa", "usda", "ibge", "secex", "cna", "mdic",
        "banco central", "bacen", "febraban", "bndes", "abc brasil",
        "cme group", "cbot", "bm&fbovespa", "b3",
    ],
    # Países e mercados estratégicos
    "paises": [
        "china", "eua", "estados unidos", "argentina", "rússia", "ucrânia",
        "índia", "europa", "union europeia", "japão", "coreia",
    ],
    # Commodities e culturas
    "commodities": [
        "soja", "milho", "trigo", "arroz", "café", "algodão", "cana",
        "açúcar", "boi gordo", "frango", "suíno", "proteína animal",
        "etanol", "biodiesel",
    ],
    # Indicadores macroeconômicos
    "macroeconomia": [
        "taxa selic", "selic", "câmbio", "dólar", "real", "inflação", "ipca",
        "pib", "exportação", "importação", "balança comercial", "superávit",
    ],
    # Eventos climáticos críticos
    "clima": [
        "geada", "seca", "estiagem", "el niño", "la niña", "inundação",
        "enchente", "quebra de safra", "veranico",
    ],
    # Eventos regulatórios e políticas
    "regulatorio": [
        "embargo", "sanção", "habilitação", "licença", "decreto", "lei",
        "plano safra", "pronaf", "proagro", "garantia safra",
    ],
}

# Lista flat para busca rápida
TERMOS_ESTRATEGICOS_FLAT: List[str] = [
    termo
    for termos in ENTIDADES_ESTRATEGICAS.values()
    for termo in termos
]

# Multiplicador aplicado quando há entidades estratégicas
MULTIPLICADOR_ENTIDADE_ESTRATEGICA: float = 1.5


# ---------------------------------------------------------------------------
# Inicialização lazy (singleton thread-safe) do modelo spaCy
# ---------------------------------------------------------------------------

_NLP_MODEL = None
_NLP_LOCK = threading.Lock()


def _obter_modelo_nlp():
    """Lazy singleton thread-safe para pt_core_news_lg."""
    global _NLP_MODEL
    if _NLP_MODEL is None:
        with _NLP_LOCK:
            if _NLP_MODEL is None:
                try:
                    import spacy
                    _NLP_MODEL = spacy.load("pt_core_news_lg")
                    logger.info("spaCy pt_core_news_lg carregado com sucesso.")
                except OSError:
                    logger.warning(
                        "Modelo pt_core_news_lg não encontrado. "
                        "Execute: python -m spacy download pt_core_news_lg"
                    )
                    _NLP_MODEL = None
                except ImportError:
                    logger.warning(
                        "spaCy não instalado. "
                        "Execute: scripts/setup_nlp.py para instalar."
                    )
                    _NLP_MODEL = None
    return _NLP_MODEL


# ---------------------------------------------------------------------------
# Extração de entidades
# ---------------------------------------------------------------------------

def extrair_entidades(texto: str, usar_spacy: bool = True) -> Dict[str, Any]:
    """
    Extrai entidades estratégicas de um texto.

    Estratégia dual:
    1. Busca por substring no catálogo (sempre, rápido)
    2. NER spaCy para entidades não-catalogadas (ORG, LOC, PER, GPE)

    Args:
        texto: Texto a analisar (título + lead recomendado para velocidade).
        usar_spacy: Se False, usa apenas busca por substring (fallback sem modelo).

    Returns:
        {
            "termos_estrategicos": ["soja", "china"],   # matches no catálogo
            "entidades_spacy": [{"texto": "Mato Grosso", "tipo": "LOC"}],
            "tem_entidade_estrategica": True,            # True se len(termos) > 0
            "categorias_ativas": ["commodities", "paises"],
            "duracao_ms": 12.34,
        }
    """
    inicio = time.perf_counter()
    texto_lower = texto.lower()

    # 1. Busca rápida por substring no catálogo (< 5ms típico)
    termos_encontrados: List[str] = []
    categorias_ativas: set = set()
    for categoria, termos in ENTIDADES_ESTRATEGICAS.items():
        for termo in termos:
            if termo in texto_lower:
                termos_encontrados.append(termo)
                categorias_ativas.add(categoria)

    # 2. NER spaCy (alvo < 95ms adicionais); trunca em 500 chars para manter SLA
    entidades_spacy: List[Dict[str, str]] = []
    if usar_spacy:
        nlp = _obter_modelo_nlp()
        if nlp is not None:
            doc = nlp(texto[:500])
            entidades_spacy = [
                {"texto": ent.text, "tipo": ent.label_}
                for ent in doc.ents
                if ent.label_ in {"ORG", "LOC", "GPE", "PER"}
            ]

    duracao_ms = (time.perf_counter() - inicio) * 1000
    if duracao_ms > 100:
        logger.warning(
            "NER ultrapassou 100ms: %.1fms para texto de %d chars",
            duracao_ms,
            len(texto),
        )

    return {
        "termos_estrategicos": list(set(termos_encontrados)),
        "entidades_spacy": entidades_spacy,
        "tem_entidade_estrategica": len(termos_encontrados) > 0,
        "categorias_ativas": list(categorias_ativas),
        "duracao_ms": round(duracao_ms, 2),
    }


# ---------------------------------------------------------------------------
# Aplicação do multiplicador de score
# ---------------------------------------------------------------------------

def aplicar_peso_ner(cluster: "ClusterRanking", resultado_ner: Dict[str, Any]) -> float:
    """
    Aplica multiplicador +1.5 se o cluster tem entidades estratégicas.

    Score_ajustado = Score_original × 1.5  (se tem_entidade_estrategica)
    Score_ajustado = Score_original         (caso contrário)

    Args:
        cluster: Instância de ClusterRanking com score base já calculado.
        resultado_ner: Dict retornado por extrair_entidades().

    Returns:
        Score ajustado (float).
    """
    if resultado_ner.get("tem_entidade_estrategica"):
        return cluster.score * MULTIPLICADOR_ENTIDADE_ESTRATEGICA
    return cluster.score


# ---------------------------------------------------------------------------
# Pipeline NER em lote
# ---------------------------------------------------------------------------

def analisar_clusters_ner(
    clusters: "List[ClusterRanking]",
) -> "List[Tuple[ClusterRanking, Dict[str, Any], float]]":
    """
    Processa lista de clusters com NER e retorna tuplas
    (cluster_original, resultado_ner, score_ajustado).

    Reordena por score_ajustado decrescente.
    Loga: quantos clusters tiveram score amplificado.

    Args:
        clusters: Lista de ClusterRanking já com score base.

    Returns:
        Lista de tuplas (ClusterRanking, resultado_ner, score_ajustado)
        ordenada por score_ajustado decrescente.
    """
    resultados: List[Tuple[ClusterRanking, Dict[str, Any], float]] = []
    amplificados = 0

    for cluster in clusters:
        # Texto de análise = título + lead do artigo central
        titulo = cluster.artigo_central_titulo or ""
        lead = cluster.artigo_central_lead or ""
        texto = f"{titulo}. {lead}".strip()

        resultado_ner = extrair_entidades(texto)
        score_ajustado = aplicar_peso_ner(cluster, resultado_ner)

        if score_ajustado != cluster.score:
            amplificados += 1
            logger.debug(
                "Cluster %s amplificado: %.1f → %.1f | termos: %s",
                cluster.cluster_id,
                cluster.score,
                score_ajustado,
                resultado_ner["termos_estrategicos"],
            )

        # Atualizar entidades no próprio objeto para rastreabilidade
        cluster.entidades_estrategicas = resultado_ner["termos_estrategicos"]

        resultados.append((cluster, resultado_ner, score_ajustado))

    # Reordenar por score_ajustado decrescente
    resultados.sort(key=lambda t: t[2], reverse=True)

    logger.info(
        "NER em lote concluído: %d clusters processados, %d amplificados (×%.1f).",
        len(clusters),
        amplificados,
        MULTIPLICADOR_ENTIDADE_ESTRATEGICA,
    )

    return resultados


# ---------------------------------------------------------------------------
# Persistência dos resultados NER no banco
# ---------------------------------------------------------------------------

def salvar_ner_artigo(db: Any, artigo_id: int, resultado_ner: Dict[str, Any]) -> None:
    """
    Persiste resultado NER no artigo. Migração suave das colunas:
      - ner_termos        TEXT   (JSON array de strings)
      - ner_categorias    TEXT   (JSON array de strings)
      - ner_tem_estrategico INTEGER (0 ou 1)

    As colunas são criadas via ALTER TABLE caso não existam (migração suave).

    Args:
        db: Instância de DatabaseManager (ou qualquer objeto com .conn ou .execute).
        artigo_id: ID do artigo a atualizar.
        resultado_ner: Dict retornado por extrair_entidades().
    """
    ner_termos = json.dumps(resultado_ner.get("termos_estrategicos", []), ensure_ascii=False)
    ner_categorias = json.dumps(resultado_ner.get("categorias_ativas", []), ensure_ascii=False)
    ner_tem_estrategico = 1 if resultado_ner.get("tem_entidade_estrategica") else 0

    # Obter conexão: suporta DatabaseManager ou sqlite3.Connection direto
    if hasattr(db, "get_connection"):
        conn_context = db.get_connection()
    elif hasattr(db, "execute"):
        # É uma conexão sqlite3 direta
        conn_context = None
        conn = db
    else:
        conn = getattr(db, "conn", None) or getattr(db, "_conn", None)
        conn_context = None

    if conn_context is not None:
        with conn_context as conn:
            _garantir_colunas_ner(conn)
            try:
                conn.execute(
                    """
                    UPDATE artigos
                    SET ner_termos = ?,
                        ner_categorias = ?,
                        ner_tem_estrategico = ?
                    WHERE id = ?
                    """,
                    (ner_termos, ner_categorias, ner_tem_estrategico, artigo_id),
                )
                conn.commit()
                logger.debug("NER salvo para artigo id=%d.", artigo_id)
            except Exception as exc:
                logger.error("Erro ao salvar NER para artigo id=%d: %s", artigo_id, exc)
    elif conn is not None:
        _garantir_colunas_ner(conn)
        try:
            conn.execute(
                """
                UPDATE artigos
                SET ner_termos = ?,
                    ner_categorias = ?,
                    ner_tem_estrategico = ?
                WHERE id = ?
                """,
                (ner_termos, ner_categorias, ner_tem_estrategico, artigo_id),
            )
            conn.commit()
            logger.debug("NER salvo para artigo id=%d.", artigo_id)
        except Exception as exc:
            logger.error("Erro ao salvar NER para artigo id=%d: %s", artigo_id, exc)
    else:
        logger.error("salvar_ner_artigo: objeto db inválido.")


def _garantir_colunas_ner(conn: Any) -> None:
    """
    Adiciona colunas NER à tabela 'artigos' caso ainda não existam.
    Idempotente — ignora erros de 'duplicate column name'.
    """
    colunas = [
        ("ner_termos", "TEXT"),
        ("ner_categorias", "TEXT"),
        ("ner_tem_estrategico", "INTEGER"),
    ]
    for col_nome, col_tipo in colunas:
        try:
            conn.execute(f"ALTER TABLE artigos ADD COLUMN {col_nome} {col_tipo}")
            conn.commit()
            logger.info("Coluna '%s' adicionada à tabela artigos.", col_nome)
        except Exception:
            # Coluna já existe — ignorar
            pass
