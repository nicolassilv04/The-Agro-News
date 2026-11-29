import importlib
import gc
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from coleta.config import resolve_database_target
from coleta.config import require_production_pipeline_authorization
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

    def test_production_target_is_pinned_and_requires_tls(self):
        target = resolve_database_target(
            environment="production",
            environ={
                "TAN_ENV": "production",
                "DATABASE_URL": "postgresql://user:secret@db.example/neon",
                "TAN_EXPECTED_PRODUCTION_HOST": "db.example",
                "TAN_EXPECTED_PRODUCTION_DATABASE": "neon",
            },
        )
        self.assertIn("sslmode=require", target.url)

    def test_production_rejects_mismatched_target_and_disabled_tls(self):
        common = {
            "TAN_ENV": "production",
            "TAN_EXPECTED_PRODUCTION_HOST": "db.example",
            "TAN_EXPECTED_PRODUCTION_DATABASE": "neon",
        }
        with self.assertRaisesRegex(ValueError, "não corresponde"):
            resolve_database_target(
                environment="production",
                environ={
                    **common,
                    "DATABASE_URL": "postgresql://user@other.example/neon",
                },
            )
        with self.assertRaisesRegex(ValueError, "sslmode"):
            resolve_database_target(
                environment="production",
                environ={
                    **common,
                    "DATABASE_URL": "postgresql://user@db.example/neon?sslmode=disable",
                },
            )


class TestDatabaseManagerProductionSafety(unittest.TestCase):
    def test_production_engine_defaults_to_read_only_without_schema_creation(self):
        url = "postgresql://user@db.example/neon"
        with patch.dict(
            os.environ,
            {
                "TAN_ENV": "production",
                "DATABASE_URL": url,
                "TAN_EXPECTED_PRODUCTION_HOST": "db.example",
                "TAN_EXPECTED_PRODUCTION_DATABASE": "neon",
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
                "TAN_EXPECTED_PRODUCTION_HOST": "db.example",
                "TAN_EXPECTED_PRODUCTION_DATABASE": "neon",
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


class TestProductionPipelineAuthorization(unittest.TestCase):
    def test_production_pipeline_requires_both_write_and_pipeline_grants(self):
        with patch.dict(os.environ, {"TAN_ENV": "production"}, clear=True):
            with self.assertRaisesRegex(RuntimeError, "TAN_ALLOW_PRODUCTION_WRITES"):
                require_production_pipeline_authorization()

        with patch.dict(
            os.environ,
            {
                "TAN_ENV": "production",
                "TAN_ALLOW_PRODUCTION_WRITES": "CONFIRM_PRODUCTION_WRITES",
            },
            clear=True,
        ):
            with self.assertRaisesRegex(RuntimeError, "TAN_ALLOW_PRODUCTION_PIPELINE"):
                require_production_pipeline_authorization()

        with patch.dict(
            os.environ,
            {
                "TAN_ENV": "production",
                "TAN_ALLOW_PRODUCTION_WRITES": "CONFIRM_PRODUCTION_WRITES",
                "TAN_ALLOW_PRODUCTION_PIPELINE": "CONFIRM_PRODUCTION_PIPELINE",
            },
            clear=True,
        ):
            require_production_pipeline_authorization()


class TestEmailProviderSafety(unittest.TestCase):
    def test_test_environment_forces_simulation_and_does_not_load_dotenv(self):
        from analise.email_service import EmailService

        with patch.dict(
            os.environ,
            {
                "TAN_ENV": "test",
                "EMAIL_PROVIDER": "sendgrid",
                "SENDGRID_API_KEY": "test-only-placeholder",
            },
            clear=True,
        ), patch("analise.email_service.load_dotenv") as load_dotenv, patch(
            "analise.email_service.requests.post"
        ) as post:
            service = EmailService()
            result = service.enviar_email("subject", "<p>body</p>", ["test@example.invalid"])

        self.assertEqual(service.provider, "simulado")
        self.assertIsNone(service.sendgrid_api_key)
        self.assertEqual(result["provedor"], "simulado (dry-run)")
        load_dotenv.assert_not_called()
        post.assert_not_called()

    def test_test_environment_rejects_explicit_real_provider(self):
        from analise.email_service import EmailService

        with patch.dict(os.environ, {"TAN_ENV": "test"}, clear=True), patch(
            "analise.email_service.load_dotenv"
        ):
            with self.assertRaisesRegex(RuntimeError, "só podem usar"):
                EmailService(provider="resend", resend_api_key="test-only-placeholder")

    def test_production_email_requires_dedicated_grant_before_network_call(self):
        from analise.email_service import EmailService

        with patch.dict(
            os.environ,
            {
                "TAN_ENV": "production",
                "EMAIL_PROVIDER": "resend",
                "RESEND_API_KEY": "test-only-placeholder",
            },
            clear=True,
        ), patch("analise.email_service.load_dotenv"), patch(
            "analise.email_service.requests.post"
        ) as post:
            service = EmailService()
            with self.assertRaisesRegex(RuntimeError, "TAN_ALLOW_PRODUCTION_EMAILS"):
                service.enviar_email("subject", "<p>body</p>", ["test@example.invalid"])
        post.assert_not_called()

    def test_production_does_not_fall_back_to_simulation_without_provider(self):
        from analise.email_service import EmailService

        with patch.dict(os.environ, {"TAN_ENV": "production"}, clear=True), patch(
            "analise.email_service.load_dotenv"
        ):
            with self.assertRaisesRegex(RuntimeError, "EMAIL_PROVIDER"):
                EmailService()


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

    def test_migration_dry_run_rejects_execute_before_connecting(self):
        from scripts.migrar_sqlite_postgres import main

        with patch("psycopg.connect") as connect:
            self.assertEqual(main(["--dry-run", "--execute"]), 2)
        connect.assert_not_called()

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


class TestSQLitePostgresMigrationPlan(unittest.TestCase):
    def setUp(self):
        from scripts.migrar_sqlite_postgres import (
            ARTICLE_COLUMNS,
            DAILY_COLUMNS,
            EDITION_COLUMNS,
        )

        self.columns = {
            "artigos": set(ARTICLE_COLUMNS) | {"id"},
            "edicoes": set(EDITION_COLUMNS) | {"id"},
            "edicao_diaria": set(DAILY_COLUMNS) | {"id"},
        }

    def test_url_normalization_removes_tracking_but_keeps_content_parameters(self):
        from scripts.migrar_sqlite_postgres import normalizar_url

        actual = normalizar_url(
            "HTTPS://PORTAL.EXAMPLE:443/noticia/?utm_source=mail&source=wire&b=2&a=1#top"
        )

        self.assertEqual(
            actual,
            "https://portal.example/noticia?a=1&b=2&source=wire",
        )

    def test_projected_id_ranges_compact_only_consecutive_pairs(self):
        from scripts.migrar_sqlite_postgres import _intervalo_mapeamentos

        self.assertEqual(
            _intervalo_mapeamentos({1: 77, 2: 78, 4: 90, 5: 91, 6: None}),
            ["1-2 -> 77-78", "4-5 -> 90-91"],
        )

    def test_neon_required_and_check_constraints_block_invalid_source_values(self):
        from scripts.migrar_sqlite_postgres import construir_plano

        artigo = {
            "id": 1,
            "portal_nome": "Portal",
            "url": "https://portal.example/artigo",
            "titulo": "Artigo",
            "corpo_texto": "Texto de notícia suficientemente extenso.",
            "criado_em": "2026-11-26T05:00:00",
            "processado_status": "status-invalido",
        }
        snapshot = {
            "columns": self.columns,
            "column_metadata": {
                "artigos": {
                    "processado_status": {"nullable": False},
                }
            },
            "processado_status_allowed": ["pendente", "processado", "erro"],
            "artigos": [],
            "edicoes": [],
            "edicao_diaria": [],
        }

        plan = construir_plano([artigo], [], [], snapshot)

        self.assertTrue(
            any("não permitido pelo CHECK" in conflito for conflito in plan["conflitos"])
        )

    def test_same_date_editions_are_only_deduplicated_when_content_matches(self):
        from scripts.migrar_sqlite_postgres import construir_plano

        first = {
            "id": 1,
            "data_edicao": "2026-11-26",
            "status": "aprovado",
            "titulo": "Edição A",
            "resumo": "Resumo A",
            "conteudo_json": '{"topicos": 5}',
            "html_newsletter": "<p>A</p>",
            "criado_em": "2026-11-26T05:00:00",
            "atualizado_em": None,
        }
        second = {
            **first,
            "id": 2,
            "status": "aguardando_aprovacao_curador",
            "titulo": "Edição B",
            "resumo": "Resumo B",
            "conteudo_json": '{"topicos": 4}',
        }
        snapshot = {
            "columns": self.columns,
            "artigos": [],
            "edicoes": [{"id": 9, **{key: value for key, value in first.items() if key != "id"}}],
            "edicao_diaria": [],
        }

        plan = construir_plano([], [first, second], [], snapshot)

        self.assertFalse(plan["conflitos"])
        self.assertEqual(plan["edicoes_existentes"], 1)
        self.assertEqual(len(plan["edicoes_planejadas"]), 1)
        self.assertEqual(plan["edicoes_planejadas"][0]["edicao"]["id"], 2)

    def test_normalized_url_maps_article_ids_and_daily_relationships(self):
        from scripts.migrar_sqlite_postgres import construir_plano

        corpo = "notícia apurada " * 12
        artigo_sqlite = {
            "id": 1,
            "portal_nome": "Portal",
            "url": "https://portal.example/noticia/?utm_source=boletim",
            "titulo": "Notícia do agro",
            "corpo_texto": corpo,
            "criado_em": "2026-11-26T05:00:00",
        }
        artigo_neon = {
            "id": 51,
            "portal_nome": "Portal",
            "url": "https://portal.example/noticia",
            "titulo": "Notícia do agro",
            "corpo_texto": corpo,
            "criado_em": "2026-11-26T05:00:00",
        }
        diaria_sqlite = {
            "id": 1,
            "data_edicao": "2026-11-26",
            "posicao": 1,
            "cluster_id": "cluster-1",
            "artigo_central_id": 1,
            "macro_tema": "Mercado",
            "score": 10.0,
            "aprovado": 0,
            "criado_em": "2026-11-26T05:00:00",
        }
        diaria_neon = {
            **diaria_sqlite,
            "id": 7,
            "artigo_central_id": 51,
        }
        snapshot = {
            "columns": self.columns,
            "artigos": [artigo_neon],
            "edicoes": [],
            "edicao_diaria": [diaria_neon],
        }

        plan = construir_plano(
            [artigo_sqlite],
            [],
            [diaria_sqlite],
            snapshot,
        )

        self.assertFalse(plan["conflitos"])
        self.assertEqual(plan["id_map"], {1: 51})
        self.assertEqual(plan["urls_existentes"], 1)
        self.assertEqual(plan["diario_existente"], 1)
        self.assertFalse(plan["diario_planejado"])


if __name__ == "__main__":
    unittest.main()
