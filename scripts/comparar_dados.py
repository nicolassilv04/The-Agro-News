"""Compara artigos SQLite e PostgreSQL sem modificar nenhum dos bancos."""

from __future__ import annotations

import argparse
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

import psycopg

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from coleta.config import require_production_read_url

SQLITE_PATH = ROOT / "data" / "tan_news.db"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sqlite", type=Path, default=SQLITE_PATH)
    parser.add_argument("--confirm-production-read", action="store_true")
    args = parser.parse_args(argv)
    if not args.confirm_production_read:
        print("ERRO: use --confirm-production-read para autorizar a consulta.")
        return 2
    if not args.sqlite.is_file():
        print(f"ERRO: SQLite não encontrado: {args.sqlite}")
        return 2
    try:
        url = require_production_read_url()
    except (RuntimeError, ValueError) as exc:
        print(f"ERRO: {exc}")
        return 2

    sqlite_uri = f"file:{args.sqlite.resolve().as_posix()}?mode=ro"
    with closing(sqlite3.connect(sqlite_uri, uri=True)) as sqlite_conn:
        sqlite_rows = sqlite_conn.execute(
            "SELECT id, url, portal_nome, titulo, publicado_em FROM artigos"
        ).fetchall()
    sqlite_by_url = {
        row[1]: {"id": row[0], "portal": row[2], "titulo": row[3], "pub": row[4]}
        for row in sqlite_rows
    }
    sqlite_id_map = {row[0]: row[1] for row in sqlite_rows}

    with psycopg.connect(url, options="-c default_transaction_read_only=on") as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id, url, portal_nome, titulo, publicado_em FROM public.artigos"
            )
            neon_rows = cur.fetchall()
    neon_by_url = {
        row[1]: {"id": row[0], "portal": row[2], "titulo": row[3], "pub": row[4]}
        for row in neon_rows
    }
    neon_id_map = {row[0]: row[1] for row in neon_rows}

    print(f"Total SQLite: {len(sqlite_by_url)}")
    print(f"Total PostgreSQL: {len(neon_by_url)}")
    urls_sqlite = set(sqlite_by_url)
    urls_neon = set(neon_by_url)
    print(f"Artigos presentes em ambos (por URL): {len(urls_sqlite & urls_neon)}")
    print(f"Artigos apenas no PostgreSQL: {len(urls_neon - urls_sqlite)}")
    print(f"Artigos apenas no SQLite: {len(urls_sqlite - urls_neon)}")

    collisions = [
        (article_id, neon_url, sqlite_id_map[article_id])
        for article_id, neon_url in neon_id_map.items()
        if article_id in sqlite_id_map and neon_url != sqlite_id_map[article_id]
    ]
    print(f"IDs coincidentes com URLs diferentes: {len(collisions)}")
    for article_id, neon_url, sqlite_url in collisions[:3]:
        print(f"  ID {article_id}: PostgreSQL={neon_url[:40]}... vs SQLite={sqlite_url[:40]}...")

    print(f"PostgreSQL ID range: {min(neon_id_map, default=None)} a {max(neon_id_map, default=None)}")
    print(f"SQLite ID range: {min(sqlite_id_map, default=None)} a {max(sqlite_id_map, default=None)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
