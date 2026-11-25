"""
Módulo de geração de embeddings semânticos para o pipeline de análise do TAN.
Usa o modelo 'paraphrase-multilingual-MiniLM-L12-v2' (mesmo já usado no processador_ml).
Implementa padrão Singleton para evitar recarregar o modelo a cada chamada.
Sprint 3 — The Agro News.
"""

from __future__ import annotations

import json
import logging
from typing import List, Optional

import numpy as np
from sentence_transformers import SentenceTransformer

logger = logging.getLogger("analise.embeddings")

# ---------------------------------------------------------------------------
# Singleton do modelo
# ---------------------------------------------------------------------------
_MODELO: Optional[SentenceTransformer] = None
MODELO_NOME = "paraphrase-multilingual-MiniLM-L12-v2"


def obter_modelo() -> SentenceTransformer:
    """
    Retorna a instância singleton do SentenceTransformer.
    O modelo é carregado apenas uma vez por processo.
    """
    global _MODELO
    if _MODELO is None:
        logger.info("Carregando modelo de embedding: %s", MODELO_NOME)
        _MODELO = SentenceTransformer(MODELO_NOME)
        logger.info("Modelo de embedding carregado com sucesso.")
    return _MODELO


# ---------------------------------------------------------------------------
# Funções públicas
# ---------------------------------------------------------------------------

def gerar_texto_indexavel(titulo: str, lead: Optional[str], corpo: Optional[str]) -> str:
    """
    Concatena título + lead + primeiros 500 caracteres do corpo para criar
    um texto compacto que representa semanticamente a matéria.
    Prioriza título e lead para reduzir ruído de conteúdo publicitário.
    """
    partes = [titulo.strip()]
    if lead and lead.strip():
        partes.append(lead.strip())
    if corpo and corpo.strip():
        # Limitar corpo para reduzir custo computacional do embedding
        partes.append(corpo.strip()[:500])
    return " ".join(partes)


def gerar_embeddings(textos: List[str], batch_size: int = 64) -> np.ndarray:
    """
    Gera embeddings para uma lista de textos usando o modelo singleton.

    Args:
        textos: Lista de strings a vetorizar.
        batch_size: Tamanho do lote para inferência (default 64).

    Returns:
        Matriz numpy de shape (len(textos), embedding_dim).
    """
    modelo = obter_modelo()
    logger.info("Gerando embeddings para %d textos (batch_size=%d)...", len(textos), batch_size)
    embeddings = modelo.encode(
        textos,
        batch_size=batch_size,
        show_progress_bar=False,
        convert_to_numpy=True,
        normalize_embeddings=True,  # vetores L2-normalizados → produto escalar = cosseno
    )
    logger.info("Embeddings gerados: shape=%s", embeddings.shape)
    return embeddings


def embedding_para_json(embedding: np.ndarray) -> str:
    """Serializa um vetor numpy para JSON compacto (lista de floats com 6 casas decimais)."""
    return json.dumps([round(float(v), 6) for v in embedding])


def json_para_embedding(embedding_json: str) -> np.ndarray:
    """Desserializa um embedding JSON para numpy array."""
    return np.array(json.loads(embedding_json), dtype=np.float32)
