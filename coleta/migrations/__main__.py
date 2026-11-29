"""CLI for inspecting and applying the versioned database schema."""

from __future__ import annotations

import argparse
import os
import re
import sys
from pathlib import Path
from typing import TYPE_CHECKING
from urllib.parse import urlsplit

from sqlalchemy import create_engine

from coleta.migrations.runner import MigrationRunner

if TYPE_CHECKING:
    from coleta.config import DatabaseTarget


def _target_label(target: "DatabaseTarget") -> str:
    if target.backend == "sqlite":
        return f"SQLite: {target.sqlite_path}"
    parsed = urlsplit(target.url)
    return f"PostgreSQL: {parsed.hostname}:{parsed.port or 5432}/{parsed.path.strip('/')}"


def _engine_url(target: DatabaseTarget) -> str:
    if target.backend == "sqlite":
        return target.url
    url = target.url
    if url.startswith("postgres://"):
        return url.replace("postgres://", "postgresql+psycopg://", 1)
    return url.replace("postgresql://", "postgresql+psycopg://", 1)


def _require_production_read() -> None:
    if os.environ.get("TAN_ALLOW_PRODUCTION_READS") != "CONFIRM_PRODUCTION_READ_ONLY":
        raise RuntimeError(
            "Consultas de status/check em produção exigem "
            "TAN_ALLOW_PRODUCTION_READS."
        )


def _authorize_write(args: argparse.Namespace, environment: str) -> None:
    operation = args.command
    if operation == "upgrade":
        if not args.confirm_upgrade:
            raise RuntimeError("upgrade exige --confirm-upgrade.")
    elif operation == "baseline":
        if not args.confirm_baseline:
            raise RuntimeError("baseline exige --confirm-baseline.")

    if environment != "production":
        return

    if operation == "upgrade":
        if not args.confirm_production_upgrade:
            raise RuntimeError(
                "upgrade em produção exige --confirm-production-upgrade."
            )
        required = {
            "TAN_ALLOW_PRODUCTION_WRITES": "CONFIRM_PRODUCTION_WRITES",
            "TAN_ALLOW_PRODUCTION_SCHEMA": "CONFIRM_SCHEMA_CHANGES",
            "TAN_ALLOW_PRODUCTION_SCHEMA_MIGRATIONS":
                "CONFIRM_PRODUCTION_SCHEMA_MIGRATIONS",
        }
    else:
        if not args.confirm_production_baseline:
            raise RuntimeError(
                "baseline em produção exige --confirm-production-baseline."
            )
        required = {
            "TAN_ALLOW_PRODUCTION_WRITES": "CONFIRM_PRODUCTION_WRITES",
            "TAN_ALLOW_PRODUCTION_SCHEMA": "CONFIRM_SCHEMA_CHANGES",
            "TAN_ALLOW_PRODUCTION_BASELINE": "CONFIRM_PRODUCTION_BASELINE",
        }
    for name, value in required.items():
        if os.environ.get(name) != value:
            raise RuntimeError(f"Autorização explícita ausente: {name}.")


def _format_error(exc: Exception) -> str:
    message = str(exc)
    message = re.sub(
        r"(?i)(postgres(?:ql)?(?:\+psycopg)?://)[^@\s]+@",
        r"\1[credenciais ocultas]@",
        message,
    )
    return f"{type(exc).__name__}: {message}"


def _add_migration_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--confirm-upgrade",
        action="store_true",
        help="Autoriza aplicar migrações no destino selecionado.",
    )
    parser.add_argument(
        "--confirm-production-upgrade",
        action="store_true",
        help="Confirma separadamente uma aplicação de migrações em produção.",
    )
    parser.add_argument(
        "--confirm-baseline",
        action="store_true",
        help="Autoriza registrar baseline após validação estrutural completa.",
    )
    parser.add_argument(
        "--confirm-production-baseline",
        action="store_true",
        help="Confirma separadamente baseline de produção.",
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--db-path",
        type=Path,
        help="Caminho SQLite explícito; em TAN_ENV=test deve ficar no diretório temp.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)
    for command in ("status", "check"):
        subparsers.add_parser(command)
    upgrade_parser = subparsers.add_parser("upgrade")
    _add_migration_arguments(upgrade_parser)
    baseline_parser = subparsers.add_parser("baseline")
    _add_migration_arguments(baseline_parser)
    args = parser.parse_args(argv)

    try:
        from coleta.config import resolve_database_target

        target = resolve_database_target(db_path=args.db_path)
        print(f"Ambiente: {target.environment}")
        print(f"Destino: {_target_label(target)}")

        if target.environment == "production" and args.command in {"status", "check"}:
            _require_production_read()
        if args.command in {"upgrade", "baseline"}:
            _authorize_write(args, target.environment)

        if target.backend == "sqlite":
            path = target.sqlite_path
            if path is None:
                raise RuntimeError("O destino SQLite não contém um caminho válido.")
            if args.command in {"status", "check", "baseline"} and not path.is_file():
                raise RuntimeError(
                    "O arquivo SQLite não existe; a consulta foi interrompida "
                    "sem criar um banco."
                )
            if args.command == "upgrade":
                path.parent.mkdir(parents=True, exist_ok=True)

        engine = create_engine(_engine_url(target), pool_pre_ping=True)
        try:
            runner = MigrationRunner(engine, target.backend)
            if args.command == "status":
                status = runner.status()
                current = status["current_version"]
                print(f"Versão aplicada: {current if current is not None else 'nenhuma'}")
                print(f"Última versão disponível: {status['latest_version']}")
                print(
                    "Compatibilidade estrutural: "
                    f"{'válida' if status['schema_compatible'] else 'inválida/não gerenciada'}"
                )
                pending = status["pending"]
                print(
                    "Migrações pendentes: "
                    + (", ".join(item.migration_id for item in pending) or "nenhuma")
                )
                for error in status["errors"]:
                    print(f"  - {error}")
                return 0
            if args.command == "check":
                status = runner.check()
                print(
                    f"Schema válido na versão {status['current_version']} "
                    f"({target.backend})."
                )
                return 0
            if args.command == "upgrade":
                applied = runner.upgrade()
                print(
                    "Migrações aplicadas: "
                    + (", ".join(applied) or "nenhuma; já estava atualizado")
                )
                return 0
            migration_id = runner.baseline()
            print(f"Baseline registrado: {migration_id}")
            return 0
        finally:
            engine.dispose()
    except Exception as exc:
        print(f"ERRO: {_format_error(exc)}")
        return 2


if __name__ == "__main__":
    sys.exit(main())
