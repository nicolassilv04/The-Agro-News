import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from sqlalchemy import create_engine, text
from sqlalchemy.dialects.postgresql import TIMESTAMP
from sqlalchemy.exc import IntegrityError

from coleta.db import (
    DatabaseManager,
    PostgresConnectionWrapper,
    PostgresCursorWrapper,
)
from coleta.migrations.runner import (
    MigrationRunner,
    MigrationError,
    SchemaValidationError,
    _table_schema_errors,
    _normalize_type,
)
from coleta.time_utils import (
    as_utc,
    deserialize_utc,
    elapsed_seconds,
    serialize_utc,
    subtract_interval,
    timestamps_equal,
)


class TemporaryDatabaseCase(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "phase2.sqlite"
        self.engines = []

    def tearDown(self):
        for engine in self.engines:
            engine.dispose()
        self.temp_dir.cleanup()

    def create_runner(self) -> MigrationRunner:
        engine = create_engine(f"sqlite:///{self.db_path.as_posix()}")
        self.engines.append(engine)
        return MigrationRunner(engine, "sqlite")

    def create_database_manager(self) -> DatabaseManager:
        runner = self.create_runner()
        runner.upgrade()
        return DatabaseManager(db_path=self.db_path)


class TestVersionedMigrations(TemporaryDatabaseCase):
    def test_schema_comparison_checks_check_constraints(self):
        runner = self.create_runner()
        with runner.engine.begin() as connection:
            connection.exec_driver_sql(
                "CREATE TABLE constrained (id INTEGER PRIMARY KEY, "
                "status TEXT CHECK (status IN ('a', 'b')))"
            )
            expected = {
                "columns": [
                    {
                        "name": "id",
                        "sqlite_type": "INTEGER",
                        "postgres_type": "BIGINT",
                        "nullable": False,
                        "default": None,
                        "identity": False,
                    },
                    {
                        "name": "status",
                        "sqlite_type": "TEXT",
                        "postgres_type": "TEXT",
                        "nullable": True,
                        "default": None,
                        "identity": False,
                    },
                ],
                "primary_key": ("id",),
                "unique_constraints": (),
                "indexes": {},
                "checks": ("status IN ('a', 'b')",),
            }

            self.assertEqual(
                _table_schema_errors(connection, "sqlite", "constrained", expected),
                [],
            )
            expected["checks"] = ()
            self.assertTrue(
                any(
                    "CHECK constraints" in error
                    for error in _table_schema_errors(
                        connection, "sqlite", "constrained", expected
                    )
                )
            )

    def test_timezone_aware_postgresql_timestamp_type_is_normalized(self):
        self.assertEqual(_normalize_type(TIMESTAMP(timezone=True)), "TIMESTAMPTZ")
        self.assertEqual(_normalize_type(TIMESTAMP(timezone=False)), "TIMESTAMP")
        self.assertEqual(_normalize_type("TIMESTAMP WITH TIME ZONE"), "TIMESTAMPTZ")

    def test_initial_migration_does_not_expose_destructive_downgrade(self):
        runner = self.create_runner()
        with runner.engine.connect() as connection:
            with self.assertRaisesRegex(MigrationError, "não possui reversão"):
                runner.migrations[0].downgrade(connection, "sqlite")

    def test_upgrade_tracks_version_and_is_idempotent(self):
        runner = self.create_runner()
        self.assertEqual(
            runner.upgrade(),
            ["0001_initial_schema", "0002_artigos_criado_em_index"],
        )
        self.assertEqual(runner.upgrade(), [])
        status = runner.check()
        self.assertEqual(status["current_version"], 2)
        self.assertEqual(status["pending"], [])
        with runner.engine.connect() as connection:
            self.assertEqual(
                connection.execute(text("SELECT COUNT(*) FROM schema_migrations")).scalar_one(),
                2,
            )

    def test_changed_migration_checksum_blocks_schema_use(self):
        runner = self.create_runner()
        runner.upgrade()
        with runner.engine.begin() as connection:
            connection.execute(
                text("UPDATE schema_migrations SET checksum = 'changed' WHERE version = 1")
            )
        with self.assertRaisesRegex(MigrationError, "checksum divergente"):
            runner.check()

    def test_unknown_version_blocks_schema_use(self):
        runner = self.create_runner()
        runner.upgrade()
        with runner.engine.begin() as connection:
            connection.execute(
                text(
                    """
                    INSERT INTO schema_migrations
                        (version, migration_id, description, applied_at, checksum)
                    VALUES (99, '0099_unknown', 'unknown', '2026-01-01T00:00:00Z', 'x')
                    """
                )
            )
        with self.assertRaisesRegex(MigrationError, "versão desconhecida"):
            runner.check()

    def test_baseline_accepts_exact_schema_without_changing_existing_rows(self):
        runner = self.create_runner()
        runner.upgrade()
        with runner.engine.begin() as connection:
            connection.execute(
                text(
                    """
                    INSERT INTO artigos
                        (portal_nome, url, titulo, corpo_texto, criado_em)
                    VALUES ('Portal', 'https://example.test/keep', 'Keep', 'Body', '2026-01-01T00:00:00+00:00')
                    """
                )
            )
            connection.execute(text("DROP TABLE schema_migrations"))

        self.assertEqual(runner.baseline(), "0002_artigos_criado_em_index")
        status = runner.check()
        self.assertEqual(status["current_version"], 2)
        with runner.engine.connect() as connection:
            self.assertEqual(
                connection.execute(
                    text("SELECT COUNT(*) FROM artigos WHERE url = :url"),
                    {"url": "https://example.test/keep"},
                ).scalar_one(),
                1,
            )

    def test_baseline_recognizes_exact_legacy_schema_then_upgrades_index(self):
        import importlib

        initial_migration = importlib.import_module(
            "coleta.migrations.versions.0001_initial_schema"
        )
        runner = self.create_runner()
        with runner.engine.begin() as connection:
            initial_migration.upgrade(connection, "sqlite")
            connection.exec_driver_sql(
                """
                INSERT INTO artigos
                    (portal_nome, url, titulo, corpo_texto, criado_em)
                VALUES ('Portal', 'https://example.test/legacy', 'Legacy', 'Body', '2026-01-01T00:00:00Z')
                """
            )
            connection.exec_driver_sql("DROP INDEX idx_artigos_criado_em")

        self.assertEqual(runner.baseline(), "0001_initial_schema")
        status = runner.status()
        self.assertEqual(status["current_version"], 1)
        self.assertEqual(
            [migration.migration_id for migration in status["pending"]],
            ["0002_artigos_criado_em_index"],
        )

        self.assertEqual(
            runner.upgrade(),
            ["0002_artigos_criado_em_index"],
        )
        with runner.engine.connect() as connection:
            self.assertEqual(
                connection.exec_driver_sql(
                    "SELECT COUNT(*) FROM artigos WHERE url='https://example.test/legacy'"
                ).scalar_one(),
                1,
            )
            self.assertIn(
                "idx_artigos_criado_em",
                {
                    row[0]
                    for row in connection.exec_driver_sql(
                        "SELECT name FROM sqlite_master WHERE type='index'"
                    ).fetchall()
                },
            )

    def test_baseline_rejects_legacy_schema_with_unexpected_view(self):
        import importlib

        initial_migration = importlib.import_module(
            "coleta.migrations.versions.0001_initial_schema"
        )
        runner = self.create_runner()
        with runner.engine.begin() as connection:
            initial_migration.upgrade(connection, "sqlite")
            connection.exec_driver_sql("DROP INDEX idx_artigos_criado_em")
            connection.exec_driver_sql(
                "CREATE VIEW unexpected_view AS SELECT 1 AS value"
            )

        with self.assertRaisesRegex(SchemaValidationError, "Baseline recusado"):
            runner.baseline()

        with runner.engine.connect() as connection:
            self.assertFalse(runner._history_exists(connection))

    def test_baseline_refuses_partial_schema_without_creating_history(self):
        with self.db_path.open("wb"):
            pass
        engine = create_engine(f"sqlite:///{self.db_path.as_posix()}")
        self.engines.append(engine)
        with engine.begin() as connection:
            connection.execute(
                text(
                    "CREATE TABLE artigos (id INTEGER PRIMARY KEY, url TEXT)"
                )
            )
        runner = MigrationRunner(engine, "sqlite")
        with self.assertRaisesRegex(SchemaValidationError, "Baseline recusado"):
            runner.baseline()
        with engine.connect() as connection:
            self.assertEqual(
                connection.execute(
                    text(
                        "SELECT COUNT(*) FROM sqlite_master "
                        "WHERE type='table' AND name='schema_migrations'"
                    )
                ).scalar_one(),
                0,
            )

    def test_failed_upgrade_rolls_back_ddl_and_history(self):
        import importlib

        migration_module = importlib.import_module(
            "coleta.migrations.versions.0001_initial_schema"
        )
        runner = self.create_runner()
        def fail_after_first_ddl(connection, backend):
            self.assertEqual(backend, "sqlite")
            connection.exec_driver_sql(
                "CREATE TABLE temporary_failure_probe (id INTEGER)"
            )
            raise RuntimeError("deliberate test failure")

        with patch.object(migration_module, "upgrade", fail_after_first_ddl):
            with self.assertRaisesRegex(RuntimeError, "deliberate test failure"):
                runner.upgrade()
        with runner.engine.connect() as connection:
            count = connection.execute(
                text(
                    "SELECT COUNT(*) FROM sqlite_master "
                    "WHERE type='table' AND name NOT LIKE 'sqlite_%'"
                )
            ).scalar_one()
            self.assertEqual(count, 0)

    def test_upgrade_validation_failure_rolls_back_schema_and_history(self):
        runner = self.create_runner()
        with runner.engine.begin() as connection:
            connection.exec_driver_sql(
                "CREATE VIEW unexpected_view AS SELECT 1 AS value"
            )

        with self.assertRaisesRegex(SchemaValidationError, "objeto adicional"):
            runner.upgrade()

        with runner.engine.connect() as connection:
            self.assertFalse(runner._history_exists(connection))
            self.assertEqual(
                connection.exec_driver_sql(
                    "SELECT COUNT(*) FROM sqlite_master "
                    "WHERE type='table' AND name='artigos'"
                ).scalar_one(),
                0,
            )
            self.assertEqual(
                connection.exec_driver_sql(
                    "SELECT COUNT(*) FROM sqlite_master "
                    "WHERE type='view' AND name='unexpected_view'"
                ).scalar_one(),
                1,
            )

    def test_validation_does_not_create_schema_or_database_file(self):
        with self.assertRaisesRegex(RuntimeError, "não existe"):
            DatabaseManager(db_path=self.db_path)
        self.assertFalse(self.db_path.exists())

        self.db_path.touch()
        with self.assertRaises(SchemaValidationError):
            DatabaseManager(db_path=self.db_path)
        with closing(sqlite3.connect(self.db_path)) as connection:
            row = connection.execute(
                "SELECT COUNT(*) FROM sqlite_master WHERE type='table'"
            ).fetchone()
            self.assertIsNotNone(row)
            if row is None:
                self.fail("SQLite catalog query returned no result.")
            self.assertEqual(row[0], 0)

    def test_database_manager_rejects_legacy_implicit_initialization(self):
        with self.assertRaisesRegex(RuntimeError, "migrations upgrade"):
            DatabaseManager(db_path=self.db_path, initialize=True)
        self.assertFalse(self.db_path.exists())


class TestPostgresAdapterWithoutPostgres(unittest.TestCase):
    def test_qmark_translation_ignores_literals_identifiers_and_comments(self):
        engine = create_engine("sqlite:///:memory:")
        try:
            with engine.connect() as connection:
                cursor = PostgresCursorWrapper(connection)
                cursor.execute(
                    """SELECT ? AS value, '?' AS literal, "?" AS identifier,
                       /* ? */ ? AS second -- ?
                    """,
                    (7, 9),
                )
                row = cursor.fetchone()
            self.assertIsNotNone(row)
            if row is None:
                self.fail("SELECT returned no row.")
            self.assertEqual(row["value"], 7)
            self.assertEqual(row["literal"], "?")
            self.assertEqual(row["identifier"], "?")
            self.assertEqual(row["second"], 9)
        finally:
            engine.dispose()

    def test_postgres_json_operators_are_not_bind_parameters(self):
        engine = create_engine("sqlite:///:memory:")
        try:
            with engine.connect() as connection:
                cursor = PostgresCursorWrapper(connection)
                query = (
                    "SELECT payload ? 'categoria', payload ?| array['a'], "
                    "payload ?& array['b'], payload @? '$.categoria'"
                )
                converted, params = cursor._convert_query(query, ())
            self.assertEqual(converted, query)
            self.assertEqual(params, {})
        finally:
            engine.dispose()

    def test_postgres_json_key_operator_can_precede_a_positional_parameter(self):
        engine = create_engine("sqlite:///:memory:")
        try:
            with engine.connect() as connection:
                cursor = PostgresCursorWrapper(connection)
                converted, params = cursor._convert_query(
                    "SELECT payload ? ?", ("categoria",)
                )
            self.assertEqual(converted, "SELECT payload ? :p0")
            self.assertEqual(params, {"p0": "categoria"})
        finally:
            engine.dispose()

    def test_parameters_after_comments_and_in_dollar_strings_are_matched(self):
        engine = create_engine("sqlite:///:memory:")
        try:
            with engine.connect() as connection:
                cursor = PostgresCursorWrapper(connection)
                query = "SELECT $$?$$, /* ? */ ? -- ?\n, ?"
                converted, params = cursor._convert_query(query, (11, 12))
                nested, nested_params = cursor._convert_query(
                    "SELECT /* ? /* nested ? */ */ ?", (13,)
                )
                with self.assertRaisesRegex(ValueError, "quantidade de parâmetros"):
                    cursor._convert_query("SELECT ?", ())
            self.assertIn("$$?$$", converted)
            self.assertIn("/* ? */ :p0 -- ?", converted)
            self.assertEqual(params, {"p0": 11, "p1": 12})
            self.assertIn("/* ? /* nested ? */ */ :p0", nested)
            self.assertEqual(nested_params, {"p0": 13})
        finally:
            engine.dispose()

    def test_insert_returning_is_explicit_and_preserves_returned_rows(self):
        engine = create_engine("sqlite:///:memory:")
        try:
            with engine.begin() as connection:
                connection.execute(text("CREATE TABLE with_id (id INTEGER PRIMARY KEY, value TEXT)"))
                connection.execute(text("CREATE TABLE without_id (value TEXT)"))
            with engine.connect() as connection:
                cursor = PostgresCursorWrapper(connection)
                cursor.execute("INSERT INTO with_id (value) VALUES (?)", ("plain",))
                self.assertIsNone(cursor.lastrowid)
                cursor.execute(
                    "INSERT INTO with_id (value) VALUES (?) RETURNING id",
                    ("returned",),
                )
                self.assertEqual(cursor.lastrowid, 2)
                row = cursor.fetchone()
                self.assertIsNotNone(row)
                if row is None:
                    self.fail("INSERT RETURNING did not yield a row.")
                self.assertEqual(row["id"], 2)
                cursor.execute(
                    "INSERT INTO without_id (value) VALUES (?) RETURNING value",
                    ("no-id-column",),
                )
                self.assertIsNone(cursor.lastrowid)
                row = cursor.fetchone()
                self.assertIsNotNone(row)
                if row is None:
                    self.fail("INSERT RETURNING did not yield a row.")
                self.assertEqual(row["value"], "no-id-column")
        finally:
            engine.dispose()

    def test_executemany_is_batched_and_failure_rolls_back_transaction(self):
        engine = create_engine("sqlite:///:memory:")
        try:
            with engine.begin() as connection:
                connection.execute(
                    text("CREATE TABLE batch_rows (value TEXT UNIQUE)")
                )
            with PostgresConnectionWrapper(engine) as connection:
                connection.executemany(
                    "INSERT INTO batch_rows (value) VALUES (?)",
                    [("one",), ("two",), ("three",)],
                )
            with engine.connect() as connection:
                self.assertEqual(
                    connection.execute(text("SELECT COUNT(*) FROM batch_rows")).scalar_one(),
                    3,
                )

            with self.assertRaises(IntegrityError):
                with PostgresConnectionWrapper(engine) as connection:
                    connection.executemany(
                        "INSERT INTO batch_rows (value) VALUES (?)",
                        [("duplicate",), ("duplicate",)],
                    )
            with engine.connect() as connection:
                self.assertEqual(
                    connection.execute(
                        text("SELECT COUNT(*) FROM batch_rows WHERE value='duplicate'")
                    ).scalar_one(),
                    0,
                )
        finally:
            engine.dispose()


class TestUtcTimestampPolicy(TemporaryDatabaseCase):
    def test_serialization_normalization_comparison_and_intervals(self):
        local = datetime(2026, 1, 1, 12, 0, tzinfo=timezone(timedelta(hours=3)))
        utc = datetime(2026, 1, 1, 9, 0, tzinfo=timezone.utc)
        serialized = serialize_utc(local)
        self.assertEqual(deserialize_utc(serialized), utc)
        self.assertEqual(as_utc("2026-01-01T12:00:00+03:00"), utc)
        self.assertTrue(timestamps_equal(local, utc))
        self.assertEqual(elapsed_seconds(local, utc), 0)
        self.assertEqual(
            subtract_interval(local, timedelta(hours=1)),
            datetime(2026, 1, 1, 8, 0, tzinfo=timezone.utc),
        )

    def test_sqlite_period_comparison_normalizes_timezone_offsets(self):
        db = self.create_database_manager()
        db.inserir_artigo(
            "Portal",
            "https://example.test/utc-period",
            "UTC period",
            None,
            "Body",
            publicado_em="2026-01-01T00:30:00+02:00",
        )
        rows = db.obter_artigos_periodo(
            datetime(2025, 12, 31, 22, 0, tzinfo=timezone.utc),
            datetime(2025, 12, 31, 23, 0, tzinfo=timezone.utc),
        )
        self.assertEqual([row["url"] for row in rows], ["https://example.test/utc-period"])

    def test_cluster_query_includes_articles_outside_the_editorial_day(self):
        db = self.create_database_manager()
        db.inserir_artigo(
            "Portal A",
            "https://example.test/cluster-recent",
            "Recent",
            None,
            "Recent body",
            publicado_em="2026-01-02T10:00:00+00:00",
        )
        db.inserir_artigo(
            "Portal B",
            "https://example.test/cluster-older",
            "Older",
            None,
            "Older body",
            publicado_em="2025-12-01T10:00:00+00:00",
        )
        with db.get_connection() as connection:
            connection.execute(
                "UPDATE artigos SET cluster_id = ? WHERE url IN (?, ?)",
                (
                    "cluster-1",
                    "https://example.test/cluster-recent",
                    "https://example.test/cluster-older",
                ),
            )

        rows = db.obter_artigos_por_cluster("cluster-1")

        self.assertEqual(len(rows), 2)
        self.assertEqual({row["portal_nome"] for row in rows}, {"Portal A", "Portal B"})
        self.assertIn("corpo_texto", rows[0])

    def test_sqlite_context_closes_and_rolls_back_on_error(self):
        db = self.create_database_manager()
        connection = db.get_connection()
        with connection:
            connection.execute(
                """
                INSERT INTO artigos
                    (portal_nome, url, titulo, corpo_texto, criado_em)
                VALUES ('Portal', 'https://example.test/atomic', 'Atomic', 'Body', '2026-01-01T00:00:00+00:00')
                """
            )
        with self.assertRaises(sqlite3.ProgrammingError):
            connection.execute("SELECT 1")

        with self.assertRaises(sqlite3.IntegrityError):
            with db.get_connection() as transaction:
                transaction.execute(
                    """
                    INSERT INTO artigos
                        (portal_nome, url, titulo, corpo_texto, criado_em)
                    VALUES ('Portal', 'https://example.test/rollback', 'One', 'Body', '2026-01-01T00:00:00+00:00')
                    """
                )
                transaction.execute(
                    """
                    INSERT INTO artigos
                        (portal_nome, url, titulo, corpo_texto, criado_em)
                    VALUES ('Portal', 'https://example.test/rollback', 'Two', 'Body', '2026-01-01T00:00:00+00:00')
                    """
                )
        with db.get_connection() as query:
            row = query.execute(
                "SELECT COUNT(*) AS total FROM artigos WHERE url = ?",
                ("https://example.test/rollback",),
            ).fetchone()
            self.assertIsNotNone(row)
            if row is None:
                self.fail("Article count query returned no result.")
            self.assertEqual(row["total"], 0)


if __name__ == "__main__":
    unittest.main()
