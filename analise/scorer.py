"""
Módulo de scoring e ranking de clusters do The Agro News.
Implementa:
  - Fórmula de pontuação: Score = (D × 3.0) + (Volume_Total × 1.0)
    onde D = quantidade de portais únicos no cluster
  - Métrica de diversidade de fontes (D)
  - Identificação da notícia central (artigo mais próximo do centroide)
  - Ordenação e ranking de clusters das últimas 24 horas
  - Garantia: 4 portais distintos sempre > 5 publicações de 1 único portal
    Prova: (4×3.0 + 4×1.0 = 16.0) > (1×3.0 + 5×1.0 = 8.0) ✓
  - Multiplicador NER +1.5 para clusters com entidades estratégicas (Sprint 4)
Sprint 3/4 — The Agro News.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional

import numpy as np

from analise.embeddings import json_para_embedding

logger = logging.getLogger("analise.scorer")


# ---------------------------------------------------------------------------
# Coeficientes da fórmula de score
# ---------------------------------------------------------------------------
COEF_DIVERSIDADE = 3.0
COEF_VOLUME = 1.0


# ---------------------------------------------------------------------------
# Tipos de retorno
# ---------------------------------------------------------------------------

@dataclass
class ClusterRanking:
    """Dados consolidados de um cluster para exibição no ranking."""
    cluster_id: str
    score: float
    diversidade_fontes: int          # D = portais únicos
    volume_total: int                # Número total de artigos
    portais: List[str]               # Lista dos portais únicos
    sentimento_predominante: Optional[str]  # POSITIVO/NEGATIVO/NEUTRO
    intensidade_media: float         # Média das intensidades
    artigo_central_id: Optional[int]       # ID do artigo mais central
    artigo_central_titulo: Optional[str]   # Título do artigo central
    artigo_central_lead: Optional[str]     # Lead do artigo central
    artigos: List[Dict[str, Any]] = field(default_factory=list)  # Artigos do cluster
    # Sprint 4 — NER: entidades estratégicas identificadas no artigo central
    entidades_estrategicas: List[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "cluster_id": self.cluster_id,
            "score": round(self.score, 2),
            "diversidade_fontes": self.diversidade_fontes,
            "volume_total": self.volume_total,
            "portais": self.portais,
            "sentimento_predominante": self.sentimento_predominante,
            "intensidade_media": round(self.intensidade_media, 1),
            "artigo_central_id": self.artigo_central_id,
            "artigo_central_titulo": self.artigo_central_titulo,
            "artigo_central_lead": self.artigo_central_lead,
            "entidades_estrategicas": self.entidades_estrategicas,
        }


# ---------------------------------------------------------------------------
# Funções de cálculo
# ---------------------------------------------------------------------------

def calcular_diversidade(portais: List[str]) -> int:
    """
    Retorna D = quantidade de portais (fontes) únicos no cluster.
    Case-insensitive para evitar duplicatas por variação de case.
    """
    return len({p.strip().lower() for p in portais if p})


def calcular_score(diversidade: int, volume: int) -> float:
    """
    Fórmula de pontuação do cluster:
        Score = (D × 3.0) + (Volume_Total × 1.0)

    Garante que diversidade de fontes seja 3× mais valorizada que volume bruto.
    Exemplo: 4 portais, 4 artigos → Score = 16.0
             1 portal, 5 artigos  → Score =  8.0 ✓
    """
    return (diversidade * COEF_DIVERSIDADE) + (volume * COEF_VOLUME)


def _sentimento_predominante(artigos: List[Dict[str, Any]]) -> Optional[str]:
    """
    Calcula o sentimento predominante do cluster por votação majoritária.
    Em caso de empate, prioriza NEGATIVO > POSITIVO > NEUTRO (conservadorismo informativo).
    """
    contagem: Dict[str, int] = {"POSITIVO": 0, "NEGATIVO": 0, "NEUTRO": 0}
    for artigo in artigos:
        s = artigo.get("sentimento")
        if s in contagem:
            contagem[s] += 1

    if all(v == 0 for v in contagem.values()):
        return None

    # Prioridade de desempate: NEGATIVO > POSITIVO > NEUTRO
    return max(contagem, key=lambda k: (contagem[k], {"NEGATIVO": 2, "POSITIVO": 1, "NEUTRO": 0}[k]))


def _intensidade_media(artigos: List[Dict[str, Any]]) -> float:
    """Calcula a intensidade média dos artigos com sentimento definido."""
    intensidades = [
        a["intensidade_sentimento"]
        for a in artigos
        if a.get("intensidade_sentimento") is not None
    ]
    if not intensidades:
        return 0.0
    return sum(intensidades) / len(intensidades)


def _identificar_central(artigos: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """
    Identifica o artigo mais central do cluster calculando o centroide dos
    embeddings disponíveis e retornando o artigo com menor distância de cosseno ao centroide.

    Fallback: se nenhum embedding estiver disponível, retorna o primeiro artigo da lista.
    """
    artigos_com_embedding = [
        a for a in artigos if a.get("embedding_json")
    ]

    if not artigos_com_embedding:
        # Fallback sem embeddings: retorna o artigo mais recente
        return artigos[0] if artigos else None

    embeddings = []
    for artigo in artigos_com_embedding:
        try:
            vec = json_para_embedding(artigo["embedding_json"])
            embeddings.append(vec)
        except Exception:
            embeddings.append(None)

    # Filtrar embeddings válidos
    validos = [(a, e) for a, e in zip(artigos_com_embedding, embeddings) if e is not None]
    if not validos:
        return artigos[0] if artigos else None

    vecs = np.array([e for _, e in validos])
    artigos_validos = [a for a, _ in validos]

    # Centroide normalizado
    centroide = vecs.mean(axis=0)
    norma = np.linalg.norm(centroide)
    if norma > 0:
        centroide = centroide / norma

    # Menor distância de cosseno ao centroide
    dists = 1.0 - np.dot(vecs, centroide)
    idx_central = int(np.argmin(dists))

    return artigos_validos[idx_central]


# ---------------------------------------------------------------------------
# Função principal de ranking
# ---------------------------------------------------------------------------

def rankear_clusters(
    artigos: List[Dict[str, Any]],
    aplicar_ner: bool = True,
) -> List[ClusterRanking]:
    """
    Agrupa artigos por cluster_id, calcula score e retorna lista ordenada
    decrescentemente por score.

    Sprint 4: quando `aplicar_ner=True`, aplica NER estratégico no artigo
    central de cada cluster e multiplica o score por 1.5 quando há menção
    a entidades estratégicas (commodities, órgãos, países, macro, clima,
    regulatório).

    Args:
        artigos: Lista de dicts do banco (campo obrigatório: 'cluster_id',
                 'portal_nome'). Tipicamente vinda de
                 DatabaseManager.obter_artigos_ultimas_24h().
        aplicar_ner: Se True (padrão), integra peso estratégico via NER.
                     Passe False para manter comportamento da Sprint 3.

    Returns:
        Lista de ClusterRanking ordenada por score (maior primeiro).
        Artigos sem cluster_id são ignorados.
    """
    # Agrupar por cluster_id
    grupos: Dict[str, List[Dict[str, Any]]] = {}
    for artigo in artigos:
        cid = artigo.get("cluster_id")
        if not cid:
            continue
        grupos.setdefault(cid, []).append(artigo)

    rankings: List[ClusterRanking] = []

    for cluster_id, membros in grupos.items():
        portais = [m["portal_nome"] for m in membros if m.get("portal_nome")]
        diversidade = calcular_diversidade(portais)
        volume = len(membros)
        score = calcular_score(diversidade, volume)

        sentimento = _sentimento_predominante(membros)
        intensidade = _intensidade_media(membros)
        central = _identificar_central(membros)

        rankings.append(
            ClusterRanking(
                cluster_id=cluster_id,
                score=score,
                diversidade_fontes=diversidade,
                volume_total=volume,
                portais=sorted(set(p.strip() for p in portais)),
                sentimento_predominante=sentimento,
                intensidade_media=intensidade,
                artigo_central_id=central.get("id") if central else None,
                artigo_central_titulo=central.get("titulo") if central else None,
                artigo_central_lead=central.get("lead") if central else None,
                artigos=membros,
            )
        )

    # Sprint 4 — NER: ajustar scores com peso estratégico
    if aplicar_ner and rankings:
        try:
            from analise.ner_entidades import extrair_entidades, aplicar_peso_ner  # noqa: PLC0415
            amplificados = 0
            for cluster in rankings:
                titulo = cluster.artigo_central_titulo or ""
                lead = cluster.artigo_central_lead or ""
                texto = f"{titulo}. {lead}".strip()
                resultado_ner = extrair_entidades(texto)
                score_ner = aplicar_peso_ner(cluster, resultado_ner)
                if score_ner != cluster.score:
                    amplificados += 1
                cluster.score = score_ner
                cluster.entidades_estrategicas = resultado_ner["termos_estrategicos"]
            logger.info(
                "NER aplicado em rankear_clusters: %d/%d clusters amplificados.",
                amplificados,
                len(rankings),
            )
        except Exception as exc:  # noqa: BLE001
            logger.warning("NER indisponível em rankear_clusters, scores sem ajuste: %s", exc)

    # Ordenar decrescentemente por score (desempate por diversidade, depois volume)
    rankings.sort(key=lambda r: (r.score, r.diversidade_fontes, r.volume_total), reverse=True)

    logger.info(
        "Ranking gerado: %d clusters | Top score: %.1f | Cluster líder: %s",
        len(rankings),
        rankings[0].score if rankings else 0.0,
        rankings[0].cluster_id if rankings else "N/A",
    )

    return rankings


def imprimir_ranking(rankings: List[ClusterRanking], top_n: int = 10) -> None:
    """
    Imprime um relatório formatado do ranking de clusters no console.
    Útil para execução via CLI com --rank-24h.
    """
    print("\n" + "=" * 70)
    print(f"  RANKING DE CLUSTERS — ÚLTIMAS 24H  |  Top {min(top_n, len(rankings))}")
    print("=" * 70)

    for pos, cluster in enumerate(rankings[:top_n], 1):
        sentimento_tag = {
            "POSITIVO": "[+]",
            "NEGATIVO": "[-]",
            "NEUTRO": "[=]",
        }.get(cluster.sentimento_predominante or "", "[?]")

        print(f"\n#{pos:02d}  {cluster.cluster_id}")
        print(f"     Score: {cluster.score:.1f}  |  Fontes: {cluster.diversidade_fontes}  |  Artigos: {cluster.volume_total}")
        print(f"     Sentimento: {sentimento_tag} {cluster.sentimento_predominante or 'N/A'}  ({cluster.intensidade_media:.0f}%)")
        print(f"     Portais: {', '.join(cluster.portais[:5])}" + (" ..." if len(cluster.portais) > 5 else ""))
        if cluster.artigo_central_titulo:
            print(f"     Central: {cluster.artigo_central_titulo[:80]}...")

    print("\n" + "=" * 70)
