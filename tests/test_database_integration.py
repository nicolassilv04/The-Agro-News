import os
import gc
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from coleta.db import DatabaseManager
from tests.db_support import migrate_sqlite_schema, migrate_test_postgres_schema


class TestDatabaseIntegration(unittest.TestCase):
    def test_explicit_sqlite_path_ignores_postgres_environment(self):
        fd, temp_name = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        db_path = Path(temp_name)
        try:
            migrate_sqlite_schema(db_path)
            with patch.dict(
                os.environ,
                {"DATABASE_URL": "postgresql://example.invalid/production"},
                clear=False,
            ):
                db = DatabaseManager(db_path=db_path)
            self.assertTrue(db.is_sqlite)
            self.assertFalse(db.is_postgres)
            self.assertTrue(db_path.exists())
        finally:
            gc.collect()
            db_path.unlink(missing_ok=True)

    def test_sqlite_crud_is_isolated(self):
        fd, temp_name = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        db_path = Path(temp_name)
        try:
            migrate_sqlite_schema(db_path)
            db = DatabaseManager(db_path=db_path)
            url = "https://example.com/auditoria-unica"
            self.assertTrue(
                db.inserir_artigo(
                    "Teste",
                    url,
                    "Título",
                    "Lead",
                    "Corpo",
                )
            )
            self.assertFalse(
                db.inserir_artigo(
                    "Teste",
                    url,
                    "Título duplicado",
                    "Lead",
                    "Corpo",
                )
            )
            self.assertEqual(db.obter_estatisticas()["total_artigos"], 1)
        finally:
            gc.collect()
            db_path.unlink(missing_ok=True)


@unittest.skipUnless(
    os.getenv("TEST_DATABASE_URL"),
    "Requer TEST_DATABASE_URL apontando para um banco PostgreSQL descartável",
)
class TestPostgresIntegration(unittest.TestCase):
    def test_postgres_read_write_in_isolated_database(self):
        migrate_test_postgres_schema(os.environ["TEST_DATABASE_URL"])
        db = DatabaseManager(database_url=os.environ["TEST_DATABASE_URL"])
        url = "https://example.com/teste-postgres-isolado"
        try:
            self.assertTrue(
                db.inserir_artigo(
                    "Teste",
                    url,
                    "Título PostgreSQL",
                    "Lead",
                    "Corpo",
                )
            )
            self.assertTrue(db.url_existe(url))
        finally:
            with db.get_connection() as conn:
                conn.execute("DELETE FROM artigos WHERE url = ?;", (url,))
                conn.commit()


if __name__ == "__main__":
    unittest.main()
