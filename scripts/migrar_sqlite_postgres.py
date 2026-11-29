"""
Planejamento e execução controlada da migração SQLite -> PostgreSQL.

Por segurança, o modo padrão é --dry-run. O Neon nunca recebe alterações sem
--execute e --confirm-neon.
"""

from __future__ import annotations

import argparse
import os
import sqlite3
import sys
from contextlib import closing
from pathlib import Path
from urllib.parse import urldefrag, urlsplit, urlunsplit

import psycopg
BASE_DIR = Path(__file__).resolve().parents[1]
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from coleta.config import require_production_read_url


SQLITE_PATH = BASE_DIR / "data" / "tan_news.db"


def normalizar_url(url: str) -> str:
    """Normalização conservadora usada apenas para comparar duplicidades."""
    limpa = urldefrag((url or "").strip())[0].rstrip("/")
    partes = urlsplit(limpa)
    if partes.scheme and partes.netloc:
        esquema = partes.scheme.lower()
        host = partes.netloc.lower()
        return urlunsplit((esquema, host, partes.path or "/", partes.query, ""))
    return limpa


def carregar_sqlite(sqlite_path: Path) -> tuple[list[dict], list[dict], list[dict]]:
    sqlite_uri = f"file:{sqlite_path.resolve().as_posix()}?mode=ro"
    with closing(sqlite3.connect(sqlite_uri, uri=True)) as conn:
        conn.row_factory = sqlite3.Row
        artigos = [dict(row) for row in conn.execute("SELECT * FROM artigos").fetchall()]

        edicoes = []
        if conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='edicoes'"
        ).fetchone():
            edicoes = [dict(row) for row in conn.execute("SELECT * FROM edicoes").fetchall()]

        edicao_diaria = []
        if conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='edicao_diaria'"
        ).fetchone():
            edicao_diaria = [
                dict(row)
                for row in conn.execute("SELECT * FROM edicao_diaria").fetchall()
            ]
    return artigos, edicoes, edicao_diaria


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--sqlite", type=Path, default=SQLITE_PATH)
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--confirm-neon", action="store_true")
    parser.add_argument("--confirm-production-read", action="store_true")
    parser.add_argument("--confirm-production-write", action="store_true")
    args = parser.parse_args(argv)

    if not args.sqlite.exists():
        print(f"ERRO: SQLite não encontrado: {args.sqlite}")
        return 2
    if not args.confirm_production_read:
        print("ERRO: use --confirm-production-read para autorizar a consulta.")
        return 2
    try:
        neon_url = require_production_read_url()
    except (RuntimeError, ValueError) as exc:
        print(f"ERRO: {exc}")
        return 2
    if args.execute:
        if not (args.confirm_neon and args.confirm_production_write):
            print(
                "ERRO: --execute exige --confirm-neon e "
                "--confirm-production-write."
            )
            return 2
        if os.getenv("TAN_ALLOW_PRODUCTION_MIGRATION") != "CONFIRM_NEON_MIGRATION":
            print("ERRO: TAN_ALLOW_PRODUCTION_MIGRATION não contém a confirmação exigida.")
            return 2

    artigos, edicoes, edicao_diaria = carregar_sqlite(args.sqlite)

    neon_connection = (
        psycopg.connect(neon_url)
        if args.execute
        else psycopg.connect(
            neon_url, options="-c default_transaction_read_only=on"
        )
    )
    with neon_connection as neon:
        with neon.cursor() as cur:
            cur.execute("SELECT id, url FROM artigos")
            neon_urls = {normalizar_url(row[1]): row[0] for row in cur.fetchall()}

    novos = []
    existentes = []
    conflitos = []
    urls_sqlite_vistas: set[str] = set()
    for artigo in artigos:
        normalizada = normalizar_url(artigo["url"])
        if normalizada in neon_urls:
            existentes.append((artigo["id"], neon_urls[normalizada], artigo["url"]))
        elif normalizada in urls_sqlite_vistas:
            conflitos.append((artigo["id"], artigo["url"]))
        else:
            novos.append(artigo)
            urls_sqlite_vistas.add(normalizada)

    print("=== SIMULAÇÃO DE MIGRAÇÃO SQLITE -> NEON ===")
    print(f"Artigos SQLite: {len(artigos)}")
    print(f"Duplicidades já existentes no Neon: {len(existentes)}")
    print(f"Artigos novos candidatos: {len(novos)}")
    print(f"Duplicidades entre registros SQLite: {len(conflitos)}")
    print(f"Edições SQLite: {len(edicoes)}")
    print(f"Posições edicao_diaria SQLite: {len(edicao_diaria)}")

    if not args.execute:
        print("Nenhuma alteração realizada (modo de simulação).")
        return 0

    # IDs antigos permanecem somente no SQLite; os novos IDs são gerados pelo Neon.
    id_map: dict[int, int] = {
        antigo: novo_id for antigo, novo_id, _ in existentes
    }
    artigos_ignorados = [antigo for antigo, _, _ in existentes]

    campos = [
        "portal_nome", "url", "titulo", "lead", "corpo_texto", "publicado_em",
        "categoria", "idioma", "processado_status", "criado_em", "cluster_id",
        "sentimento", "intensidade_sentimento", "justificativa_sentimento",
        "embedding_json", "texto_final", "polymarket_pergunta",
        "polymarket_prob_sim", "polymarket_prob_nao", "polymarket_gatilho",
        "polymarket_prazo_dias", "macro_tema", "aprovado_curador",
        "ner_termos", "ner_categorias", "ner_tem_estrategico",
    ]

    try:
        with psycopg.connect(neon_url) as neon:
            with neon.cursor() as cur:
                for artigo in novos:
                    if not artigo.get("url"):
                        conflitos.append((artigo["id"], "<sem URL>"))
                        continue
                    valores = {campo: artigo.get(campo) for campo in campos}
                    cur.execute(
                        """
                        INSERT INTO artigos (
                            portal_nome, url, titulo, lead, corpo_texto, publicado_em,
                            categoria, idioma, processado_status, criado_em, cluster_id,
                            sentimento, intensidade_sentimento, justificativa_sentimento,
                            embedding_json, texto_final, polymarket_pergunta,
                            polymarket_prob_sim, polymarket_prob_nao, polymarket_gatilho,
                            polymarket_prazo_dias, macro_tema, aprovado_curador,
                            ner_termos, ner_categorias, ner_tem_estrategico
                        )
                        VALUES (
                            %(portal_nome)s, %(url)s, %(titulo)s, %(lead)s,
                            %(corpo_texto)s, %(publicado_em)s, %(categoria)s,
                            %(idioma)s, %(processado_status)s, %(criado_em)s,
                            %(cluster_id)s, %(sentimento)s, %(intensidade_sentimento)s,
                            %(justificativa_sentimento)s, %(embedding_json)s,
                            %(texto_final)s, %(polymarket_pergunta)s,
                            %(polymarket_prob_sim)s, %(polymarket_prob_nao)s,
                            %(polymarket_gatilho)s, %(polymarket_prazo_dias)s,
                            %(macro_tema)s, %(aprovado_curador)s, %(ner_termos)s,
                            %(ner_categorias)s, %(ner_tem_estrategico)s
                        )
                        ON CONFLICT (url) DO NOTHING
                        RETURNING id
                        """,
                        valores,
                    )
                    retornado = cur.fetchone()
                    if retornado:
                        id_map[int(artigo["id"])] = int(retornado[0])

                if edicoes:
                    cur.execute(
                        "SELECT column_name FROM information_schema.columns "
                        "WHERE table_name = 'edicoes'"
                    )
                    edicao_cols = {row[0] for row in cur.fetchall()}
                    for edicao in edicoes:
                        if "data_edicao" not in edicao_cols:
                            continue
                        cur.execute(
                            "SELECT 1 FROM edicoes WHERE data_edicao = %(data_edicao)s",
                            {"data_edicao": edicao.get("data_edicao")},
                        )
                        if cur.fetchone():
                            continue
                        cur.execute(
                            """
                            INSERT INTO edicoes (
                                data_edicao, status, titulo, resumo, conteudo_json,
                                html_newsletter, criado_em, atualizado_em
                            )
                            VALUES (
                                %(data_edicao)s, %(status)s, %(titulo)s, %(resumo)s,
                                %(conteudo_json)s, %(html_newsletter)s,
                                %(criado_em)s, %(atualizado_em)s
                            )
                            ON CONFLICT DO NOTHING
                            """,
                            edicao,
                        )

                if edicao_diaria:
                    for item in edicao_diaria:
                        antigo_central = item.get("artigo_central_id")
                        novo_central = id_map.get(int(antigo_central)) if antigo_central is not None else None
                        cur.execute(
                            """
                            INSERT INTO edicao_diaria (
                                data_edicao, posicao, cluster_id, artigo_central_id,
                                macro_tema, score, aprovado, criado_em
                            )
                            VALUES (
                                %(data_edicao)s, %(posicao)s, %(cluster_id)s,
                                %(artigo_central_id)s, %(macro_tema)s, %(score)s,
                                %(aprovado)s, %(criado_em)s
                            )
                            ON CONFLICT (data_edicao, posicao) DO NOTHING
                            """,
                            {
                                **item,
                                "artigo_central_id": novo_central,
                            },
                        )
    except Exception as exc:
        print(f"ERRO NA MIGRAÇÃO: {exc}")
        return 1

    print(f"Artigos transferidos: {len(id_map) - len(existentes)}")
    print(f"Artigos ignorados por URL existente: {len(artigos_ignorados)}")
    print(f"Mapeamentos de IDs criados: {len(id_map)}")
    print("Migração concluída dentro de uma transação.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
