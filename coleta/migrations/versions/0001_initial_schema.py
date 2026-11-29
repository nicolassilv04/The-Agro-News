"""Initial canonical schema for SQLite and PostgreSQL."""

from __future__ import annotations

from typing import Any


VERSION = 1
MIGRATION_ID = "0001_initial_schema"
DESCRIPTION = "Create the initial editorial persistence schema"
DEPENDS_ON = None
SUPPORTED_BACKENDS = frozenset({"sqlite", "postgresql"})


def _column(
    name: str,
    sqlite_type: str,
    postgres_type: str,
    nullable: bool = True,
    default: str | None = None,
    identity: bool = False,
) -> dict[str, Any]:
    return {
        "name": name,
        "sqlite_type": sqlite_type,
        "postgres_type": postgres_type,
        "nullable": nullable,
        "default": default,
        "identity": identity,
    }


EXPECTED_SCHEMA = {
    "artigos": {
        "columns": [
            _column("id", "INTEGER", "BIGINT", False, identity=True),
            _column("portal_nome", "TEXT", "TEXT", False),
            _column("url", "TEXT", "TEXT", False),
            _column("titulo", "TEXT", "TEXT", False),
            _column("lead", "TEXT", "TEXT"),
            _column("corpo_texto", "TEXT", "TEXT", False),
            _column("publicado_em", "TEXT", "TIMESTAMP WITH TIME ZONE"),
            _column("categoria", "TEXT", "TEXT", default="'geral'"),
            _column("idioma", "TEXT", "TEXT", default="'pt'"),
            _column("processado_status", "TEXT", "TEXT", default="'pendente'"),
            _column("criado_em", "TEXT", "TIMESTAMP WITH TIME ZONE", False),
            _column("cluster_id", "TEXT", "TEXT"),
            _column("sentimento", "TEXT", "TEXT"),
            _column("intensidade_sentimento", "INTEGER", "INTEGER"),
            _column("justificativa_sentimento", "TEXT", "TEXT"),
            _column("embedding_json", "TEXT", "TEXT"),
            _column("texto_final", "TEXT", "TEXT"),
            _column("polymarket_pergunta", "TEXT", "TEXT"),
            _column("polymarket_prob_sim", "INTEGER", "INTEGER"),
            _column("polymarket_prob_nao", "INTEGER", "INTEGER"),
            _column("polymarket_gatilho", "TEXT", "TEXT"),
            _column("polymarket_prazo_dias", "INTEGER", "INTEGER"),
            _column("macro_tema", "TEXT", "TEXT"),
            _column("aprovado_curador", "INTEGER", "INTEGER", default="0"),
            _column("ner_termos", "TEXT", "TEXT"),
            _column("ner_categorias", "TEXT", "TEXT"),
            _column("ner_tem_estrategico", "INTEGER", "INTEGER", default="0"),
        ],
        "primary_key": ("id",),
        "unique_constraints": (("url",),),
        "indexes": {
            "idx_artigos_cluster_id": ("cluster_id",),
            "idx_artigos_processado": ("processado_status",),
            "idx_artigos_publicado": ("publicado_em",),
            "idx_artigos_url": ("url",),
            "idx_artigos_categoria": ("categoria",),
            "idx_artigos_criado_em": ("criado_em",),
        },
        "foreign_keys": (),
        "checks": (),
    },
    "coleta_execucoes": {
        "columns": [
            _column("id", "INTEGER", "BIGINT", False, identity=True),
            _column("inicio_em", "TEXT", "TEXT", False),
            _column("fim_em", "TEXT", "TEXT", False),
            _column("duracao_segundos", "REAL", "DOUBLE PRECISION", False),
            _column("status", "TEXT", "TEXT", False),
            _column("total_encontradas", "INTEGER", "INTEGER", False, "0"),
            _column("total_novas", "INTEGER", "INTEGER", False, "0"),
            _column("total_ignoradas", "INTEGER", "INTEGER", False, "0"),
            _column("total_erros", "INTEGER", "INTEGER", False, "0"),
            _column("detalhes_json", "TEXT", "TEXT"),
        ],
        "primary_key": ("id",),
        "unique_constraints": (),
        "indexes": {},
        "foreign_keys": (),
        "checks": (),
    },
    "monitor_execucoes": {
        "columns": [
            _column("id", "INTEGER", "BIGINT", False, identity=True),
            _column("verificado_em", "TEXT", "TEXT", False),
            _column("total_portais", "INTEGER", "INTEGER", False),
            _column("portais_inativos", "INTEGER", "INTEGER", False),
            _column("portais_inativos_nomes", "TEXT", "TEXT"),
            _column("alerta_enviado_telegram", "INTEGER", "INTEGER", default="0"),
            _column("alerta_enviado_discord", "INTEGER", "INTEGER", default="0"),
        ],
        "primary_key": ("id",),
        "unique_constraints": (),
        "indexes": {},
        "foreign_keys": (),
        "checks": (),
    },
    "edicoes": {
        "columns": [
            _column("id", "INTEGER", "BIGINT", False, identity=True),
            _column("data_edicao", "TEXT", "TEXT", False),
            _column(
                "status",
                "TEXT",
                "TEXT",
                False,
                "'aguardando_aprovacao_curador'",
            ),
            _column("titulo", "TEXT", "TEXT"),
            _column("resumo", "TEXT", "TEXT"),
            _column("conteudo_json", "TEXT", "TEXT", False),
            _column("html_newsletter", "TEXT", "TEXT"),
            _column("criado_em", "TEXT", "TEXT", False),
            _column("atualizado_em", "TEXT", "TEXT"),
        ],
        "primary_key": ("id",),
        "unique_constraints": (),
        "indexes": {
            "idx_edicoes_data": ("data_edicao",),
            "idx_edicoes_status": ("status",),
        },
        "foreign_keys": (),
        "checks": (),
    },
    "edicao_diaria": {
        "columns": [
            _column("id", "INTEGER", "BIGINT", False, identity=True),
            _column("data_edicao", "TEXT", "TEXT", False),
            _column("posicao", "INTEGER", "INTEGER", False),
            _column("cluster_id", "TEXT", "TEXT", False),
            _column("artigo_central_id", "INTEGER", "BIGINT"),
            _column("macro_tema", "TEXT", "TEXT", False),
            _column("score", "REAL", "DOUBLE PRECISION", False),
            _column("aprovado", "INTEGER", "INTEGER", False, "0"),
            _column("criado_em", "TEXT", "TEXT", False),
        ],
        "primary_key": ("id",),
        "unique_constraints": (("data_edicao", "posicao"),),
        "indexes": {
            "idx_edicao_data": ("data_edicao",),
        },
        "foreign_keys": (),
        "checks": (),
    },
}


def upgrade(connection: Any, backend: str) -> None:
    if backend not in SUPPORTED_BACKENDS:
        raise ValueError(f"Backend não suportado: {backend}")

    if backend == "sqlite":
        statements = (
            """
            CREATE TABLE artigos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                portal_nome TEXT NOT NULL,
                url TEXT NOT NULL UNIQUE,
                titulo TEXT NOT NULL,
                lead TEXT,
                corpo_texto TEXT NOT NULL,
                publicado_em TEXT,
                categoria TEXT DEFAULT 'geral',
                idioma TEXT DEFAULT 'pt',
                processado_status TEXT DEFAULT 'pendente',
                criado_em TEXT NOT NULL,
                cluster_id TEXT,
                sentimento TEXT,
                intensidade_sentimento INTEGER,
                justificativa_sentimento TEXT,
                embedding_json TEXT,
                texto_final TEXT,
                polymarket_pergunta TEXT,
                polymarket_prob_sim INTEGER,
                polymarket_prob_nao INTEGER,
                polymarket_gatilho TEXT,
                polymarket_prazo_dias INTEGER,
                macro_tema TEXT,
                aprovado_curador INTEGER DEFAULT 0,
                ner_termos TEXT,
                ner_categorias TEXT,
                ner_tem_estrategico INTEGER DEFAULT 0
            )
            """,
            """
            CREATE TABLE coleta_execucoes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                inicio_em TEXT NOT NULL,
                fim_em TEXT NOT NULL,
                duracao_segundos REAL NOT NULL,
                status TEXT NOT NULL,
                total_encontradas INTEGER NOT NULL DEFAULT 0,
                total_novas INTEGER NOT NULL DEFAULT 0,
                total_ignoradas INTEGER NOT NULL DEFAULT 0,
                total_erros INTEGER NOT NULL DEFAULT 0,
                detalhes_json TEXT
            )
            """,
            """
            CREATE TABLE monitor_execucoes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                verificado_em TEXT NOT NULL,
                total_portais INTEGER NOT NULL,
                portais_inativos INTEGER NOT NULL,
                portais_inativos_nomes TEXT,
                alerta_enviado_telegram INTEGER DEFAULT 0,
                alerta_enviado_discord INTEGER DEFAULT 0
            )
            """,
            """
            CREATE TABLE edicoes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                data_edicao TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'aguardando_aprovacao_curador',
                titulo TEXT,
                resumo TEXT,
                conteudo_json TEXT NOT NULL,
                html_newsletter TEXT,
                criado_em TEXT NOT NULL,
                atualizado_em TEXT
            )
            """,
            """
            CREATE TABLE edicao_diaria (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                data_edicao TEXT NOT NULL,
                posicao INTEGER NOT NULL,
                cluster_id TEXT NOT NULL,
                artigo_central_id INTEGER,
                macro_tema TEXT NOT NULL,
                score REAL NOT NULL,
                aprovado INTEGER NOT NULL DEFAULT 0,
                criado_em TEXT NOT NULL,
                CONSTRAINT uq_edicao_diaria_data_pos
                    UNIQUE(data_edicao, posicao)
            )
            """,
        )
    else:
        statements = (
            """
            CREATE TABLE artigos (
                id BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
                portal_nome TEXT NOT NULL,
                url TEXT NOT NULL UNIQUE,
                titulo TEXT NOT NULL,
                lead TEXT,
                corpo_texto TEXT NOT NULL,
                publicado_em TIMESTAMPTZ,
                categoria TEXT DEFAULT 'geral',
                idioma TEXT DEFAULT 'pt',
                processado_status TEXT DEFAULT 'pendente',
                criado_em TIMESTAMPTZ NOT NULL,
                cluster_id TEXT,
                sentimento TEXT,
                intensidade_sentimento INTEGER,
                justificativa_sentimento TEXT,
                embedding_json TEXT,
                texto_final TEXT,
                polymarket_pergunta TEXT,
                polymarket_prob_sim INTEGER,
                polymarket_prob_nao INTEGER,
                polymarket_gatilho TEXT,
                polymarket_prazo_dias INTEGER,
                macro_tema TEXT,
                aprovado_curador INTEGER DEFAULT 0,
                ner_termos TEXT,
                ner_categorias TEXT,
                ner_tem_estrategico INTEGER DEFAULT 0
            )
            """,
            """
            CREATE TABLE coleta_execucoes (
                id BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
                inicio_em TEXT NOT NULL,
                fim_em TEXT NOT NULL,
                duracao_segundos DOUBLE PRECISION NOT NULL,
                status TEXT NOT NULL,
                total_encontradas INTEGER NOT NULL DEFAULT 0,
                total_novas INTEGER NOT NULL DEFAULT 0,
                total_ignoradas INTEGER NOT NULL DEFAULT 0,
                total_erros INTEGER NOT NULL DEFAULT 0,
                detalhes_json TEXT
            )
            """,
            """
            CREATE TABLE monitor_execucoes (
                id BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
                verificado_em TEXT NOT NULL,
                total_portais INTEGER NOT NULL,
                portais_inativos INTEGER NOT NULL,
                portais_inativos_nomes TEXT,
                alerta_enviado_telegram INTEGER DEFAULT 0,
                alerta_enviado_discord INTEGER DEFAULT 0
            )
            """,
            """
            CREATE TABLE edicoes (
                id BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
                data_edicao TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'aguardando_aprovacao_curador',
                titulo TEXT,
                resumo TEXT,
                conteudo_json TEXT NOT NULL,
                html_newsletter TEXT,
                criado_em TEXT NOT NULL,
                atualizado_em TEXT
            )
            """,
            """
            CREATE TABLE edicao_diaria (
                id BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
                data_edicao TEXT NOT NULL,
                posicao INTEGER NOT NULL,
                cluster_id TEXT NOT NULL,
                artigo_central_id BIGINT,
                macro_tema TEXT NOT NULL,
                score DOUBLE PRECISION NOT NULL,
                aprovado INTEGER NOT NULL DEFAULT 0,
                criado_em TEXT NOT NULL,
                CONSTRAINT uq_edicao_diaria_data_pos
                    UNIQUE(data_edicao, posicao)
            )
            """,
        )

    for statement in statements:
        connection.exec_driver_sql(statement)
    for table_name, table in EXPECTED_SCHEMA.items():
        for index_name, columns in table["indexes"].items():
            column_list = ", ".join(columns)
            connection.exec_driver_sql(
                f"CREATE INDEX {index_name} ON {table_name} ({column_list})"
            )


