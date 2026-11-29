"""Explicit schema setup for disposable test databases."""

from pathlib import Path

from sqlalchemy import create_engine

from coleta.config import resolve_database_target
from coleta.migrations.runner import MigrationRunner


def migrate_sqlite_schema(path: Path) -> None:
    engine = create_engine(f"sqlite:///{path.resolve().as_posix()}")
    try:
        MigrationRunner(engine, "sqlite").upgrade()
    finally:
        engine.dispose()


def migrate_test_postgres_schema(database_url: str) -> None:
    target = resolve_database_target(database_url=database_url)
    if target.environment != "test" or target.backend != "postgresql":
        raise RuntimeError("Migração de teste exige TEST_DATABASE_URL validada.")
    engine_url = target.url.replace(
        "postgresql://", "postgresql+psycopg://", 1
    )
    engine = create_engine(engine_url)
    try:
        MigrationRunner(engine, "postgresql").upgrade()
    finally:
        engine.dispose()
