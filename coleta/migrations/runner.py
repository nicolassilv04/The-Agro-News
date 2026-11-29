"""Versioned migration runner and read-only schema validation."""

from __future__ import annotations

import hashlib
import importlib
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

from sqlalchemy import inspect
from sqlalchemy.engine import Connection, Engine

from coleta.time_utils import serialize_utc, utc_now

_VERSIONS_PACKAGE = "coleta.migrations.versions"
_HISTORY_TABLE = "schema_migrations"
_HISTORY_COLUMNS = {
    "version",
    "migration_id",
    "description",
    "applied_at",
    "checksum",
}


class MigrationError(RuntimeError):
    """Raised when the recorded migration history is invalid or unsafe."""


class SchemaValidationError(MigrationError):
    """Raised when the database schema does not match the application version."""


@dataclass(frozen=True)
class Migration:
    version: int
    migration_id: str
    description: str
    depends_on: Optional[str]
    supported_backends: frozenset[str]
    module: Any
    checksum: str

    @property
    def expected_schema(self) -> dict[str, Any]:
        return self.module.EXPECTED_SCHEMA

    def upgrade(self, connection: Connection, backend: str) -> None:
        self.module.upgrade(connection, backend)

    def downgrade(self, connection: Connection, backend: str) -> None:
        downgrade = getattr(self.module, "downgrade", None)
        if downgrade is None:
            raise MigrationError(
                f"A migração {self.migration_id} não possui reversão."
            )
        downgrade(connection, backend)


def load_migrations() -> tuple[Migration, ...]:
    versions_path = Path(__file__).parent / "versions"
    migrations: list[Migration] = []
    for path in sorted(versions_path.glob("[0-9][0-9][0-9][0-9]_*.py")):
        module_name = f"{_VERSIONS_PACKAGE}.{path.stem}"
        module = importlib.import_module(module_name)
        migrations.append(
            Migration(
                version=int(module.VERSION),
                migration_id=str(module.MIGRATION_ID),
                description=str(module.DESCRIPTION),
                depends_on=module.DEPENDS_ON,
                supported_backends=frozenset(module.SUPPORTED_BACKENDS),
                module=module,
                checksum=hashlib.sha256(path.read_bytes()).hexdigest(),
            )
        )

    versions = [migration.version for migration in migrations]
    ids = [migration.migration_id for migration in migrations]
    if len(versions) != len(set(versions)):
        raise MigrationError("Há versões de migração duplicadas.")
    if len(ids) != len(set(ids)):
        raise MigrationError("Há identificadores de migração duplicados.")
    if versions != sorted(versions) or any(version < 1 for version in versions):
        raise MigrationError("A ordem ou numeração das migrações é inválida.")

    known_ids = set(ids)
    migrations_by_id = {migration.migration_id: migration for migration in migrations}
    for migration in migrations:
        if migration.depends_on is not None and migration.depends_on not in known_ids:
            raise MigrationError(
                f"Dependência desconhecida na migração {migration.migration_id}."
            )
        if migration.depends_on == migration.migration_id:
            raise MigrationError(
                f"A migração {migration.migration_id} depende de si mesma."
            )
        if (
            migration.depends_on is not None
            and migrations_by_id[migration.depends_on].version >= migration.version
        ):
            raise MigrationError(
                f"A dependência da migração {migration.migration_id} "
                "deve ter uma versão anterior."
            )
    return tuple(migrations)


def _normalize_type(value: Any) -> str:
    name = str(value).upper().replace("CHARACTER VARYING", "VARCHAR")
    name = re.sub(r"\s+", " ", name).strip()
    if name == "TIMESTAMP" and getattr(value, "timezone", False):
        return "TIMESTAMPTZ"
    if name in {"TIMESTAMP WITH TIME ZONE", "TIMESTAMP WITH TIMEZONE"}:
        return "TIMESTAMPTZ"
    if name == "DOUBLE":
        return "DOUBLE PRECISION"
    return name


def _normalize_default(value: Any) -> Optional[str]:
    if value is None:
        return None
    normalized = str(value).strip().lower()
    normalized = re.sub(r"::(?:text|character varying|integer|bigint)$", "", normalized)
    while normalized.startswith("(") and normalized.endswith(")"):
        normalized = normalized[1:-1].strip()
    return normalized


def _normalize_check(value: str) -> str:
    normalized = re.sub(r"\s+", "", value).lower()
    while normalized.startswith("(") and normalized.endswith(")"):
        normalized = normalized[1:-1]
    return normalized


def _table_names(connection: Connection, backend: str) -> set[str]:
    inspector = inspect(connection)
    if backend == "sqlite":
        return set(inspector.get_table_names())
    return set(inspector.get_table_names(schema="public"))


def _actual_unique_constraints(
    inspector: Any, table_name: str, backend: str
) -> set[tuple[str, ...]]:
    schema = None if backend == "sqlite" else "public"
    constraints = inspector.get_unique_constraints(table_name, schema=schema)
    unique = {
        tuple(constraint.get("column_names") or ())
        for constraint in constraints
    }
    for index in inspector.get_indexes(table_name, schema=schema):
        if index.get("unique"):
            unique.add(tuple(index.get("column_names") or ()))
    return unique


def _actual_indexes(
    inspector: Any, table_name: str, backend: str
) -> dict[str, tuple[str, ...]]:
    schema = None if backend == "sqlite" else "public"
    return {
        str(index["name"]): tuple(index.get("column_names") or ())
        for index in inspector.get_indexes(table_name, schema=schema)
        if not index.get("unique")
    }


def _table_schema_errors(
    connection: Connection,
    backend: str,
    table_name: str,
    expected: dict[str, Any],
) -> list[str]:
    inspector = inspect(connection)
    schema = None if backend == "sqlite" else "public"
    columns = inspector.get_columns(table_name, schema=schema)
    expected_columns = {column["name"]: column for column in expected["columns"]}
    actual_columns = {column["name"]: column for column in columns}
    errors: list[str] = []

    for missing in sorted(expected_columns.keys() - actual_columns.keys()):
        errors.append(f"{table_name}: coluna ausente {missing}")
    for extra in sorted(actual_columns.keys() - expected_columns.keys()):
        errors.append(f"{table_name}: coluna inesperada {extra}")

    for name in sorted(expected_columns.keys() & actual_columns.keys()):
        wanted = expected_columns[name]
        found = actual_columns[name]
        expected_type = _normalize_type(
            wanted["sqlite_type"] if backend == "sqlite" else wanted["postgres_type"]
        )
        actual_type = _normalize_type(found["type"])
        if actual_type != expected_type:
            errors.append(
                f"{table_name}.{name}: tipo {actual_type}, esperado {expected_type}"
            )
        actual_nullable = bool(found.get("nullable", True))
        if backend == "sqlite" and name in expected["primary_key"]:
            actual_nullable = False
        expected_nullable = bool(wanted["nullable"])
        if actual_nullable != expected_nullable:
            errors.append(
                f"{table_name}.{name}: nullable={actual_nullable}, "
                f"esperado {expected_nullable}"
            )
        if _normalize_default(found.get("default")) != _normalize_default(
            wanted.get("default")
        ):
            errors.append(
                f"{table_name}.{name}: default {found.get('default')!r}, "
                f"esperado {wanted.get('default')!r}"
            )

        if wanted.get("identity"):
            if backend == "sqlite":
                if name == "id":
                    if not _sqlite_column_is_autoincrement(connection, table_name):
                        errors.append(
                            f"{table_name}.{name}: AUTOINCREMENT ausente"
                        )
            elif not found.get("identity"):
                errors.append(f"{table_name}.{name}: identidade PostgreSQL ausente")

    actual_pk = tuple(
        inspector.get_pk_constraint(table_name, schema=schema).get("constrained_columns")
        or ()
    )
    if actual_pk != tuple(expected["primary_key"]):
        errors.append(
            f"{table_name}: chave primária {actual_pk}, "
            f"esperada {tuple(expected['primary_key'])}"
        )

    actual_unique = _actual_unique_constraints(inspector, table_name, backend)
    expected_unique = {
        tuple(columns) for columns in expected["unique_constraints"]
    }
    if actual_unique != expected_unique:
        errors.append(
            f"{table_name}: constraints UNIQUE {sorted(actual_unique)}, "
            f"esperadas {sorted(expected_unique)}"
        )

    actual_indexes = _actual_indexes(inspector, table_name, backend)
    if actual_indexes != expected["indexes"]:
        errors.append(
            f"{table_name}: índices {actual_indexes}, "
            f"esperados {expected['indexes']}"
        )

    actual_fks = inspector.get_foreign_keys(table_name, schema=schema)
    if actual_fks:
        errors.append(f"{table_name}: chaves estrangeiras inesperadas")
    actual_checks = {
        _normalize_check(str(constraint.get("sqltext") or ""))
        for constraint in inspector.get_check_constraints(table_name, schema=schema)
    }
    expected_checks = {
        _normalize_check(str(check)) for check in expected.get("checks", ())
    }
    if actual_checks != expected_checks:
        errors.append(
            f"{table_name}: CHECK constraints {sorted(actual_checks)}, "
            f"esperadas {sorted(expected_checks)}"
        )
    return errors


def _sqlite_column_is_autoincrement(
    connection: Connection, table_name: str
) -> bool:
    row = connection.exec_driver_sql(
        "SELECT sql FROM sqlite_master WHERE type='table' AND name=?",
        (table_name,),
    ).first()
    return bool(row and "AUTOINCREMENT" in str(row[0]).upper())


def _additional_object_errors(connection: Connection, backend: str) -> list[str]:
    if backend == "sqlite":
        rows = connection.exec_driver_sql(
            """
            SELECT type, name FROM sqlite_master
            WHERE type IN ('view', 'trigger')
              AND name NOT LIKE 'sqlite_%'
            """
        ).fetchall()
        return [
            f"objeto adicional {row[0]}:{row[1]}"
            for row in rows
        ]

    views = connection.exec_driver_sql(
        """
        SELECT viewname FROM pg_views
        WHERE schemaname = 'public'
        """
    ).fetchall()
    triggers = connection.exec_driver_sql(
        """
        SELECT trigger.tgname
        FROM pg_trigger AS trigger
        JOIN pg_class AS relation ON relation.oid = trigger.tgrelid
        JOIN pg_namespace AS namespace ON namespace.oid = relation.relnamespace
        WHERE namespace.nspname = 'public' AND NOT trigger.tgisinternal
        """
    ).fetchall()
    return [
        *(f"view adicional public.{row[0]}" for row in views),
        *(f"trigger adicional public.{row[0]}" for row in triggers),
    ]


def compare_schema(
    connection: Connection, backend: str, expected_schema: dict[str, Any]
) -> list[str]:
    """Compare complete application tables, columns, indexes and constraints."""
    expected_tables = set(expected_schema)
    actual_tables = _table_names(connection, backend)
    actual_application_tables = actual_tables - {_HISTORY_TABLE}
    errors = [
        f"tabela ausente {name}"
        for name in sorted(expected_tables - actual_application_tables)
    ]
    errors.extend(
        f"tabela adicional {name}"
        for name in sorted(actual_application_tables - expected_tables)
    )
    for table_name in sorted(expected_tables & actual_application_tables):
        errors.extend(
            _table_schema_errors(
                connection,
                backend,
                table_name,
                expected_schema[table_name],
            )
        )
    errors.extend(_additional_object_errors(connection, backend))
    return errors


class MigrationRunner:
    def __init__(self, engine: Engine, backend: str):
        if backend not in {"sqlite", "postgresql"}:
            raise ValueError(f"Backend não suportado: {backend}")
        self.engine = engine
        self.backend = backend
        self.migrations = load_migrations()
        if not self.migrations:
            raise MigrationError("Nenhuma migração foi registrada.")

    @property
    def latest_version(self) -> int:
        return self.migrations[-1].version

    def _read_connection(self) -> Connection:
        if self.backend == "sqlite":
            database = self.engine.url.database
            if (
                database
                and database != ":memory:"
                and not str(database).startswith("file:")
                and not Path(database).is_file()
            ):
                raise MigrationError(
                    "O arquivo SQLite não existe; a consulta não criou um banco."
                )
        connection = self.engine.connect()
        try:
            if self.backend == "sqlite":
                connection.exec_driver_sql("PRAGMA query_only = ON")
            else:
                connection.exec_driver_sql("SET TRANSACTION READ ONLY")
            return connection
        except Exception:
            connection.close()
            raise

    def _history_exists(self, connection: Connection) -> bool:
        return _HISTORY_TABLE in _table_names(connection, self.backend)

    def _create_history_table(self, connection: Connection) -> None:
        if self.backend == "sqlite":
            statement = """
                CREATE TABLE schema_migrations (
                    version INTEGER PRIMARY KEY,
                    migration_id TEXT NOT NULL UNIQUE,
                    description TEXT NOT NULL,
                    applied_at TEXT NOT NULL,
                    checksum TEXT NOT NULL
                )
            """
        else:
            statement = """
                CREATE TABLE schema_migrations (
                    version INTEGER PRIMARY KEY,
                    migration_id TEXT NOT NULL UNIQUE,
                    description TEXT NOT NULL,
                    applied_at TIMESTAMPTZ NOT NULL,
                    checksum TEXT NOT NULL
                )
            """
        connection.exec_driver_sql(statement)

    def _validate_history_table(self, connection: Connection) -> list[str]:
        inspector = inspect(connection)
        schema = None if self.backend == "sqlite" else "public"
        columns = inspector.get_columns(_HISTORY_TABLE, schema=schema)
        names = {column["name"] for column in columns}
        errors = [
            f"coluna ausente em {_HISTORY_TABLE}: {name}"
            for name in sorted(_HISTORY_COLUMNS - names)
        ]
        errors.extend(
            f"coluna inesperada em {_HISTORY_TABLE}: {name}"
            for name in sorted(names - _HISTORY_COLUMNS)
        )
        pk = tuple(
            inspector.get_pk_constraint(_HISTORY_TABLE, schema=schema).get(
                "constrained_columns"
            )
            or ()
        )
        if pk != ("version",):
            errors.append(f"chave primária inválida em {_HISTORY_TABLE}: {pk}")
        unique = _actual_unique_constraints(
            inspector, _HISTORY_TABLE, self.backend
        )
        if ("migration_id",) not in unique:
            errors.append(f"UNIQUE migration_id ausente em {_HISTORY_TABLE}")
        return errors

    def _history_rows(self, connection: Connection) -> list[dict[str, Any]]:
        rows = connection.exec_driver_sql(
            """
            SELECT version, migration_id, description, applied_at, checksum
            FROM schema_migrations
            ORDER BY version
            """
        ).mappings().all()
        return [dict(row) for row in rows]

    def _validate_history(
        self, connection: Connection
    ) -> tuple[list[dict[str, Any]], list[str]]:
        errors = self._validate_history_table(connection)
        if errors:
            return [], errors
        rows = self._history_rows(connection)
        migrations_by_version = {
            migration.version: migration for migration in self.migrations
        }
        migrations_by_id = {
            migration.migration_id: migration for migration in self.migrations
        }
        seen_ids: set[str] = set()
        for row in rows:
            version = int(row["version"])
            migration_id = str(row["migration_id"])
            if migration_id in seen_ids:
                errors.append(f"migração duplicada no histórico: {migration_id}")
                continue
            seen_ids.add(migration_id)
            migration = migrations_by_version.get(version)
            if migration is None:
                errors.append(f"versão desconhecida no histórico: {version}")
                continue
            if migrations_by_id.get(migration_id) != migration:
                errors.append(
                    f"identificador incompatível na versão {version}: {migration_id}"
                )
                continue
            if row["checksum"] != migration.checksum:
                errors.append(
                    f"checksum divergente na migração {migration_id}"
                )
            if row["description"] != migration.description:
                errors.append(
                    f"descrição divergente na migração {migration_id}"
                )
        expected_versions = [
            migration.version for migration in self.migrations[: len(rows)]
        ]
        actual_versions = [int(row["version"]) for row in rows]
        if actual_versions != expected_versions:
            errors.append(
                "histórico fora da ordem ou com lacunas: "
                f"{actual_versions}"
            )
        return rows, errors

    def _schema_for_version(self, version: int) -> dict[str, Any]:
        migration = next(
            (item for item in self.migrations if item.version == version),
            None,
        )
        if migration is None:
            raise MigrationError(f"Versão de schema desconhecida: {version}")
        return migration.expected_schema

    def _check_current_schema(
        self, connection: Connection, rows: list[dict[str, Any]]
    ) -> list[str]:
        if not rows:
            return []
        version = int(rows[-1]["version"])
        expected_schema = self._schema_for_version(version)
        errors = compare_schema(
            connection,
            self.backend,
            expected_schema,
        )
        if errors and version <= 2:
            legacy_errors = self._known_legacy_schema_errors(connection)
            if not legacy_errors:
                return []
        return errors

    def _known_legacy_schema_errors(self, connection: Connection) -> list[str]:
        """Accept only the pre-versioned SQLite or observed Neon schema."""
        expected_schema = dict(self.migrations[0].expected_schema)
        article_schema = dict(expected_schema["artigos"])
        indexes = dict(article_schema["indexes"])
        indexes.pop("idx_artigos_criado_em", None)
        article_schema["indexes"] = indexes
        expected_schema["artigos"] = article_schema
        errors = compare_schema(connection, self.backend, expected_schema)
        if not errors or self.backend != "postgresql":
            return errors

        neon_schema = {
            table_name: dict(table_schema)
            for table_name, table_schema in self.migrations[0].expected_schema.items()
        }
        neon_articles = dict(neon_schema["artigos"])
        neon_articles["columns"] = [
            dict(column) for column in neon_articles["columns"]
        ]
        neon_columns = {
            column["name"]: column for column in neon_articles["columns"]
        }
        neon_columns["corpo_texto"]["nullable"] = True
        neon_columns["criado_em"]["nullable"] = True
        neon_columns["criado_em"]["default"] = "CURRENT_TIMESTAMP"
        neon_columns["processado_status"]["nullable"] = False

        neon_indexes = dict(neon_articles["indexes"])
        neon_indexes.pop("idx_artigos_processado")
        neon_indexes.pop("idx_artigos_publicado")
        neon_indexes.pop("idx_artigos_url")
        neon_indexes["idx_artigos_processado_status"] = ("processado_status",)
        neon_indexes["idx_artigos_publicado_em"] = ("publicado_em",)
        neon_articles["indexes"] = neon_indexes
        neon_articles["checks"] = (
            "processado_status = ANY (ARRAY['pendente'::text, "
            "'processado'::text, 'erro'::text])",
        )
        neon_schema["artigos"] = neon_articles
        return compare_schema(connection, self.backend, neon_schema)

    def status(self) -> dict[str, Any]:
        connection = self._read_connection()
        try:
            history_exists = self._history_exists(connection)
            all_tables = _table_names(connection, self.backend)
            app_tables = all_tables - {_HISTORY_TABLE}
            if not history_exists:
                errors = []
                if app_tables:
                    errors.append(
                        "schema existente sem histórico; baseline validado é necessário"
                    )
                else:
                    errors.append("banco vazio; execute upgrade")
                return {
                    "managed": False,
                    "current_version": None,
                    "latest_version": self.latest_version,
                    "pending": list(self.migrations),
                    "schema_compatible": False,
                    "errors": errors,
                }

            rows, errors = self._validate_history(connection)
            if not rows and all_tables - {_HISTORY_TABLE}:
                errors.append(
                    "há tabelas de aplicação, mas o histórico está vazio"
                )
            if not errors:
                errors.extend(self._check_current_schema(connection, rows))
            applied_versions = {int(row["version"]) for row in rows}
            pending = [
                migration
                for migration in self.migrations
                if migration.version not in applied_versions
            ]
            return {
                "managed": True,
                "current_version": int(rows[-1]["version"]) if rows else 0,
                "latest_version": self.latest_version,
                "pending": pending,
                "schema_compatible": not errors and not pending,
                "errors": errors,
            }
        finally:
            if self.backend == "sqlite":
                if connection.in_transaction():
                    connection.rollback()
                connection.exec_driver_sql("PRAGMA query_only = OFF")
            connection.close()

    def check(self) -> dict[str, Any]:
        status = self.status()
        if status["errors"]:
            raise SchemaValidationError("; ".join(status["errors"]))
        if status["pending"]:
            pending_ids = ", ".join(item.migration_id for item in status["pending"])
            raise SchemaValidationError(
                f"Migrações pendentes: {pending_ids}"
            )
        if not status["managed"]:
            raise SchemaValidationError("O banco não possui histórico de migrações.")
        return status

    def _write_connection(self) -> Connection:
        connection = self.engine.connect()
        try:
            if self.backend == "sqlite":
                connection.exec_driver_sql("BEGIN IMMEDIATE")
            else:
                connection.begin()
            return connection
        except Exception:
            connection.close()
            raise

    def upgrade(self) -> list[str]:
        connection = self._write_connection()
        applied: list[str] = []
        try:
            history_exists = self._history_exists(connection)
            if history_exists:
                rows, errors = self._validate_history(connection)
                if errors:
                    raise MigrationError("; ".join(errors))
                if not rows and _table_names(connection, self.backend) - {
                    _HISTORY_TABLE
                }:
                    raise MigrationError(
                        "O histórico está vazio, mas há tabelas de aplicação. "
                        "Valide a estrutura e execute baseline explicitamente."
                    )
                schema_errors = self._check_current_schema(connection, rows)
                if schema_errors:
                    raise SchemaValidationError("; ".join(schema_errors))
            else:
                application_tables = _table_names(connection, self.backend)
                if application_tables:
                    raise MigrationError(
                        "O banco já possui tabelas sem histórico. "
                        "Valide a estrutura e execute baseline explicitamente."
                    )
                self._create_history_table(connection)
                rows = []

            applied_ids = {row["migration_id"] for row in rows}
            for migration in self.migrations:
                if migration.migration_id in applied_ids:
                    continue
                if migration.depends_on and migration.depends_on not in applied_ids:
                    raise MigrationError(
                        f"Dependência pendente para {migration.migration_id}."
                    )
                if self.backend not in migration.supported_backends:
                    raise MigrationError(
                        f"{migration.migration_id} não suporta {self.backend}."
                    )
                migration.upgrade(connection, self.backend)
                applied_at = utc_now()
                if self.backend == "sqlite":
                    applied_at_value = serialize_utc(applied_at)
                else:
                    applied_at_value = applied_at
                connection.exec_driver_sql(
                    """
                    INSERT INTO schema_migrations
                        (version, migration_id, description, applied_at, checksum)
                    VALUES (?, ?, ?, ?, ?)
                    """ if self.backend == "sqlite" else
                    """
                    INSERT INTO schema_migrations
                        (version, migration_id, description, applied_at, checksum)
                    VALUES (%s, %s, %s, %s, %s)
                    """,
                    (
                        migration.version,
                        migration.migration_id,
                        migration.description,
                        applied_at_value,
                        migration.checksum,
                    ),
                )
                applied.append(migration.migration_id)
                applied_ids.add(migration.migration_id)

            rows, errors = self._validate_history(connection)
            if errors:
                raise MigrationError("; ".join(errors))
            if len(rows) != len(self.migrations):
                raise MigrationError(
                    "O histórico permaneceu incompleto após aplicar as migrações."
                )
            schema_errors = self._check_current_schema(connection, rows)
            if schema_errors:
                raise SchemaValidationError("; ".join(schema_errors))
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()
        return applied

    def baseline(self) -> str:
        if not self.migrations:
            raise MigrationError("Nenhuma migração disponível para baseline.")
        if self.backend == "sqlite":
            database = self.engine.url.database
            if (
                not database
                or database == ":memory:"
                or str(database).startswith("file:")
                or not Path(database).is_file()
            ):
                raise MigrationError(
                    "Baseline exige um arquivo SQLite existente e não cria bancos."
                )
        connection = self._write_connection()
        try:
            if self._history_exists(connection):
                raise MigrationError("O banco já possui histórico de migrações.")
            if _HISTORY_TABLE in _table_names(connection, self.backend):
                raise MigrationError("Tabela de histórico preexistente incompatível.")
            schema_errors = compare_schema(
                connection,
                self.backend,
                self.migrations[-1].expected_schema,
            )
            baseline_migrations = self.migrations
            if schema_errors:
                if (
                    len(self.migrations) > 1
                    and self.migrations[0].version == 1
                    and self.migrations[1].version == 2
                    and not self._known_legacy_schema_errors(connection)
                ):
                    baseline_migrations = (self.migrations[0],)
                else:
                    raise SchemaValidationError(
                        "Baseline recusado: " + "; ".join(schema_errors)
                    )
            self._create_history_table(connection)
            applied_at = utc_now()
            for migration in baseline_migrations:
                applied_at_value: Any = (
                    serialize_utc(applied_at)
                    if self.backend == "sqlite"
                    else applied_at
                )
                connection.exec_driver_sql(
                    """
                    INSERT INTO schema_migrations
                        (version, migration_id, description, applied_at, checksum)
                    VALUES (?, ?, ?, ?, ?)
                    """ if self.backend == "sqlite" else
                    """
                    INSERT INTO schema_migrations
                        (version, migration_id, description, applied_at, checksum)
                    VALUES (%s, %s, %s, %s, %s)
                    """,
                    (
                        migration.version,
                        migration.migration_id,
                        migration.description,
                        applied_at_value,
                        migration.checksum,
                    ),
                )

            rows, errors = self._validate_history(connection)
            if errors:
                raise MigrationError("; ".join(errors))
            if len(rows) != len(baseline_migrations):
                raise MigrationError(
                    "O histórico permaneceu incompleto após registrar o baseline."
                )
            schema_errors = self._check_current_schema(connection, rows)
            if schema_errors:
                raise SchemaValidationError("; ".join(schema_errors))
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()
        return baseline_migrations[-1].migration_id
