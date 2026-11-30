"""Cria uma edição curável a partir dos JSONs de exemplo do site."""

from __future__ import annotations

import json
import re
from datetime import datetime
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

from analise.email_template import renderizar_newsletter_completa_html
from coleta.db import DatabaseManager

ROOT = Path(__file__).resolve().parents[1]
NEWS_DIR = ROOT / "src" / "content" / "news"
EDITIONS_DIR = ROOT / "src" / "content" / "editions"


class _TextoHTML(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.partes: list[str] = []

    def handle_data(self, data: str) -> None:
        texto = data.strip()
        if texto:
            self.partes.append(texto)


def _texto_plano(conteudo: str) -> str:
    parser = _TextoHTML()
    parser.feed(conteudo)
    return " ".join(parser.partes)


def _carregar_noticias_exemplo() -> list[dict[str, Any]]:
    edicoes = sorted(
        EDITIONS_DIR.glob("*.json"),
        key=lambda caminho: caminho.stem,
        reverse=True,
    )
    if not edicoes:
        raise FileNotFoundError(f"Nenhuma edição de exemplo encontrada em {EDITIONS_DIR}")

    edicao = json.loads(edicoes[0].read_text(encoding="utf-8"))
    ids = edicao.get("news", [])
    noticias: list[dict[str, Any]] = []
    for news_id in ids[:5]:
        if not isinstance(news_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]+", news_id):
            continue
        caminho = NEWS_DIR / f"{news_id}.json"
        if caminho.is_file():
            noticias.append(json.loads(caminho.read_text(encoding="utf-8")))

    if not noticias:
        raise ValueError(f"A edição de exemplo {edicoes[0].name} não referencia notícias válidas.")
    return noticias


def criar_edicao_demo(db: DatabaseManager | None = None) -> int:
    """Cria ou substitui a edição de hoje usando conteúdo local já versionado."""
    db = db or DatabaseManager()
    agora = datetime.now().astimezone()
    data_iso = agora.date().isoformat()
    data_formatada = agora.strftime("%d/%m/%Y")

    topicos = []
    for noticia in _carregar_noticias_exemplo():
        nlp = noticia.get("nlp") or {}
        sentimento = str(nlp.get("sentiment", "neutral")).upper()
        if sentimento not in {"POSITIVE", "NEGATIVE", "NEUTRAL"}:
            sentimento = "NEUTRAL"
        sentimento = {
            "POSITIVE": "POSITIVO",
            "NEGATIVE": "NEGATIVO",
            "NEUTRAL": "NEUTRO",
        }[sentimento]

        texto = _texto_plano(str(noticia.get("content", "")))
        topicos.append({
            "news_id": noticia["id"],
            "cluster_id": nlp.get("cluster_id") or f"demo-{noticia['id']}",
            "titulo": noticia.get("title", "Notícia sem título"),
            "resumao": noticia.get("summary", ""),
            "o_que_aconteceu": texto[:1600] or noticia.get("summary", ""),
            "o_que_muda_pra_voce": "Revise e complete o impacto editorial antes de publicar.",
            "e_agora": "",
            "fechamento": "",
            "categoria": noticia.get("category", "mercado"),
            "sentimento": sentimento,
            "intensidade_sentimento": 50,
            "justificativa_sentimento": "Demonstração local: revise esta classificação antes de publicar.",
            "polymarket": {"enabled": False},
            "published_at": noticia.get("published_at"),
            "source": noticia.get("source"),
            "sources_count": noticia.get("sources_count"),
            "sources_list": noticia.get("sources_list", []),
            "heroImage": noticia.get("heroImage"),
            "heroAlt": noticia.get("heroAlt"),
            "tags": noticia.get("tags", []),
            "entities": noticia.get("entities"),
            "regions": noticia.get("regions"),
        })

    edicao = {
        "data_edicao": data_formatada,
        "titulo": f"The Agro News — Edição de {data_formatada}",
        "resumo": "Edição de demonstração local. Revise os textos antes de publicar.",
        "topicos": topicos,
        "modo": "demo_local",
    }
    html_newsletter = renderizar_newsletter_completa_html(edicao)
    return db.salvar_edicao(
        data_edicao=data_iso,
        conteudo_json=edicao,
        status="aguardando_aprovacao_curador",
        titulo=edicao["titulo"],
        resumo=edicao["resumo"],
        html_newsletter=html_newsletter,
    )


def main() -> None:
    edicao_id = criar_edicao_demo()
    print(f"Edição local #{edicao_id} criada. Abra o painel para revisar e aprovar.")


if __name__ == "__main__":
    main()
