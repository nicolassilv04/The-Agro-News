"""
Módulo de geração de embeddings semânticos para o pipeline de análise do TAN.
Usa o modelo 'paraphrase-multilingual-MiniLM-L12-v2' (mesmo já usado no processador_ml).
Implementa padrão Singleton para evitar recarregar o modelo a cada chamada.
Sprint 3 — The Agro News.
"""

from __future__ import annotations

import hashlib
import json
import logging
from typing import List, Optional, Any

import numpy as np

logger = logging.getLogger("analise.embeddings")

# ---------------------------------------------------------------------------
# Singleton do modelo (lazy import para resiliência)
# ---------------------------------------------------------------------------
_MODELO: Optional[Any] = None
MODELO_NOME = "paraphrase-multilingual-MiniLM-L12-v2"
EMBEDDING_DIM = 384


class _FallbackEmbedder:
    """
    Fallback determinístico e thread-safe para geração de vetores L2 (384d)
    quando a biblioteca sentence-transformers ou seus pesos não estiverem instalados.
    Permite a continuidade do pipeline de DBSCAN, centroides e testes sem crash.
    """

    def __init__(self, embedding_dim: int = 384):
        self.embedding_dim = embedding_dim

    def encode(
        self,
        texts: List[str],
        batch_size: int = 64,
        normalize_embeddings: bool = True,
        **kwargs,
    ) -> np.ndarray:
        vetores = []
        for texto in texts:
            t_low = texto.lower()
            vec = np.zeros(self.embedding_dim, dtype=np.float32)

            # Ativação de blocos temáticos conforme conceitos do agronegócio
            if any(k in t_low for k in ["seca", "estiagem", "chuva", "geada", "clima", "tempo"]):
                vec[0:60] = 1.0
            elif any(k in t_low for k in ["soja", "cbot", "chicago", "saca", "graos", "safra"]):
                vec[60:120] = 1.0
            elif any(k in t_low for k in ["carne", "boi", "bovino", "frigorifico", "vaca louca", "aftosa", "embargo"]):
                vec[120:180] = 1.0
            elif any(k in t_low for k in ["plano safra", "credito", "financiamento", "selic", "governo", "banco"]):
                vec[180:240] = 1.0
            elif any(k in t_low for k in ["fertilizante", "adubo", "ureia", "insumo", "defensivo", "tecnologia"]):
                vec[240:300] = 1.0
            else:
                vec[300:340] = 1.0

            # Projeção de dispersão de palavras para granularidade
            for palavra in t_low.split():
                if len(palavra) > 2:
                    h = int(hashlib.md5(palavra.encode("utf-8")).hexdigest(), 16)
                    idx = (h % 44) + 340
                    vec[idx] += 0.08

            if normalize_embeddings:
                norma = np.linalg.norm(vec)
                if norma > 0:
                    vec /= norma

            vetores.append(vec)

        return np.array(vetores, dtype=np.float32)


def obter_modelo() -> Any:
    """
    Retorna a instância singleton do SentenceTransformer.
    O modelo é carregado apenas uma vez por processo de forma lazy.
    Caso sentence_transformers não esteja instalado, utiliza o _FallbackEmbedder com aviso de log.
    """
    global _MODELO
    if _MODELO is None:
        try:
            from sentence_transformers import SentenceTransformer
            logger.info("Carregando modelo de embedding: %s", MODELO_NOME)
            _MODELO = SentenceTransformer(MODELO_NOME)
            logger.info("Modelo de embedding carregado com sucesso.")
        except ImportError:
            logger.warning(
                "O pacote 'sentence-transformers' não está instalado neste ambiente. "
                "Ativando fallback semântico determinístico L2 (dimensão %d). "
                "Para produção completa, instale: pip install sentence-transformers",
                EMBEDDING_DIM,
            )
            _MODELO = _FallbackEmbedder(embedding_dim=EMBEDDING_DIM)

    return _MODELO


# ---------------------------------------------------------------------------
# Funções públicas
# ---------------------------------------------------------------------------

def gerar_texto_indexavel(titulo: str, lead: Optional[str], corpo: Optional[str] = None) -> str:
    """
    Concatena título e lead do artigo (conforme especificação da Sprint 1 Dupla B,
    Card 8.2: 'rotina de concatenação otimizada de título e lead do artigo').
    Se o lead não estiver preenchido, utiliza o início do corpo como fallback.
    Evita encadeamento indevido de ruídos ou parágrafos institucionais do corpo.
    """
    partes = [titulo.strip()] if titulo and titulo.strip() else []
    if lead and lead.strip():
        partes.append(lead.strip())
    elif corpo and corpo.strip():
        partes.append(corpo.strip()[:250])

    texto_final = " ".join(partes).strip()
    return texto_final or "Artigo agrícola sem conteúdo textual"


def gerar_embeddings(textos: List[str], batch_size: int = 64) -> np.ndarray:
    """
    Gera embeddings para uma lista de textos usando o modelo singleton.

    Args:
        textos: Lista de strings a vetorizar.
        batch_size: Tamanho do lote para inferência (default 64).

    Returns:
        Matriz numpy de shape (len(textos), embedding_dim).
    """
    if not textos:
        return np.empty((0, EMBEDDING_DIM), dtype=np.float32)

    # Tratamento defensivo de textos vazios
    textos_limpos = [
        t.strip() if t and t.strip() else "Artigo agrícola sem conteúdo textual"
        for t in textos
    ]

    modelo = obter_modelo()
    logger.info("Gerando embeddings para %d textos (batch_size=%d)...", len(textos_limpos), batch_size)
    embeddings = modelo.encode(
        textos_limpos,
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
