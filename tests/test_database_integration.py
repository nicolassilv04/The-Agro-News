import os
import gc
import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4
from unittest.mock import patch

from coleta.db import DatabaseManager
from coleta.migrations.runner import MigrationRunner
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
    def test_postgres_schema_and_persistence_operations(self):
        migrate_test_postgres_schema(os.environ["TEST_DATABASE_URL"])
        db = DatabaseManager(database_url=os.environ["TEST_DATABASE_URL"])
        article_url = f"https://example.test/pg-{uuid4().hex}"
        rollback_url = f"https://example.test/rollback-{uuid4().hex}"
        edition_date = f"test-{uuid4().hex}"
        execution_id = None
        try:
            if db.engine is None:
                self.fail("DatabaseManager não criou um engine PostgreSQL.")
            migration_runner = MigrationRunner(db.engine, "postgresql")
            self.assertEqual(migration_runner.upgrade(), [])
            self.assertEqual(migration_runner.check()["current_version"], 2)

            self.assertTrue(
                db.inserir_artigo(
                    "Teste",
                    article_url,
                    "Título PostgreSQL",
                    "Lead",
                    "Corpo",
                )
            )
            self.assertFalse(
                db.inserir_artigo(
                    "Teste",
                    article_url,
                    "Título duplicado",
                    "Lead",
                    "Corpo",
                )
            )
            self.assertTrue(db.url_existe(article_url))
            with db.get_connection() as conn:
                article_row = conn.execute(
                    "SELECT id FROM artigos WHERE url = ?;",
                    (article_url,),
                ).fetchone()
            if article_row is None:
                self.fail("O artigo recém-inserido não foi encontrado.")
            article_id = article_row["id"]

            db.salvar_texto_final(article_id, "Texto final")
            db.atualizar_cluster_id(article_id, "cluster-pg-test")
            updated_article = db.obter_artigo_por_id(article_id)
            if updated_article is None:
                self.fail("O artigo atualizado não foi encontrado.")
            self.assertEqual(updated_article["texto_final"], "Texto final")
            self.assertEqual(updated_article["cluster_id"], "cluster-pg-test")

            edition_id = db.salvar_edicao(
                data_edicao=edition_date,
                conteudo_json={"topicos": [{"artigo_central_id": article_id}]},
            )
            self.assertGreater(edition_id, 0)
            edition = db.obter_edicao_por_data(edition_date)
            if edition is None:
                self.fail("A edição recém-inserida não foi encontrada.")
            self.assertEqual(
                edition["conteudo_json"],
                {"topicos": [{"artigo_central_id": article_id}]},
            )

            db.salvar_edicao_diaria(
                data_edicao=edition_date,
                stories=[
                    {
                        "posicao": 1,
                        "cluster_id": "cluster-pg-test",
                        "artigo_central_id": article_id,
                        "macro_tema": "Teste",
                        "score": 10.0,
                    },
                    {
                        "posicao": 2,
                        "cluster_id": "cluster-pg-test-2",
                        "artigo_central_id": article_id,
                        "macro_tema": "Teste 2",
                        "score": 9.0,
                    },
                ],
            )
            db.salvar_edicao_diaria(
                data_edicao=edition_date,
                stories=[
                    {
                        "posicao": 1,
                        "cluster_id": "cluster-pg-test",
                        "artigo_central_id": article_id,
                        "macro_tema": "Teste atualizado",
                        "score": 11.0,
                    }
                ],
            )
            stories = db.obter_edicao_diaria(edition_date)
            self.assertEqual(len(stories), 2)
            self.assertEqual(stories[0]["macro_tema"], "Teste atualizado")

            db.sincronizar_aprovacao_edicao(edition_date)
            approved_edition = db.obter_edicao_por_data(edition_date)
            if approved_edition is None:
                self.fail("A edição aprovada não foi encontrada.")
            self.assertEqual(approved_edition["status"], "aprovado_curador")
            self.assertEqual(db.obter_edicao_diaria(edition_date)[0]["aprovado"], 1)
            approved_article = db.obter_artigo_por_id(article_id)
            if approved_article is None:
                self.fail("O artigo aprovado não foi encontrado.")
            self.assertEqual(approved_article["aprovado_curador"], 1)

            now = datetime.now(timezone.utc)
            execution_id = db.registrar_execucao(
                inicio_em=now,
                fim_em=now,
                status="sucesso",
                total_encontradas=2,
                total_novas=1,
                total_ignoradas=1,
                total_erros=0,
                detalhes={"fixture": "postgres-integration"},
            )
            self.assertGreater(execution_id, 0)
            with db.get_connection() as conn:
                details = conn.execute(
                    "SELECT detalhes_json FROM coleta_execucoes WHERE id = ?;",
                    (execution_id,),
                ).fetchone()
            if details is None:
                self.fail("O registro de execução não foi encontrado.")
            self.assertEqual(
                json.loads(details["detalhes_json"]),
                {"fixture": "postgres-integration"},
            )

            with self.assertRaisesRegex(RuntimeError, "rollback probe"):
                with db.get_connection() as conn:
                    conn.execute(
                        """
                        INSERT INTO artigos (portal_nome, url, titulo, corpo_texto, criado_em)
                        VALUES (?, ?, ?, ?, ?);
                        """,
                        (
                            "Teste",
                            rollback_url,
                            "Artigo revertido",
                            "Corpo",
                            now.isoformat(),
                        ),
                    )
                    raise RuntimeError("rollback probe")
            self.assertFalse(db.url_existe(rollback_url))
        finally:
            try:
                with db.get_connection() as conn:
                    conn.execute(
                        "DELETE FROM edicao_diaria WHERE data_edicao = ?;",
                        (edition_date,),
                    )
                    conn.execute(
                        "DELETE FROM edicoes WHERE data_edicao = ?;",
                        (edition_date,),
                    )
                    if execution_id is not None:
                        conn.execute(
                            "DELETE FROM coleta_execucoes WHERE id = ?;",
                            (execution_id,),
                        )
                    conn.execute("DELETE FROM artigos WHERE url = ?;", (article_url,))
                    conn.commit()
            finally:
                db.close()


if __name__ == "__main__":
    unittest.main()
