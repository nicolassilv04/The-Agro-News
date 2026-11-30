"""Exporta uma edição aprovada do SQLite para as coleções estáticas do Astro."""

from __future__ import annotations

import html
import json
import re
import unicodedata
from datetime import date, datetime
from pathlib import Path
from typing import Any

from coleta.db import DatabaseManager

ROOT = Path(__file__).resolve().parents[1]
NEWS_DIR = ROOT / "src" / "content" / "news"
EDITIONS_DIR = ROOT / "src" / "content" / "editions"
MESES_PT = (
    "janeiro", "fevereiro", "março", "abril", "maio", "junho",
    "julho", "agosto", "setembro", "outubro", "novembro", "dezembro",
)
CATEGORIAS_SITE = {
    "agricultura", "clima", "internacional", "mercado", "pecuaria",
    "politica", "sustentabilidade", "tecnologia",
}
CATEGORIAS_ORIGEM = {
    "brasil": "agricultura",
    "business": "mercado",
    "international": "internacional",
    "geral": "agricultura",
}


def _slugify(texto: str) -> str:
    normalizado = unicodedata.normalize("NFKD", texto)
    sem_acentos = "".join(c for c in normalizado if not unicodedata.combining(c))
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", sem_acentos.lower()).strip("-")
    return slug[:72].rstrip("-") or "noticia"


def _gravar_json_atomico(caminho: Path, conteudo: dict[str, Any]) -> None:
    def sem_nulos(valor: Any) -> Any:
        if isinstance(valor, dict):
            return {chave: sem_nulos(item) for chave, item in valor.items() if item is not None}
        if isinstance(valor, list):
            return [sem_nulos(item) for item in valor]
        return valor

    caminho.parent.mkdir(parents=True, exist_ok=True)
    temporario = caminho.with_suffix(caminho.suffix + ".tmp")
    temporario.write_text(
        json.dumps(sem_nulos(conteudo), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    temporario.replace(caminho)


def exportar_edicao_aprovada(
    data_edicao: str,
    db: DatabaseManager | None = None,
) -> tuple[Path, Path]:
    """Gera JSONs de notícias e edição; recusa rascunhos não aprovados."""
    db = db or DatabaseManager()
    edicao = db.obter_edicao_por_data(data_edicao)
    if not edicao:
        raise ValueError(f"Nenhuma edição encontrada para {data_edicao}.")
    if edicao["status"] != "aprovada":
        raise ValueError("A edição precisa estar aprovada antes da exportação.")

    dados = edicao["conteudo_json"]
    topicos = dados.get("topicos")
    if not isinstance(topicos, list) or not topicos:
        raise ValueError("A edição aprovada não contém tópicos para publicar.")

    data_obj = date.fromisoformat(data_edicao)
    edition_id = f"edition-{data_edicao}"
    edition_slug = f"edicao-{data_edicao}"
    news_ids: list[str] = []
    now = datetime.now().astimezone().isoformat()

    for posicao, topico in enumerate(topicos, start=1):
        if not isinstance(topico, dict):
            raise ValueError(f"Tópico {posicao} possui formato inválido.")

        titulo = str(topico.get("titulo", "")).strip()
        resumo = str(topico.get("resumao", "")).strip()
        aconteceu = str(topico.get("o_que_aconteceu", "")).strip()
        if not titulo or not resumo or not aconteceu:
            raise ValueError(f"Tópico {posicao} precisa de título, resumo e texto.")

        news_id = f"tan-{data_obj:%Y%m%d}-{posicao:02d}"
        news_ids.append(news_id)
        slug = f"{_slugify(titulo)}-{data_obj:%Y%m%d}-{posicao:02d}"

        blocos = [aconteceu]
        for campo in ("o_que_muda_pra_voce", "e_agora", "fechamento"):
            texto = str(topico.get(campo) or "").strip()
            if texto:
                blocos.append(texto)
        corpo_html = "".join(f"<p>{html.escape(bloco)}</p>" for bloco in blocos)

        sentimento = str(topico.get("sentimento", "NEUTRO")).upper()
        sentimento_nlp = {
            "POSITIVO": "positive",
            "NEGATIVO": "negative",
            "NEUTRO": "neutral",
        }.get(sentimento, "neutral")
        categoria = str(topico.get("categoria") or "mercado").lower()
        categoria = CATEGORIAS_ORIGEM.get(categoria, categoria)
        if categoria not in CATEGORIAS_SITE:
            categoria = "mercado"

        noticia = {
            "id": news_id,
            "slug": slug,
            "title": titulo,
            "subtitle": topico.get("macro_tema"),
            "summary": resumo,
            "content": corpo_html,
            "category": categoria,
            "published_at": topico.get("published_at") or f"{data_edicao}T06:00:00-03:00",
            "updated_at": now,
            "edition_id": edition_id,
            "is_featured": posicao == 1,
            "heroImage": topico.get("heroImage"),
            "heroAlt": topico.get("heroAlt") or titulo,
            "source": topico.get("source"),
            "sources_count": topico.get("sources_count"),
            "sources_list": topico.get("sources_list", []),
            "tags": topico.get("tags") or [str(topico.get("categoria") or "agronegócio")],
            "entities": topico.get("entities"),
            "regions": topico.get("regions"),
            "nlp": {
                "sentiment": sentimento_nlp,
                "cluster_id": topico.get("cluster_id"),
                "topics": [str(topico.get("categoria") or "agronegócio")],
                "key_points": [resumo],
                "tan_summary": resumo,
            },
            "related_news": [],
        }
        _gravar_json_atomico(NEWS_DIR / f"{news_id}.json", noticia)

    data_formatada = (
        f"{data_obj.day} de {MESES_PT[data_obj.month - 1]} de {data_obj.year}"
    )
    arquivo_edicao = EDITIONS_DIR / f"{edition_id}.json"
    dados_edicao = {
        "id": edition_id,
        "slug": edition_slug,
        "date": data_edicao,
        "formatted_date": data_formatada,
        "title": str(dados.get("titulo") or edicao.get("titulo") or f"The Agro News — {data_formatada}"),
        "summary": str(dados.get("resumo") or edicao.get("resumo") or ""),
        "featured_news": news_ids[0],
        "news": news_ids,
    }
    _gravar_json_atomico(arquivo_edicao, dados_edicao)
    return arquivo_edicao, NEWS_DIR / f"{news_ids[0]}.json"
