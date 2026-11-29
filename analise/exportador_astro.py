"""
exportador_astro.py — Camada de Exportação e Sincronização: SQLite -> Portal Astro (SSG).

Responsável por:
  1. Consultar edições aprovadas pela curadoria editorial no banco de dados SQLite.
  2. Mapear macrotemas e metadados do pipeline ML para as categorias e schemas Zod do Astro:
     - Categories: agricultura, clima, internacional, mercado, pecuaria, politica, sustentabilidade, tecnologia.
     - News: src/content/news/
     - Editions: src/content/editions/
  3. Validar estritamente o schema antes de gravar os arquivos JSON.
  4. Garantir idempotência e proteção contra duplicações e contra sobrescrita dos dados de demo.
"""

from __future__ import annotations

import json
import logging
import re
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

logger = logging.getLogger("analise.exportador_astro")

# Diretórios padrão do portal Astro
RAIZ_PROJETO = Path(__file__).resolve().parents[1]
ASTRO_CONTENT_DIR = RAIZ_PROJETO / "src" / "content"
ASTRO_NEWS_DIR = ASTRO_CONTENT_DIR / "news"
ASTRO_EDITIONS_DIR = ASTRO_CONTENT_DIR / "editions"
ASTRO_CATEGORIES_DIR = ASTRO_CONTENT_DIR / "categories"

# Mapeamento oficial dos 5 macrotemas para as 8 categorias do Astro
CATEGORIAS_VALIDAS: Set[str] = {
    "agricultura",
    "clima",
    "internacional",
    "mercado",
    "pecuaria",
    "politica",
    "sustentabilidade",
    "tecnologia",
}

MAPEAMENTO_MACRO_TEMA: Dict[str, str] = {
    "Mercado e Cotações": "mercado",
    "mercado e cotacoes": "mercado",
    "mercado": "mercado",
    "Clima e Safra": "clima",
    "clima e safra": "clima",
    "clima": "clima",
    "Políticas e Financiamento": "politica",
    "politicas e financiamento": "politica",
    "politica": "politica",
    "Pecuária": "pecuaria",
    "pecuaria": "pecuaria",
    "Insumos e Tecnologia": "tecnologia",
    "insumos e tecnologia": "tecnologia",
    "tecnologia": "tecnologia",
    "brasil": "agricultura",
    "geral": "agricultura",
    "agricultura": "agricultura",
    "sustentabilidade": "sustentabilidade",
    "internacional": "internacional",
    "business": "mercado",
}

MESES_PT_BR = [
    "",
    "janeiro",
    "fevereiro",
    "março",
    "abril",
    "maio",
    "junho",
    "julho",
    "agosto",
    "setembro",
    "outubro",
    "novembro",
    "dezembro",
]


def normalizar_slug(texto: str) -> str:
    """Gera um slug amigável em kebab-case a partir de um título."""
    texto = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode("utf-8")
    texto = re.sub(r"[^\w\s-]", "", texto).strip().lower()
    slug = re.sub(r"[-\s]+", "-", texto)
    return slug[:70].strip("-")


def normalizar_categoria(categoria_raw: Optional[str]) -> str:
    """Mapeia com segurança qualquer categoria para as 8 categorias oficiais do Astro."""
    if not categoria_raw:
        return "agricultura"
    # Normalizar removendo acentos e espaços extras
    s = unicodedata.normalize("NFKD", categoria_raw).encode("ascii", "ignore").decode("utf-8").strip().lower()
    if "mercado" in s or "cotac" in s or "preco" in s:
        return "mercado"
    if "clima" in s or "safra" in s or "chuva" in s:
        return "clima"
    if "politic" in s or "financ" in s or "governo" in s or "credito" in s:
        return "politica"
    if "pecuar" in s or "boi" in s or "carne" in s or "gado" in s:
        return "pecuaria"
    if "insumo" in s or "tecnolog" in s or "agtech" in s:
        return "tecnologia"
    if "sustentab" in s or "ambiental" in s or "esg" in s:
        return "sustentabilidade"
    if "internac" in s or "global" in s:
        return "internacional"
    if "agricul" in s or "lavoura" in s or "brasil" in s or "geral" in s:
        return "agricultura"
    return "agricultura"


def formatar_data_extenso(data_iso: str) -> str:
    """Formata '2026-11-26' para '26 de novembro de 2026'."""
    try:
        dt = datetime.strptime(data_iso[:10], "%Y-%m-%d")
        mes_nome = MESES_PT_BR[dt.month]
        return f"{dt.day:02d} de {mes_nome} de {dt.year}"
    except Exception:
        return data_iso


def normalizar_sentimento_astro(sentimento_raw: Optional[str]) -> Optional[str]:
    """Mapeia 'POSITIVO'/'NEGATIVO'/'NEUTRO' para 'positive'/'negative'/'neutral' exigido pelo schema Zod."""
    if not sentimento_raw:
        return None
    s = sentimento_raw.strip().upper()
    if s == "POSITIVO":
        return "positive"
    if s == "NEGATIVO":
        return "negative"
    if s == "NEUTRO":
        return "neutral"
    return "neutral"


class ValidadorSchemaAstro:
    """Valida em Python as regras definidas no src/content/config.ts antes da escrita em disco."""

    @staticmethod
    def validar_news(dados: Dict[str, Any]) -> None:
        campos_obrigatorios = [
            "id",
            "slug",
            "title",
            "summary",
            "content",
            "category",
            "published_at",
            "edition_id",
        ]
        for c in campos_obrigatorios:
            if not dados.get(c):
                raise ValueError(f"Campo obrigatório ausente ou vazio na notícia: '{c}'")

        if dados["category"] not in CATEGORIAS_VALIDAS:
            raise ValueError(
                f"Categoria inválida '{dados['category']}'. Deve ser uma de: {sorted(CATEGORIAS_VALIDAS)}"
            )

        if "nlp" in dados:
            nlp = dados["nlp"]
            if not isinstance(nlp, dict):
                raise ValueError("O campo 'nlp' da notícia deve ser um objeto.")
            if "sentiment" in nlp and nlp["sentiment"] not in {
                "positive",
                "negative",
                "neutral",
            }:
                raise ValueError(
                    f"Sentimento inválido no NLP: '{nlp['sentiment']}'"
                )

    @staticmethod
    def validar_edition(dados: Dict[str, Any]) -> None:
        campos_obrigatorios = [
            "id",
            "slug",
            "date",
            "formatted_date",
            "title",
            "summary",
            "featured_news",
            "news",
        ]
        for c in campos_obrigatorios:
            if not dados.get(c):
                raise ValueError(f"Campo obrigatório ausente ou vazio na edição: '{c}'")

        if not isinstance(dados["news"], list) or len(dados["news"]) == 0:
            raise ValueError("O campo 'news' da edição deve ser uma lista não-vazia de IDs de notícias.")


class ExportadorAstro:
    """
    Controlador de exportação das edições aprovadas do SQLite para o portal Astro.
    """

    def __init__(
        self,
        news_dir: Optional[Path] = None,
        editions_dir: Optional[Path] = None,
    ):
        self.news_dir = news_dir or ASTRO_NEWS_DIR
        self.editions_dir = editions_dir or ASTRO_EDITIONS_DIR
        self.news_dir.mkdir(parents=True, exist_ok=True)
        self.editions_dir.mkdir(parents=True, exist_ok=True)

    def exportar_edicao(
        self,
        edicao_registro: Dict[str, Any],
        forcar_status: bool = False,
    ) -> Dict[str, Any]:
        """
        Exporta uma edição aprovada para os arquivos JSON correspondentes do Astro.

        Args:
            edicao_registro: Dict com dados da tabela `edicoes` (ou dados montados do banco).
            forcar_status: Se True, permite exportar mesmo se o status não for estritamente aprovado
                           (útil para testes e preview controlado).

        Returns:
            Dict com o resumo da exportação (arquivos criados/atualizados, IDs das notícias).
        """
        status = edicao_registro.get("status", "")
        status_aprovados = {"aprovado", "aprovado_curador", "aprovado_enviado"}

        if not forcar_status and status not in status_aprovados:
            raise PermissionError(
                f"Bloqueio Editorial: A edição {edicao_registro.get('data_edicao')} está com status '{status}'. "
                "Apenas edições aprovadas pelo curador podem ser exportadas para o portal público."
            )

        data_edicao = str(edicao_registro.get("data_edicao", "")).strip()[:10]
        if not data_edicao:
            raise ValueError("Data da edição inválida ou não especificada.")

        # Carregar conteúdo JSON
        conteudo_json = edicao_registro.get("conteudo_json")
        if isinstance(conteudo_json, str):
            try:
                conteudo = json.loads(conteudo_json)
            except Exception as exc:
                raise ValueError(f"JSON de conteúdo corrompido na edição {data_edicao}: {exc}") from exc
        elif isinstance(conteudo_json, dict):
            conteudo = conteudo_json
        else:
            conteudo = {}

        topicos = conteudo.get("topicos")
        if not isinstance(topicos, list) or len(topicos) == 0:
            # Reconstrução resiliente a partir da tabela edicao_diaria e artigos
            from coleta.db import DatabaseManager
            db_mgr = DatabaseManager()
            stories_db = db_mgr.obter_edicao_diaria(data_edicao)
            if stories_db:
                topicos = []
                for st in stories_db:
                    art_id = st.get("artigo_central_id")
                    art_info = {}
                    if art_id:
                        with db_mgr.get_connection() as conn:
                            row = conn.execute("SELECT * FROM artigos WHERE id = ?", (art_id,)).fetchone()
                            if row:
                                art_info = dict(row)
                    topicos.append({
                        "cluster_id": st.get("cluster_id"),
                        "titulo": art_info.get("titulo") or f"Destaque Agrícola — {st.get('macro_tema', 'Geral')}",
                        "resumao": art_info.get("lead") or art_info.get("titulo") or "Notícia apurada pelo pipeline TAN.",
                        "o_que_aconteceu": art_info.get("lead") or (art_info.get("corpo_texto") or "")[:250],
                        "o_que_muda_pra_voce": art_info.get("texto_final") or "Acompanhe as oscilações de mercado para calibrar contratos.",
                        "e_agora": "Consulte sua cooperativa ou assistência técnica de confiança.",
                        "fechamento": "No agronegócio, antecipar informação protege a margem.",
                        "categoria": st.get("macro_tema", "Mercado e Cotações"),
                        "sentimento": art_info.get("sentimento") or "NEUTRO",
                        "intensidade_sentimento": art_info.get("intensidade_sentimento") or 70,
                        "score": st.get("score", 10.0),
                        "portais": [art_info.get("portal_nome")] if art_info.get("portal_nome") else [],
                        "polymarket": {
                            "pergunta": art_info.get("polymarket_pergunta") or f"A tendência de {st.get('macro_tema')} continuará nos próximos 7 dias?",
                            "prob_sim": art_info.get("polymarket_prob_sim") or 50,
                            "prob_nao": art_info.get("polymarket_prob_nao") or 50,
                            "gatilho_resolucao": art_info.get("polymarket_gatilho") or "Fechamento oficial de mercado da próxima sexta-feira.",
                        },
                    })

        if not isinstance(topicos, list) or len(topicos) == 0:
            raise ValueError(f"A edição {data_edicao} não possui tópicos/stories válidos para exportação.")

        edition_id = f"edition-{data_edicao}"
        edition_slug = f"edicao-{data_edicao}"
        formatted_date = formatar_data_extenso(data_edicao)
        edition_title = edicao_registro.get("titulo") or f"The Agro News — Edição de {formatted_date}"
        edition_summary = edicao_registro.get("resumo") or conteudo.get("resumo") or "As 5 principais notícias do agronegócio."

        noticias_exportadas_ids: List[str] = []
        arquivos_gerados: List[str] = []

        # Exportar cada um dos tópicos como notícia individual
        for idx, topico in enumerate(topicos, start=1):
            news_id = f"real-news-{data_edicao}-{idx}"
            raw_title = topico.get("titulo") or f"Destaque #{idx} — {data_edicao}"
            slug_base = normalizar_slug(raw_title)
            news_slug = f"{data_edicao}-{idx}-{slug_base}" if slug_base else f"{data_edicao}-{idx}"

            categoria = normalizar_categoria(topico.get("categoria"))
            sentimento_astro = normalizar_sentimento_astro(topico.get("sentimento"))
            intensidade = float(topico.get("intensidade_sentimento") or 70.0)

            # Conteúdo formatado em HTML para o portal Astro
            resumao = topico.get("resumao") or ""
            o_que_aconteceu = topico.get("o_que_aconteceu") or ""
            o_que_muda = topico.get("o_que_muda_pra_voce") or ""
            e_agora = topico.get("e_agora") or ""
            fechamento = topico.get("fechamento") or ""

            html_blocos = [
                f'<p class="article-lead" style="font-size: 1.12rem; font-weight: 500; line-height: 1.65; color: #1e293b; margin-bottom: 1.25rem;">{resumao}</p>',
                f'<h3 style="font-size: 1.2rem; font-weight: 700; margin-top: 1.5rem; margin-bottom: 0.5rem; color: #0f172a;">O que aconteceu</h3>',
                f'<p style="font-size: 1.05rem; line-height: 1.75; color: #334155; margin-bottom: 1.15rem;">{o_que_aconteceu}</p>',
                f'<h3 style="font-size: 1.2rem; font-weight: 700; margin-top: 1.5rem; margin-bottom: 0.5rem; color: #0f172a;">O que isso muda pra você</h3>',
                f'<p style="font-size: 1.05rem; line-height: 1.75; color: #334155; margin-bottom: 1.15rem;">{o_que_muda}</p>',
            ]
            if e_agora:
                html_blocos.extend([
                    f'<h3 style="font-size: 1.2rem; font-weight: 700; margin-top: 1.5rem; margin-bottom: 0.5rem; color: #0f172a;">E agora?</h3>',
                    f'<p style="font-size: 1.05rem; line-height: 1.75; color: #334155; margin-bottom: 1.15rem;">{e_agora}</p>',
                ])
            if fechamento:
                html_blocos.append(
                    f'<p style="font-size: 1.05rem; font-style: italic; line-height: 1.75; color: #475569; margin-top: 1.5rem; padding-top: 1rem; border-top: 1px solid #e2e8f0;">{fechamento}</p>'
                )

            corpo_html = "\n\n".join(html_blocos)

            # Polymarket
            poly = topico.get("polymarket") or {}
            key_points = [resumao]
            if o_que_aconteceu:
                key_points.append(o_que_aconteceu)
            if poly.get("pergunta"):
                key_points.append(f"Previsão de Mercado: {poly.get('pergunta')} (SIM: {poly.get('prob_sim')}%)")

            published_iso = f"{data_edicao}T06:00:00-03:00"

            nlp_obj: Dict[str, Any] = {
                "importance_score": round(float(topico.get("score", 10.0)), 1),
                "cluster_id": str(topico.get("cluster_id", f"cluster-{data_edicao}-{idx}")),
                "topics": [categoria, "agronegócio"],
                "key_points": key_points,
                "tan_summary": resumao,
            }
            if sentimento_astro is not None:
                nlp_obj["sentiment"] = sentimento_astro

            news_obj: Dict[str, Any] = {
                "id": news_id,
                "slug": news_slug,
                "title": raw_title,
                "subtitle": f"Apuração consolidada e curada pelo pipeline The Agro News",
                "summary": resumao or raw_title,
                "content": corpo_html,
                "category": categoria,
                "published_at": published_iso,
                "updated_at": published_iso,
                "edition_id": edition_id,
                "is_featured": (idx == 1),
                "heroImage": "https://images.unsplash.com/photo-1592982537447-7440770cbfc9?auto=format&fit=crop&w=1200&q=85",
                "heroAlt": raw_title,
                "source": {
                    "name": "The Agro News Engine",
                    "url": "https://theagronews.com.br",
                    "accessedAt": published_iso,
                },
                "sources_count": len(topico.get("portais", [])) or 1,
                "tags": [categoria, "agronegócio", "inteligência"],
                "nlp": nlp_obj,
            }

            # Validação Zod estrita
            ValidadorSchemaAstro.validar_news(news_obj)

            # Gravar arquivo da notícia
            news_file = self.news_dir / f"{news_id}.json"
            self._gravar_json_atomico(news_file, news_obj)
            noticias_exportadas_ids.append(news_id)
            arquivos_gerados.append(str(news_file))

        # Objeto da Edição
        featured_id = noticias_exportadas_ids[0] if noticias_exportadas_ids else ""
        edition_obj: Dict[str, Any] = {
            "id": edition_id,
            "slug": edition_slug,
            "date": data_edicao,
            "formatted_date": formatted_date,
            "title": edition_title,
            "summary": edition_summary,
            "featured_news": featured_id,
            "news": noticias_exportadas_ids,
        }

        # Validação da Edição
        ValidadorSchemaAstro.validar_edition(edition_obj)

        edition_file = self.editions_dir / f"{edition_id}.json"
        self._gravar_json_atomico(edition_file, edition_obj)
        arquivos_gerados.append(str(edition_file))

        logger.info(
            "Edição %s exportada com sucesso para o portal Astro (%d notícias).",
            data_edicao,
            len(noticias_exportadas_ids),
        )

        return {
            "status": "SUCESSO",
            "data_edicao": data_edicao,
            "edition_id": edition_id,
            "noticias_exportadas": noticias_exportadas_ids,
            "arquivos_gerados": arquivos_gerados,
        }

    def _gravar_json_atomico(self, caminho: Path, dados: Dict[str, Any]) -> None:
        """Grava JSON de forma atômica com arquivo temporário para evitar leituras corrompidas."""
        temp_file = caminho.with_suffix(".json.tmp")
        temp_file.write_text(
            json.dumps(dados, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        temp_file.replace(caminho)
