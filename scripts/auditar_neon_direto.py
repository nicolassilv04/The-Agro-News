"""Auditoria somente leitura do schema PostgreSQL de produção."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import psycopg
from psycopg import sql

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from coleta.config import require_production_read_url


def fetch_one(cursor):
    row = cursor.fetchone()
    if row is None:
        raise RuntimeError("A consulta de auditoria não retornou linha.")
    return row


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--confirm-production-read", action="store_true")
    args = parser.parse_args(argv)
    if not args.confirm_production_read:
        print("ERRO: use --confirm-production-read para autorizar a consulta.")
        return 2
    try:
        url = require_production_read_url()
    except (RuntimeError, ValueError) as exc:
        print(f"ERRO: {exc}")
        return 2

    with psycopg.connect(url, options="-c default_transaction_read_only=on") as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT current_database(), version();")
            database, version = fetch_one(cur)
            print("=== INFORMAÇÕES BÁSICAS DO POSTGRESQL ===")
            print(f"Database: {database}")
            print(f"Version: {version}\n")

            cur.execute(
                """
                SELECT schema_name
                FROM information_schema.schemata
                WHERE schema_name NOT IN ('information_schema', 'pg_catalog', 'pg_toast')
                ORDER BY schema_name;
                """
            )
            schemas = [row[0] for row in cur.fetchall()]
            print("Schemas:", schemas)

            cur.execute(
                """
                SELECT table_schema, table_name, table_type
                FROM information_schema.tables
                WHERE table_schema NOT IN ('information_schema', 'pg_catalog', 'pg_toast')
                ORDER BY table_schema, table_name;
                """
            )
            print("\n=== TABELAS EXISTENTES ===")
            for schema_name, table_name, table_type in cur.fetchall():
                cur.execute(
                    sql.SQL("SELECT count(*) FROM {}.{}").format(
                        sql.Identifier(schema_name),
                        sql.Identifier(table_name),
                    )
                )
                print(
                    f"- {schema_name}.{table_name} ({table_type}): "
                    f"{fetch_one(cur)[0]} registros"
                )

            cur.execute(
                """
                SELECT column_name, data_type, is_nullable, column_default
                FROM information_schema.columns
                WHERE table_schema = 'public' AND table_name = 'artigos'
                ORDER BY ordinal_position;
                """
            )
            columns = cur.fetchall()
            print("\n=== ESTRUTURA DA TABELA 'artigos' ===")
            for name, data_type, nullable, default in columns:
                print(f"  * {name}: {data_type} (Nullable: {nullable}, Default: {default})")

            cur.execute(
                """
                SELECT conname, pg_get_constraintdef(oid)
                FROM pg_constraint
                WHERE conrelid = 'public.artigos'::regclass
                ORDER BY contype, conname;
                """
            )
            print("\nConstraints:", cur.fetchall())

            cur.execute(
                """
                SELECT indexname, indexdef
                FROM pg_indexes
                WHERE schemaname = 'public' AND tablename = 'artigos'
                ORDER BY indexname;
                """
            )
            print("\nIndexes:")
            for name, definition in cur.fetchall():
                print(f"  - {name}: {definition}")

            cur.execute("SELECT count(*), min(id), max(id), count(DISTINCT url) FROM public.artigos;")
            total, min_id, max_id, distinct_urls = fetch_one(cur)
            print(f"\nTotal artigos: {total}; IDs: {min_id}–{max_id}; URLs distintas: {distinct_urls}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
