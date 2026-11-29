"""Audita schema e contagens do SQLite local em modo somente leitura."""

from __future__ import annotations

import argparse
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SQLITE_PATH = ROOT / "data" / "tan_news.db"


def quote_identifier(value: str) -> str:
    return '"' + value.replace('"', '""') + '"'


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=SQLITE_PATH)
    args = parser.parse_args(argv)
    if not args.db.is_file():
        print(f"ERRO: banco SQLite não encontrado: {args.db}")
        return 2

    uri = f"file:{args.db.resolve().as_posix()}?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as conn:
        cur = conn.cursor()
        cur.execute("SELECT name FROM sqlite_master WHERE type='table';")
        tables = [row[0] for row in cur.fetchall() if not row[0].startswith("sqlite_")]

        print("=== TABELAS NO SQLITE LOCAL ===")
        for table in tables:
            cur.execute(f"SELECT count(*) FROM {quote_identifier(table)}")
            print(f"- {table}: {cur.fetchone()[0]} registros")

        print("\n=== ESTRUTURA DA TABELA 'artigos' NO SQLITE ===")
        cur.execute("PRAGMA table_info(artigos);")
        for column in cur.fetchall():
            print(
                f"  * {column[1]}: {column[2]} "
                f"(NotNull: {column[3]}, Default: {column[4]}, PK: {column[5]})"
            )

        print("\n=== ÍNDICES DA TABELA 'artigos' NO SQLITE ===")
        cur.execute("PRAGMA index_list(artigos);")
        for index in cur.fetchall():
            print(f"  - {index[1]} (Unique: {index[2]})")

        for table in tables:
            if table == "artigos":
                continue
            print(f"\n=== ESTRUTURA DA TABELA '{table}' NO SQLITE ===")
            cur.execute(f"PRAGMA table_info({quote_identifier(table)});")
            for column in cur.fetchall():
                print(
                    f"  * {column[1]}: {column[2]} "
                    f"(NotNull: {column[3]}, Default: {column[4]}, PK: {column[5]})"
                )
    return 0


if __name__ == "__main__":
    sys.exit(main())
