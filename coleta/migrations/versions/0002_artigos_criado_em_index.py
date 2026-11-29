"""Add the creation-time index omitted by the known legacy schema."""

from __future__ import annotations

import importlib
from typing import Any


VERSION = 2
MIGRATION_ID = "0002_artigos_criado_em_index"
DESCRIPTION = "Ensure the article creation-time index exists"
DEPENDS_ON = "0001_initial_schema"
SUPPORTED_BACKENDS = frozenset({"sqlite", "postgresql"})
EXPECTED_SCHEMA: dict[str, Any] = importlib.import_module(
    "coleta.migrations.versions.0001_initial_schema"
).EXPECTED_SCHEMA


def upgrade(connection: Any, backend: str) -> None:
    if backend not in SUPPORTED_BACKENDS:
        raise ValueError(f"Backend não suportado: {backend}")
    connection.exec_driver_sql(
        "CREATE INDEX IF NOT EXISTS idx_artigos_criado_em ON artigos (criado_em)"
    )
