"""Consulta somente leitura da coluna ID e das sequências PostgreSQL."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import psycopg

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from coleta.config import require_production_read_url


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
            cur.execute(
                """
                SELECT column_name, column_default, is_identity, identity_generation
                FROM information_schema.columns
                WHERE table_name = 'artigos' AND column_name = 'id';
                """
            )
            print("ID column info:", cur.fetchall())
            cur.execute(
                """
                SELECT c.relname, pg_get_serial_sequence('artigos', 'id')
                FROM pg_class c
                WHERE c.relname = 'artigos';
                """
            )
            print("Sequence:", cur.fetchall())
            cur.execute("SELECT sequence_name FROM information_schema.sequences;")
            print("All sequences in DB:", cur.fetchall())
    return 0


if __name__ == "__main__":
    sys.exit(main())
