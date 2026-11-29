"""Exercita INSERT PostgreSQL em banco de teste local descartável, com rollback."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from sqlalchemy import create_engine, text

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from coleta.config import resolve_database_target


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--confirm-test-db", action="store_true")
    args = parser.parse_args(argv)
    if not (args.apply and args.confirm_test_db):
        print("ERRO: use --apply --confirm-test-db para executar no banco de teste.")
        return 2
    if os.getenv("TAN_ENV") != "test":
        print("ERRO: este script só pode ser executado com TAN_ENV=test.")
        return 2

    try:
        target = resolve_database_target(database_url=os.getenv("TEST_DATABASE_URL"))
    except (RuntimeError, ValueError) as exc:
        print(f"ERRO: {exc}")
        return 2
    if target.backend != "postgresql":
        print("ERRO: TEST_DATABASE_URL não selecionou PostgreSQL.")
        return 2

    engine = create_engine(target.url)
    try:
        with engine.connect() as conn:
            transaction = conn.begin()
            try:
                inserted_id = conn.execute(
                    text(
                        """
                        INSERT INTO public.artigos (
                            id, portal_nome, url, titulo, lead, corpo_texto,
                            publicado_em, categoria, idioma, processado_status, criado_em
                        )
                        OVERRIDING SYSTEM VALUE
                        VALUES (
                            99999, 'TestePortal', 'https://teste.local/artigo-temp',
                            'Título de teste', 'Lead de teste', 'Corpo de teste',
                            CURRENT_TIMESTAMP, 'geral', 'pt', 'pendente', CURRENT_TIMESTAMP
                        )
                        RETURNING id
                        """
                    )
                ).scalar_one()
                count = conn.execute(
                    text("SELECT count(*) FROM public.artigos")
                ).scalar_one()
                print(f"Registro temporário observado: id={inserted_id}; total={count}.")
            finally:
                transaction.rollback()
    finally:
        engine.dispose()
    print("Transação revertida; nenhuma linha persistida.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
