"""
Módulo de categorização temática e seleção greedy de clusters para a edição diária.
Implementa:
  - Classificação de clusters em 5 macro-temas agro
  - Algoritmo de seleção gulosa (Greedy) com limite de 2 por macro-tema
  - Produz exatamente 5 clusters para a edição diária
Sprint 4 — The Agro News.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import List, Dict, Optional, Tuple

from analise.scorer import ClusterRanking, rankear_clusters
from coleta.db import DatabaseManager

logger = logging.getLogger("analise.seletor")


# ---------------------------------------------------------------------------
# Constantes de macro-temas
# ---------------------------------------------------------------------------

MACRO_TEMAS = [
    "Mercado e Cotações",        # preço, bolsa, dólar, commodity, cotação, chicago, cbot
    "Clima e Safra",             # chuva, seca, geada, safra, colheita, plantio, estimativa
    "Políticas e Financiamento", # governo, lei, regulação, crédito, selic, plano safra, banco
    "Pecuária",                  # boi, suíno, frango, rebanho, frigorífico, carne, proteína
    "Insumos e Tecnologia",      # fertilizante, defensivo, tecnologia, agtech, sementes, maquinário
]

TEMAS_KEYWORDS: Dict[str, List[str]] = {
    "Mercado e Cotações": [
        "preço", "cotação", "bolsa", "dólar", "commodity", "chicago", "cbot", "cme",
        "exportação", "importação", "prêmio", "basis", "trading", "mercado", "alta", "queda",
        "soja", "milho", "café", "algodão", "açúcar", "trigo",
    ],
    "Clima e Safra": [
        "chuva", "seca", "estiagem", "geada", "safra", "colheita", "plantio", "estimativa",
        "produção", "clima", "meteorologia", "lavoura", "irrigação", "inmet", "embrapa",
        "conab", "área plantada", "produtividade", "quebra de safra",
    ],
    "Políticas e Financiamento": [
        "governo", "lei", "decreto", "regulação", "crédito", "selic", "plano safra",
        "banco", "financiamento", "mapa", "ministério", "política agrícola", "subsídio",
        "imposto", "tributação", "ibge", "secex", "embrapa regulação",
    ],
    "Pecuária": [
        "boi", "bovino", "suíno", "frango", "rebanho", "frigorífico", "carne",
        "proteína", "arroba", "@ gordo", "avicultura", "suinocultura", "bovinocultura",
        "aftosa", "gripe aviária", "embargo carne", "mapa pecuária",
    ],
    "Insumos e Tecnologia": [
        "fertilizante", "defensivo", "agrotóxico", "ureia", "map", "mop",
        "tecnologia", "agtech", "startup", "precisão", "drone", "satélite",
        "sementes", "maquinário", "colheitadeira", "trator", "diesel", "energia",
    ],
}


# ---------------------------------------------------------------------------
# Classificação de macro-tema
# ---------------------------------------------------------------------------

def classificar_macro_tema(cluster: ClusterRanking) -> str:
    """
    Classifica um cluster em um macro-tema baseado nas keywords.
    Estratégia: conta matches no título + lead do artigo central.
    Em caso de empate, usa o tema com maior contagem (prioridade pela ordem
    em MACRO_TEMAS). Fallback: "Mercado e Cotações" (tema mais genérico).
    """
    texto_analise = " ".join([
        (cluster.artigo_central_titulo or "").lower(),
        (cluster.artigo_central_lead or "").lower(),
        # Também testa os portais como metadado
        " ".join(cluster.portais).lower(),
    ])

    contagens: Dict[str, int] = {}
    for tema, keywords in TEMAS_KEYWORDS.items():
        contagens[tema] = sum(1 for kw in keywords if kw in texto_analise)

    max_count = max(contagens.values())
    if max_count == 0:
        return "Mercado e Cotações"  # Fallback

    # Pega o tema com maior contagem (prioridade pela ordem em MACRO_TEMAS)
    for tema in MACRO_TEMAS:
        if contagens[tema] == max_count:
            return tema

    return "Mercado e Cotações"


# ---------------------------------------------------------------------------
# Algoritmo Greedy de seleção
# ---------------------------------------------------------------------------

def selecionar_edicao_greedy(
    rankings: List[ClusterRanking],
    n_stories: int = 5,
    max_por_tema: int = 2,
) -> List[Tuple[ClusterRanking, str]]:
    """
    Seleciona exatamente n_stories clusters para a edição diária.

    Algoritmo Greedy:
    1. Percorre clusters em ordem decrescente de score
    2. Para cada cluster: classifica o macro-tema
    3. Adiciona se o tema ainda não atingiu max_por_tema
    4. Continua até ter n_stories ou esgotar todos os clusters

    Returns:
        Lista de (ClusterRanking, macro_tema) com exatamente n_stories items
        (ou menos se não houver clusters suficientes).
    """
    contagem_temas: Dict[str, int] = {tema: 0 for tema in MACRO_TEMAS}
    selecionados: List[Tuple[ClusterRanking, str]] = []

    for cluster in rankings:  # já ordenados por score desc
        if len(selecionados) >= n_stories:
            break

        tema = classificar_macro_tema(cluster)

        if contagem_temas[tema] < max_por_tema:
            selecionados.append((cluster, tema))
            contagem_temas[tema] += 1
            logger.info(
                "Selecionado: [%s] %s | Score: %.1f | Tema: %s (%d/%d)",
                cluster.cluster_id,
                (cluster.artigo_central_titulo or "")[:50],
                cluster.score,
                tema,
                contagem_temas[tema],
                max_por_tema,
            )
        else:
            logger.debug(
                "Rejeitado (tema cheio): [%s] Tema: %s já com %d/%d",
                cluster.cluster_id, tema, contagem_temas[tema], max_por_tema,
            )

    logger.info(
        "Seleção greedy concluída: %d/%d stories | Temas: %s",
        len(selecionados), n_stories,
        {t: c for t, c in contagem_temas.items() if c > 0},
    )

    return selecionados


# ---------------------------------------------------------------------------
# Persistência da edição diária
# ---------------------------------------------------------------------------

def salvar_edicao_diaria(
    selecionados: List[Tuple[ClusterRanking, str]],
    db: DatabaseManager,
    data_edicao: Optional[str] = None,
) -> None:
    """
    Salva os clusters selecionados na tabela edicao_diaria.
    Cria a tabela via DatabaseManager se necessário.

    Args:
        selecionados: Lista de (ClusterRanking, macro_tema) em ordem de posição.
        db: Instância do DatabaseManager conectado ao banco.
        data_edicao: Data no formato 'YYYY-MM-DD'. Padrão: data UTC de hoje.
    """
    if data_edicao is None:
        data_edicao = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    db.inicializar_tabela_edicao_diaria()

    stories = [
        {
            "posicao": posicao,
            "cluster_id": cluster.cluster_id,
            "artigo_central_id": cluster.artigo_central_id,
            "macro_tema": tema,
            "score": cluster.score,
        }
        for posicao, (cluster, tema) in enumerate(selecionados, start=1)
    ]

    db.salvar_edicao_diaria(data_edicao=data_edicao, stories=stories)

    logger.info(
        "Edição diária %s salva com %d stories.",
        data_edicao, len(stories),
    )


# ---------------------------------------------------------------------------
# Pipeline orquestrador
# ---------------------------------------------------------------------------

def gerar_edicao_diaria(
    db: Optional[DatabaseManager] = None,
    data_ref: Optional[str] = None,
) -> List[Tuple[ClusterRanking, str]]:
    """
    Pipeline completo: carrega artigos → ranka → greedy → persiste.

    Args:
        db: Instância do DatabaseManager. Se None, cria uma nova.
        data_ref: Data de referência no formato 'YYYY-MM-DD' para identificar
                  a edição. Padrão: data UTC atual.

    Returns:
        Lista final de (ClusterRanking, macro_tema) selecionados para a edição.
        Pode ter menos de 5 items se não houver clusters suficientes.
    """
    db = db or DatabaseManager()

    logger.info("Iniciando geração da edição diária (data_ref=%s)...", data_ref or "hoje")

    # 1. Carregar artigos das últimas 24h
    artigos = db.obter_artigos_ultimas_24h()
    if not artigos:
        logger.warning("Nenhum artigo encontrado nas últimas 24h. Edição vazia.")
        return []

    logger.info("Artigos carregados para ranking: %d", len(artigos))

    # 2. Rankear clusters
    rankings = rankear_clusters(artigos)
    if not rankings:
        logger.warning("Nenhum cluster gerado. Edição vazia.")
        return []

    logger.info("Clusters rankeados: %d", len(rankings))

    # 3. Seleção greedy
    selecionados = selecionar_edicao_greedy(rankings, n_stories=5, max_por_tema=2)

    # 4. Persistir
    if selecionados:
        salvar_edicao_diaria(selecionados, db=db, data_edicao=data_ref)
    else:
        logger.warning("Seleção greedy retornou 0 stories. Nada será persistido.")

    return selecionados
