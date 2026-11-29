import importlib
import gc
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from coleta.config import resolve_database_target
from coleta.db import DatabaseManager
from tests.db_support import migrate_sqlite_schema


class TestDatabaseTargetResolution(unittest.TestCase):
    def test_test_environment_uses_explicit_sqlite_not_database_url(self):
        path = Path(tempfile.gettempdir()) / "tan-isolated-test.db"
        target = resolve_database_target(
            db_path=path,
            environment="test",
            environ={
                "TAN_ENV": "test",
                "DATABASE_URL": "postgresql://prod-user@prod.example/neon",
            },
        )
        self.assertEqual(target.backend, "sqlite")
        self.assertEqual(target.sqlite_path, path.resolve())

    def test_test_environment_rejects_production_identity(self):
        url = "postgresql://same-user@localhost:5432/same-db"
        environ = {
            "TAN_ENV": "test",
            "TEST_DATABASE_URL": url,
            "DATABASE_URL": url,
            "TAN_TEST_DATABASE_HOST": "localhost",
            "TAN_ALLOW_TEST_DATABASE": "CONFIRM_DISPOSABLE_TEST_DATABASE",
        }
        with self.assertRaisesRegex(ValueError, "identidade do banco de produção"):
            resolve_database_target(
                database_url=url,
                environment="test",
                environ=environ,
            )

    def test_test_environment_rejects_remote_postgres_and_implicit_fallback(self):
        remote_url = "postgresql://test-user@db.example/test_db"
        environ = {
            "TAN_ENV": "test",
            "TEST_DATABASE_URL": remote_url,
            "TAN_TEST_DATABASE_HOST": "db.example",
            "TAN_ALLOW_TEST_DATABASE": "CONFIRM_DISPOSABLE_TEST_DATABASE",
        }
        with self.assertRaisesRegex(ValueError, "servidor PostgreSQL local"):
            resolve_database_target(
                database_url=remote_url,
                environment="test",
                environ=environ,
            )
        with self.assertRaisesRegex(ValueError, "db_path temporário"):
            resolve_database_target(
                environment="test",
                environ={"TAN_ENV": "test", "DATABASE_URL": remote_url},
            )

    def test_test_sqlite_path_must_be_inside_system_temp(self):
        project_database = Path(__file__).resolve().parents[1] / "data" / "tan-test.db"
        with self.assertRaisesRegex(ValueError, "diretório temporário"):
            resolve_database_target(
                db_path=project_database,
                environment="test",
                environ={"TAN_ENV": "test"},
            )

    def test_test_postgres_requires_local_host_and_explicit_authorization(self):
        url = "postgresql://tan_test_user:secret@localhost:5432/tan_test_unique"
        environ = {
            "TAN_ENV": "test",
            "TEST_DATABASE_URL": url,
            "TAN_TEST_DATABASE_HOST": "localhost",
            "TAN_ALLOW_TEST_DATABASE": "CONFIRM_DISPOSABLE_TEST_DATABASE",
            "DATABASE_URL": "postgresql://prod_user@production.example/neon",
        }
        target = resolve_database_target(
            database_url=url,
            environment="test",
            environ=environ,
        )
        self.assertEqual(target.backend, "postgresql")
        self.assertEqual(target.url, url)

    def test_conflicting_explicit_targets_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "nunca ambos"):
            resolve_database_target(
                db_path=Path(tempfile.gettempdir()) / "tan.db",
                database_url="sqlite:///C:/temp/other.db",
                environment="test",
                environ={"TAN_ENV": "test"},
            )

    def test_development_rejects_remote_postgres(self):
        with self.assertRaisesRegex(ValueError, "bloqueada em development"):
            resolve_database_target(
                environment="development",
                environ={
                    "TAN_ENV": "development",
                    "DATABASE_URL": "postgresql://prod-user@db.example/neon",
                },
            )

    def test_development_rejects_conflicting_sqlite_settings(self):
        with self.assertRaisesRegex(ValueError, "somente uma"):
            resolve_database_target(
                environment="development",
                environ={
                    "TAN_ENV": "development",
                    "DATABASE_URL": "sqlite:///C:/data/one.db",
                    "DB_PATH": "C:/data/two.db",
                },
            )

    def test_production_requires_postgres_url_and_no_sqlite_fallback(self):
        with self.assertRaisesRegex(ValueError, "exige DATABASE_URL PostgreSQL"):
            resolve_database_target(
                environment="production",
                environ={"TAN_ENV": "production"},
            )


class TestDatabaseManagerProductionSafety(unittest.TestCase):
    def test_production_engine_defaults_to_read_only_without_schema_creation(self):
        url = "postgresql://user@db.example/neon"
        with patch.dict(
            os.environ,
            {
                "TAN_ENV": "production",
                "DATABASE_URL": url,
                "TAN_ALLOW_PRODUCTION_READS": "CONFIRM_PRODUCTION_READ_ONLY",
            },
            clear=True,
        ), patch("coleta.db.create_engine") as create_engine:
            db = DatabaseManager(validate_schema=False)
        self.assertTrue(db.is_postgres)
        create_engine.assert_called_once()
        self.assertEqual(
            create_engine.call_args.kwargs["connect_args"],
            {"options": "-c default_transaction_read_only=on"},
        )

    def test_production_manager_never_initializes_schema(self):
        with patch.dict(
            os.environ,
            {
                "TAN_ENV": "production",
                "DATABASE_URL": "postgresql://user@db.example/neon",
                "TAN_ALLOW_PRODUCTION_READS": "CONFIRM_PRODUCTION_READ_ONLY",
            },
            clear=True,
        ), patch("coleta.db.create_engine"):
            db = DatabaseManager(validate_schema=False)
            with self.assertRaisesRegex(RuntimeError, "DDL automático foi removido"):
                db.inicializar_banco()

    def test_read_only_sqlite_manager_rejects_writes(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "readonly.db"
            migrate_sqlite_schema(path)
            initialized_db = DatabaseManager(db_path=path)
            db = DatabaseManager(db_path=path, read_only=True)
            connection = db.get_connection()
            if not isinstance(connection, sqlite3.Connection):
                raise AssertionError("Expected SQLite connection.")
            conn = connection
            try:
                self.assertEqual(conn.execute("SELECT COUNT(*) FROM artigos").fetchone()[0], 0)
                with self.assertRaisesRegex(sqlite3.OperationalError, "readonly"):
                    conn.execute(
                        """
                        INSERT INTO artigos (
                            portal_nome, url, titulo, corpo_texto, criado_em
                        ) VALUES ('Portal', 'https://example.test/a', 'Título', 'Texto', '2026-01-01')
                        """
                    )
            finally:
                conn.close()
                del db
                del initialized_db
                gc.collect()


class TestScriptImportAndAuthorization(unittest.TestCase):
    def test_migration_status_requires_read_authorization_not_write_authorization(self):
        from coleta.migrations.__main__ import _require_production_read

        with patch.dict(
            os.environ,
            {"TAN_ALLOW_PRODUCTION_WRITES": "CONFIRM_PRODUCTION_WRITES"},
            clear=True,
        ):
            with self.assertRaisesRegex(RuntimeError, "TAN_ALLOW_PRODUCTION_READS"):
                _require_production_read()

    def test_database_scripts_import_without_connecting(self):
        modules = (
            "scripts.aplicar_schema_incremental_neon",
            "scripts.auditar_neon_direto",
            "scripts.auditar_sqlite",
            "scripts.backup_registros_teste_neon",
            "scripts.checar_sequence_neon",
            "scripts.check_seq",
            "scripts.comparar_dados",
            "scripts.limpar_registros_teste_neon",
            "scripts.migrar_sqlite_postgres",
            "scripts.testar_insert_neon",
        )
        with patch("psycopg.connect") as connect, patch(
            "sqlalchemy.create_engine"
        ) as create_engine, patch("sqlite3.connect") as sqlite_connect:
            for name in modules:
                importlib.reload(importlib.import_module(name))
        connect.assert_not_called()
        create_engine.assert_not_called()
        sqlite_connect.assert_not_called()

    def test_write_scripts_require_authorization_before_connecting(self):
        cases = (
            ("scripts.aplicar_schema_incremental_neon", []),
            ("scripts.backup_registros_teste_neon", []),
            ("scripts.limpar_registros_teste_neon", []),
            ("scripts.testar_insert_neon", []),
            ("scripts.injetar_historico", [
                "--db-path",
                str(Path(tempfile.gettempdir()) / "tan-script-test.db"),
                "--confirm-injection",
            ]),
            ("scripts.validacao_carga_nlp", [
                "--db-path",
                str(Path(tempfile.gettempdir()) / "tan-script-test.db"),
                "--apply",
            ]),
        )
        with patch("psycopg.connect") as connect, patch(
            "sqlalchemy.create_engine"
        ) as create_engine, patch("coleta.db.DatabaseManager") as manager:
            for module_name, args in cases:
                module = importlib.import_module(module_name)
                self.assertEqual(module.main(args), 2)
        connect.assert_not_called()
        create_engine.assert_not_called()
        manager.assert_not_called()


if __name__ == "__main__":
    unittest.main()
