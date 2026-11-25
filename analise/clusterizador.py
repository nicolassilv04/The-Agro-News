"""
Módulo de agrupamento semântico de artigos usando DBSCAN com distância de cosseno.
Implementa:
  - Cálculo da matriz de distâncias de cosseno (1 - cosine_similarity)
  - DBSCAN com metric='precomputed' sobre a matriz de distâncias
  - eps configurável via variável de ambiente DBSCAN_EPS (padrão 0.20)
  - min_samples=1 para garantir que furos de reportagem formem clusters válidos
  - Identificação da notícia central (mais próxima do centroide do cluster)
  - Geração de cluster_id legível: 'cluster-{YYYY-MM-DD}-{idx}'
Sprint 3 — The Agro News.
"""

from __future__ import annotations

import logging
import os
from datetime import date
from typing import List, Dict, Any, Optional, Tuple

import numpy as np
from sklearn.cluster import DBSCAN
from sklearn.metrics.pairwise import cosine_similarity

logger = logging.getLogger("analise.clusterizador")

# ---------------------------------------------------------------------------
# Parâmetros configuráveis
# ---------------------------------------------------------------------------
DBSCAN_EPS: float = float(os.environ.get("DBSCAN_EPS", "0.20"))
DBSCAN_MIN_SAMPLES: int = int(os.environ.get("DBSCAN_MIN_SAMPLES", "1"))


# ---------------------------------------------------------------------------
# Tipos de retorno
# ---------------------------------------------------------------------------

class ResultadoCluster:
    """Resultado de agrupamento para um artigo."""

    def __init__(
        self,
        artigo_id: int,
        cluster_idx: int,
        cluster_id: str,
        e_central: bool = False,
        distancia_centroide: float = 0.0,
    ):
        self.artigo_id = artigo_id
        self.cluster_idx = cluster_idx
        self.cluster_id = cluster_id
        self.e_central = e_central
        self.distancia_centroide = distancia_centroide

    def __repr__(self) -> str:
        central = " [CENTRAL]" if self.e_central else ""
        return (
            f"<ResultadoCluster artigo_id={self.artigo_id} "
            f"cluster_id={self.cluster_id}{central}>"
        )


# ---------------------------------------------------------------------------
# Funções principais
# ---------------------------------------------------------------------------

def calcular_matriz_distancias(embeddings: np.ndarray) -> np.ndarray:
    """
    Calcula a matriz de distâncias de cosseno a partir dos embeddings.
    dist_cosseno = 1 - cosine_similarity

    Como os vetores estão L2-normalizados (normalize_embeddings=True no encode),
    cosine_similarity = produto escalar → operação O(n²) altamente eficiente via BLAS.

    Garante que valores fiquem no intervalo [0, 2] e clipa arredondamentos negativos.
    """
    sim = cosine_similarity(embeddings)
    dist = 1.0 - sim
    dist = np.clip(dist, 0.0, 2.0)
    # Garantir simetria perfeita e diagonal zero
    np.fill_diagonal(dist, 0.0)
    return dist.astype(np.float64)


def clusterizar(
    embeddings: np.ndarray,
    data_ref: Optional[date] = None,
    eps: float = DBSCAN_EPS,
    min_samples: int = DBSCAN_MIN_SAMPLES,
) -> Tuple[np.ndarray, str]:
    """
    Executa o DBSCAN sobre a matriz de distâncias de cosseno e retorna
    os rótulos de cluster e o prefixo de data usado nos cluster_ids.

    Args:
        embeddings: Matriz de shape (n_artigos, embedding_dim) com vetores normalizados.
        data_ref: Data de referência para o prefixo do cluster_id (padrão: hoje).
        eps: Raio máximo de vizinhança (intervalo recomendado: 0.15–0.25).
        min_samples: Mínimo de amostras por cluster (1 = todo ponto é válido).

    Returns:
        (labels, data_str) onde labels é o array de int com o índice de cluster
        (-1 = ruído, mas como min_samples=1 isso nunca ocorre) e data_str
        é a string de data no formato YYYY-MM-DD.
    """
    if len(embeddings) == 0:
        return np.array([], dtype=int), str(data_ref or date.today())

    data_str = str(data_ref or date.today())

    logger.info(
        "Iniciando DBSCAN: n=%d | eps=%.3f | min_samples=%d | data=%s",
        len(embeddings), eps, min_samples, data_str,
    )

    dist_matrix = calcular_matriz_distancias(embeddings)

    db = DBSCAN(eps=eps, min_samples=min_samples, metric="precomputed", n_jobs=-1)
    labels = db.fit_predict(dist_matrix)

    n_clusters = len(set(labels)) - (1 if -1 in labels else 0)
    n_ruido = int(np.sum(labels == -1))
    logger.info(
        "DBSCAN concluído: %d clusters formados | %d pontos de ruído",
        n_clusters, n_ruido,
    )

    return labels, data_str


def identificar_noticias_centrais(
    embeddings: np.ndarray,
    labels: np.ndarray,
) -> Dict[int, Tuple[int, float]]:
    """
    Para cada cluster, identifica o artigo mais próximo do centroide.

    O centroide é calculado como a média aritmética dos vetores do cluster.
    A proximidade é medida pela distância de cosseno ao centroide.

    Returns:
        Dict {cluster_idx: (posição_no_array, distância_ao_centroide)}
    """
    centrais: Dict[int, Tuple[int, float]] = {}

    for cluster_idx in set(labels):
        if cluster_idx == -1:
            continue

        indices_cluster = np.where(labels == cluster_idx)[0]
        vecs = embeddings[indices_cluster]

        # Centroide como média e re-normalização
        centroide = vecs.mean(axis=0)
        norma = np.linalg.norm(centroide)
        if norma > 0:
            centroide = centroide / norma

        # Distância de cosseno de cada artigo ao centroide
        dists = 1.0 - np.dot(vecs, centroide)
        idx_central_local = int(np.argmin(dists))
        idx_central_global = int(indices_cluster[idx_central_local])
        dist_min = float(dists[idx_central_local])

        centrais[cluster_idx] = (idx_central_global, dist_min)

    return centrais


def gerar_resultados_cluster(
    artigo_ids: List[int],
    embeddings: np.ndarray,
    data_ref: Optional[date] = None,
    eps: float = DBSCAN_EPS,
    min_samples: int = DBSCAN_MIN_SAMPLES,
) -> List[ResultadoCluster]:
    """
    Função principal: recebe IDs e embeddings dos artigos, executa o DBSCAN
    e retorna uma lista de ResultadoCluster com cluster_id e flag de notícia central.

    Args:
        artigo_ids: Lista de IDs do banco (posição i corresponde ao embedding i).
        embeddings: Matriz numpy de embeddings normalizados.
        data_ref: Data de referência (padrão hoje).
        eps: Parâmetro eps do DBSCAN.
        min_samples: Parâmetro min_samples do DBSCAN.

    Returns:
        Lista de ResultadoCluster ordenada pela posição original.
    """
    if len(artigo_ids) == 0:
        return []

    labels, data_str = clusterizar(embeddings, data_ref=data_ref, eps=eps, min_samples=min_samples)
    centrais = identificar_noticias_centrais(embeddings, labels)

    resultados: List[ResultadoCluster] = []
    for pos, (artigo_id, cluster_idx) in enumerate(zip(artigo_ids, labels)):
        cluster_id = (
            f"cluster-{data_str}-{cluster_idx:04d}"
            if cluster_idx >= 0
            else f"cluster-{data_str}-ruido-{pos:04d}"
        )

        # Verifica se este artigo é o central do cluster
        e_central = False
        dist_centroide = 0.0
        if cluster_idx in centrais:
            pos_central, dist_c = centrais[cluster_idx]
            e_central = pos == pos_central
            dist_centroide = dist_c

        resultados.append(
            ResultadoCluster(
                artigo_id=artigo_id,
                cluster_idx=int(cluster_idx),
                cluster_id=cluster_id,
                e_central=e_central,
                distancia_centroide=dist_centroide,
            )
        )

    return resultados
