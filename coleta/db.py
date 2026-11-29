"""
Camada de persistência e banco de dados para o pipeline do The Agro News (TAN).
Suporta transparentemente SQLite local e PostgreSQL (Neon) na nuvem.
Sprint 2 - Dupla A (Cards 8.1 e 8.7 / US-1, US-2, US-7).
Sprint 3 - Suporte a colunas ML: cluster_id, sentimento, intensidade, justificativa, embedding_json.
Sprint 4 - Tabela edicao_diaria para seleção greedy dos 5 stories diários e edicoes.
Adaptação Neon: Arquitetura híbrida com compatibilidade total a SQLite e PostgreSQL.
"""

import os
import json
import sqlite3
import logging
import re
from datetime import datetime, timedelta
from pathlib import Path
from typing import List, Dict, Any, Optional, Set, Union

from sqlalchemy import create_engine, text, inspect
from sqlalchemy.engine import Engine, Connection as SaConnection

from coleta.config import resolve_database_target
from coleta.migrations.runner import MigrationRunner
from coleta.time_utils import elapsed_seconds, serialize_utc, utc_now

logger = logging.getLogger("coleta.db")


class ClosingSQLiteConnection(sqlite3.Connection):
    """SQLite connection that always finalizes its transaction and closes on context exit."""

    def __exit__(self, exc_type, exc_value, traceback):
        try:
            if exc_type is None:
                self.commit()
            else:
                self.rollback()
        finally:
            self.close()
        return False


class DatabaseManager:
    """
    Gerenciador de banco de dados unificado para The Agro News.
    Opera transparentemente com SQLite (desenvolvimento local) ou PostgreSQL (Neon na nuvem).
    Mantém interface Python amigável (dicts e objetos tipo row) e compatibilidade com get_connection().
    """

    def __init__(
        self,
        db_path: Optional[Path] = None,
        database_url: Optional[str] = None,
        *,
        initialize: Optional[bool] = None,
        read_only: bool = False,
        validate_schema: bool = True,
    ):
        if initialize:
            raise RuntimeError(
                "A inicialização de schema não ocorre no DatabaseManager. "
                "Use python -m coleta.migrations upgrade."
            )
        target = resolve_database_target(db_path=db_path, database_url=database_url)
        if target.environment == "production":
            reads_authorized = (
                os.environ.get("TAN_ALLOW_PRODUCTION_READS")
                == "CONFIRM_PRODUCTION_READ_ONLY"
            )
            writes_authorized = (
                os.environ.get("TAN_ALLOW_PRODUCTION_WRITES")
                == "CONFIRM_PRODUCTION_WRITES"
            )
            if not reads_authorized and not writes_authorized:
                raise RuntimeError(
                    "A conexão de produção exige TAN_ALLOW_PRODUCTION_READS "
                    "ou TAN_ALLOW_PRODUCTION_WRITES."
                )

        self.database_url = target.url
        self.environment = target.environment
        self.is_postgres = target.backend == "postgresql"
        self.is_sqlite = target.backend == "sqlite"
        self.read_only = read_only

        if self.is_sqlite:
            sqlite_path = target.sqlite_path
            if sqlite_path is None:
                raise RuntimeError("O destino SQLite não contém um caminho válido.")
            self.db_path = sqlite_path
            self.engine: Optional[Engine] = None
        else:
            self.db_path = None
            if self.database_url.startswith(("postgres://", "postgresql://")):
                self.database_url = self.database_url.replace(
                    "postgres://", "postgresql+psycopg://", 1
                ).replace("postgresql://", "postgresql+psycopg://", 1)
            if "sslmode" not in self.database_url and ("neon.tech" in self.database_url or "aws" in self.database_url):
                sep = "&" if "?" in self.database_url else "?"
                self.database_url = f"{self.database_url}{sep}sslmode=require"

            connect_args = {}
            if (
                read_only
                or (
                    self.environment == "production"
                    and os.environ.get("TAN_ALLOW_PRODUCTION_WRITES")
                    != "CONFIRM_PRODUCTION_WRITES"
                )
            ):
                connect_args["options"] = "-c default_transaction_read_only=on"
            self.engine = create_engine(
                self.database_url,
                pool_pre_ping=True,
                pool_recycle=300,
                connect_args=connect_args,
            )

        if validate_schema:
            self.validar_schema()

    def get_connection(self):
        """
        Retorna um contexto de conexão compatível.
        Para SQLite, retorna sqlite3.Connection configurada (WAL e Row).
        Para PostgreSQL, retorna uma conexão SQLAlchemy com autocommit/transação.
        """
        if self.is_sqlite:
            if self.db_path is None:
                raise RuntimeError("O destino SQLite não contém um caminho válido.")
            if self.read_only:
                conn = sqlite3.connect(
                    f"file:{self.db_path.as_posix()}?mode=ro",
                    uri=True,
                    timeout=30.0,
                    detect_types=sqlite3.PARSE_DECLTYPES,
                    factory=ClosingSQLiteConnection,
                )
            else:
                conn = sqlite3.connect(
                    str(self.db_path),
                    timeout=30.0,
                    detect_types=sqlite3.PARSE_DECLTYPES,
                    factory=ClosingSQLiteConnection,
                )
            conn.row_factory = sqlite3.Row
            if not self.read_only:
                conn.execute("PRAGMA journal_mode = WAL;")
                conn.execute("PRAGMA synchronous = NORMAL;")
            return conn
        else:
            if self.engine is None:
                raise RuntimeError("O engine PostgreSQL não foi inicializado.")
            return PostgresConnectionWrapper(self.engine, read_only=self.read_only)

    def validar_schema(self) -> None:
        """Validate migration history and schema using read-only inspection."""
        if self.is_sqlite and (self.db_path is None or not self.db_path.is_file()):
            raise RuntimeError(
                "O banco SQLite não existe. Execute as migrações explicitamente "
                "antes de iniciar a aplicação."
            )
        temporary_engine = None
        engine = self.engine
        if self.is_sqlite:
            temporary_engine = create_engine(self.database_url)
            engine = temporary_engine
        if engine is None:
            raise RuntimeError("Não foi possível validar o destino do banco.")
        try:
            MigrationRunner(engine, "postgresql" if self.is_postgres else "sqlite").check()
        finally:
            if temporary_engine is not None:
                temporary_engine.dispose()

    def close(self) -> None:
        if self.engine is not None:
            self.engine.dispose()

    def inicializar_banco(self) -> None:
        raise RuntimeError(
            "DDL automático foi removido. Use python -m coleta.migrations upgrade."
        )

    def url_existe(self, url: str) -> bool:
        """Verifica se uma URL já existe no banco de dados."""
        url_normalizada = url.strip()
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT 1 FROM artigos WHERE url = ? LIMIT 1;", (url_normalizada,))
            return cursor.fetchone() is not None

    def obter_urls_existentes(self, urls: List[str]) -> Set[str]:
        """Retorna as URLs da lista que já existem no banco."""
        if not urls:
            return set()

        urls_limpas = [u.strip() for u in urls if u and u.strip()]
        if not urls_limpas:
            return set()

        encontradas: Set[str] = set()
        with self.get_connection() as conn:
            cursor = conn.cursor()
            chunk_size = 500
            for i in range(0, len(urls_limpas), chunk_size):
                chunk = urls_limpas[i:i + chunk_size]
                placeholders = ",".join("?" for _ in chunk)
                query = f"SELECT url FROM artigos WHERE url IN ({placeholders});"
                cursor.execute(query, chunk)
                for row in cursor.fetchall():
                    encontradas.add(row["url"])

        return encontradas

    def inserir_artigo(
        self,
        portal_nome: str,
        url: str,
        titulo: str,
        lead: Optional[str],
        corpo_texto: str,
        publicado_em: Optional[str] = None,
        categoria: str = "geral",
        idioma: str = "pt",
        processado_status: str = "pendente",
    ) -> bool:
        """
        Insere uma matéria no banco.
        Ignora em caso de duplicidade de URL (ON CONFLICT DO NOTHING).
        """
        url_limpa = url.strip()
        criado_em = serialize_utc(utc_now())

        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    """
                    INSERT INTO artigos (
                        portal_nome, url, titulo, lead, corpo_texto,
                        publicado_em, categoria, idioma, processado_status, criado_em
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(url) DO NOTHING;
                    """,
                    (
                        portal_nome,
                        url_limpa,
                        titulo.strip(),
                        (lead or "").strip() or None,
                        corpo_texto.strip(),
                        publicado_em,
                        categoria,
                        idioma,
                        processado_status,
                        criado_em,
                    ),
                )
                conn.commit()
                return cursor.rowcount > 0
        except sqlite3.IntegrityError:
            logger.debug("Conflito de unicidade ignorado para a URL: %s", url_limpa)
            return False
        except Exception as exc:
            if "unique constraint" in str(exc).lower() or "duplicate key" in str(exc).lower():
                logger.debug("Conflito de unicidade PostgreSQL para a URL: %s", url_limpa)
                return False
            logger.error("Erro inesperado ao inserir artigo %s: %s", url_limpa, exc)
            raise

    def registrar_execucao(
        self,
        inicio_em: datetime,
        fim_em: datetime,
        status: str,
        total_encontradas: int,
        total_novas: int,
        total_ignoradas: int,
        total_erros: int,
        detalhes: Optional[Dict[str, Any]] = None,
    ) -> int:
        """Registra auditoria de execução da coleta."""
        duracao = elapsed_seconds(inicio_em, fim_em)
        detalhes_str = json.dumps(detalhes or {}, ensure_ascii=False)

        with self.get_connection() as conn:
            cursor = conn.cursor()
            insert_sql = """
                INSERT INTO coleta_execucoes (
                    inicio_em, fim_em, duracao_segundos, status,
                    total_encontradas, total_novas, total_ignoradas, total_erros, detalhes_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?);
            """
            if self.is_postgres:
                insert_sql = insert_sql.rstrip().rstrip(";") + " RETURNING id"
            cursor.execute(
                insert_sql,
                (
                    serialize_utc(inicio_em),
                    serialize_utc(fim_em),
                    duracao,
                    status,
                    total_encontradas,
                    total_novas,
                    total_ignoradas,
                    total_erros,
                    detalhes_str,
                ),
            )
            conn.commit()
            return cursor.lastrowid or 0

    def obter_estatisticas(self) -> Dict[str, Any]:
        """Retorna métricas gerais sobre a base de dados."""
        with self.get_connection() as conn:
            cursor = conn.cursor()

            cursor.execute("SELECT COUNT(*) AS total FROM artigos;")
            total_row = cursor.fetchone()
            if total_row is None:
                raise RuntimeError("A consulta de total de artigos não retornou linha.")
            total_artigos = total_row["total"]

            cursor.execute("""
                SELECT portal_nome, COUNT(*) AS qtd
                FROM artigos
                GROUP BY portal_nome
                ORDER BY qtd DESC;
            """)
            por_portal = {row["portal_nome"]: row["qtd"] for row in cursor.fetchall()}

            cursor.execute("""
                SELECT categoria, COUNT(*) AS qtd
                FROM artigos
                GROUP BY categoria
                ORDER BY qtd DESC;
            """)
            por_categoria = {row["categoria"]: row["qtd"] for row in cursor.fetchall()}

            cursor.execute("""
                SELECT * FROM coleta_execucoes
                ORDER BY id DESC
                LIMIT 1;
            """)
            ultima = cursor.fetchone()
            ultima_exec = dict(ultima) if ultima else None

            return {
                "total_artigos": total_artigos,
                "artigos_por_portal": por_portal,
                "artigos_por_categoria": por_categoria,
                "ultima_execucao": ultima_exec,
            }

    def tabela_existe(self, nome: str) -> bool:
        """Verifica uma tabela sem SQL específico de SQLite ou PostgreSQL."""
        if self.is_sqlite:
            with self.get_connection() as conn:
                row = conn.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?;",
                    (nome,),
                ).fetchone()
                return row is not None
        if self.engine is None:
            return False
        return inspect(self.engine).has_table(nome)

    def colunas_tabela(self, nome: str) -> Set[str]:
        """Retorna os nomes das colunas de uma tabela em ambos os bancos."""
        if self.is_sqlite:
            with self.get_connection() as conn:
                rows = conn.execute(f"PRAGMA table_info({nome});").fetchall()
                return {str(row["name"]) for row in rows}
        if self.engine is None:
            return set()
        inspector = inspect(self.engine)
        return {col["name"] for col in inspector.get_columns(nome)}

    def obter_artigo_por_id(self, artigo_id: int) -> Optional[Dict[str, Any]]:
        """Obtém um artigo por ID pela interface persistente unificada."""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM artigos WHERE id = ?;", (artigo_id,))
            row = cursor.fetchone()
            return dict(row) if row else None

    def atualizar_texto_polymarket(
        self,
        artigo_id: int,
        texto_final: str,
        pergunta: str,
        prob_sim: int,
        prob_nao: int,
        gatilho: str,
    ) -> None:
        """Atualiza os campos de texto final e Polymarket do artigo central."""
        with self.get_connection() as conn:
            conn.execute(
                """
                UPDATE artigos SET
                    texto_final = ?,
                    polymarket_pergunta = ?,
                    polymarket_prob_sim = ?,
                    polymarket_prob_nao = ?,
                    polymarket_gatilho = ?
                WHERE id = ?;
                """,
                (
                    texto_final,
                    pergunta,
                    prob_sim,
                    prob_nao,
                    gatilho,
                    artigo_id,
                ),
            )
            conn.commit()

    def salvar_texto_final(self, artigo_id: int, texto: str) -> None:
        """Salva o texto final editado no Curador."""
        with self.get_connection() as conn:
            conn.execute(
                "UPDATE artigos SET texto_final = ? WHERE id = ?;",
                (texto, artigo_id),
            )
            conn.commit()

    def salvar_campos_polymarket(
        self,
        artigo_id: int,
        pergunta: str,
        prob_sim: int,
        prob_nao: int,
        gatilho: str,
    ) -> None:
        """Salva os campos Polymarket editados no Curador."""
        with self.get_connection() as conn:
            conn.execute(
                """
                UPDATE artigos SET
                    polymarket_pergunta = ?,
                    polymarket_prob_sim = ?,
                    polymarket_prob_nao = ?,
                    polymarket_gatilho = ?
                WHERE id = ?;
                """,
                (pergunta, prob_sim, prob_nao, gatilho, artigo_id),
            )
            conn.commit()

    def aprovar_artigos(self, artigo_ids: List[int]) -> None:
        """Marca artigos como aprovados pelo curador."""
        if not artigo_ids:
            return
        with self.get_connection() as conn:
            placeholders = ",".join("?" for _ in artigo_ids)
            conn.execute(
                f"UPDATE artigos SET aprovado_curador = ? WHERE id IN ({placeholders});",
                [1, *artigo_ids],
            )
            conn.commit()

    def obter_artigos_periodo(
        self,
        inicio: datetime,
        fim: datetime,
    ) -> List[Dict[str, Any]]:
        """Lista artigos de um período usando comparação compatível."""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            if self.is_sqlite:
                cursor.execute(
                    """
                    SELECT * FROM artigos
                    WHERE julianday(publicado_em) >= julianday(?)
                      AND julianday(publicado_em) < julianday(?)
                    ORDER BY publicado_em DESC;
                    """,
                    (serialize_utc(inicio), serialize_utc(fim)),
                )
            else:
                cursor.execute(
                    """
                    SELECT * FROM artigos
                    WHERE publicado_em >= CAST(? AS TIMESTAMPTZ)
                      AND publicado_em < CAST(? AS TIMESTAMPTZ)
                    ORDER BY publicado_em DESC;
                    """,
                    (serialize_utc(inicio), serialize_utc(fim)),
                )
            return [dict(row) for row in cursor.fetchall()]

    def obter_metricas_periodo(
        self,
        inicio: datetime,
        fim: datetime,
    ) -> Dict[str, int]:
        """Retorna métricas simples do período sem SQL específico."""
        artigos = self.obter_artigos_periodo(inicio, fim)
        clusters = {row.get("cluster_id") for row in artigos if row.get("cluster_id")}
        aprovados = {
            row.get("cluster_id")
            for row in artigos
            if row.get("cluster_id") and row.get("aprovado_curador")
        }
        return {
            "total_artigos": len(artigos),
            "clusters_unicos": len(clusters),
            "aprovados": len(aprovados),
        }

    def atualizar_cluster_id(self, artigo_id: int, cluster_id: str) -> None:
        """Persiste o cluster_id no artigo."""
        with self.get_connection() as conn:
            conn.execute(
                "UPDATE artigos SET cluster_id = ? WHERE id = ?;",
                (cluster_id, artigo_id),
            )
            conn.commit()

    def atualizar_sentimento(
        self,
        artigo_id: int,
        sentimento: str,
        intensidade: int,
        justificativa: str,
    ) -> None:
        """Persiste a classificação de sentimento."""
        with self.get_connection() as conn:
            conn.execute(
                """
                UPDATE artigos
                SET sentimento = ?,
                    intensidade_sentimento = ?,
                    justificativa_sentimento = ?,
                    processado_status = 'processado'
                WHERE id = ?;
                """,
                (sentimento, intensidade, justificativa, artigo_id),
            )
            conn.commit()

    def salvar_embedding(self, artigo_id: int, embedding_json: str) -> None:
        """Persiste o vetor de embedding serializado como JSON."""
        with self.get_connection() as conn:
            conn.execute(
                "UPDATE artigos SET embedding_json = ? WHERE id = ?;",
                (embedding_json, artigo_id),
            )
            conn.commit()

    def atualizar_cluster_e_embedding_lote(
        self,
        registros: List[Dict[str, Any]],
    ) -> None:
        """Atualiza cluster_id e embedding_json em lote."""
        with self.get_connection() as conn:
            conn.executemany(
                "UPDATE artigos SET cluster_id = ?, embedding_json = ? WHERE id = ?;",
                [(r["cluster_id"], r["embedding_json"], r["id"]) for r in registros],
            )
            conn.commit()

    def obter_artigos_pendentes_ml(self) -> List[Dict[str, Any]]:
        """Retorna artigos pendentes de processamento ML."""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT id, portal_nome, titulo, lead, corpo_texto, publicado_em,
                       categoria, cluster_id
                FROM artigos
                WHERE cluster_id IS NULL
                ORDER BY criado_em ASC;
                """
            )
            return [dict(row) for row in cursor.fetchall()]

    def obter_artigos_ultimas_24h(self) -> List[Dict[str, Any]]:
        """Retorna artigos publicados ou criados nas últimas 24 horas."""
        limite_utc = serialize_utc(utc_now() - timedelta(hours=24))
        with self.get_connection() as conn:
            cursor = conn.cursor()
            if self.is_sqlite:
                query = """
                    SELECT id, portal_nome, titulo, lead, publicado_em, categoria,
                           cluster_id, sentimento, intensidade_sentimento,
                           justificativa_sentimento, embedding_json
                    FROM artigos
                    WHERE julianday(publicado_em) >= julianday(?)
                       OR julianday(criado_em) >= julianday(?)
                    ORDER BY publicado_em DESC;
                """
            else:
                query = """
                    SELECT id, portal_nome, titulo, lead, publicado_em, categoria,
                           cluster_id, sentimento, intensidade_sentimento,
                           justificativa_sentimento, embedding_json
                    FROM artigos
                    WHERE publicado_em >= CAST(? AS TIMESTAMPTZ)
                       OR criado_em >= CAST(? AS TIMESTAMPTZ)
                    ORDER BY publicado_em DESC;
                """
            cursor.execute(query, (limite_utc, limite_utc))
            return [dict(row) for row in cursor.fetchall()]

    def registrar_verificacao_monitor(
        self,
        verificado_em: str,
        total_portais: int,
        portais_inativos: int,
        nomes_inativos: List[str],
        alerta_telegram: bool,
        alerta_discord: bool,
    ) -> None:
        """Persiste verificação do monitor de portais."""
        nomes_json = json.dumps(nomes_inativos, ensure_ascii=False)
        with self.get_connection() as conn:
            conn.execute(
                """
                INSERT INTO monitor_execucoes (
                    verificado_em, total_portais, portais_inativos,
                    portais_inativos_nomes, alerta_enviado_telegram, alerta_enviado_discord
                ) VALUES (?, ?, ?, ?, ?, ?);
                """,
                (
                    verificado_em,
                    total_portais,
                    portais_inativos,
                    nomes_json,
                    int(alerta_telegram),
                    int(alerta_discord),
                ),
            )
            conn.commit()

    def obter_artigos_por_portal_ultimas_24h(
        self, portal_nome: str
    ) -> tuple[int, Optional[str]]:
        """Retorna quantidade e timestamp do último artigo do portal nas últimas 24h."""
        limite_utc = serialize_utc(utc_now() - timedelta(hours=24))
        with self.get_connection() as conn:
            cursor = conn.cursor()
            if self.is_sqlite:
                query = """
                    SELECT COUNT(*) AS cnt, MAX(criado_em) AS ultimo
                    FROM artigos
                    WHERE julianday(criado_em) >= julianday(?)
                      AND portal_nome = ?;
                """
            else:
                query = """
                    SELECT COUNT(*) AS cnt, MAX(criado_em) AS ultimo
                    FROM artigos
                    WHERE criado_em >= CAST(? AS TIMESTAMPTZ)
                      AND portal_nome = ?;
                """
            cursor.execute(query, (limite_utc, portal_nome))
            row = cursor.fetchone()
            if row:
                return int(row["cnt"]), str(row["ultimo"]) if row["ultimo"] else None
            return 0, None

    def obter_artigos_por_cluster(self, cluster_id: str) -> List[Dict[str, Any]]:
        """Retorna artigos pertencentes a um cluster."""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT *
                FROM artigos
                WHERE cluster_id = ?
                ORDER BY publicado_em DESC;
                """,
                (cluster_id,),
            )
            return [dict(row) for row in cursor.fetchall()]

    def atualizar_polymarket(self, artigo_id: int, previsao) -> None:
        """Salva previsão Polymarket no artigo."""
        with self.get_connection() as conn:
            conn.execute(
                """
                UPDATE artigos SET
                    polymarket_pergunta = ?,
                    polymarket_prob_sim = ?,
                    polymarket_prob_nao = ?,
                    polymarket_gatilho = ?,
                    polymarket_prazo_dias = ?
                WHERE id = ?;
                """,
                (
                    previsao.pergunta,
                    previsao.prob_sim,
                    previsao.prob_nao,
                    previsao.gatilho,
                    previsao.prazo_dias,
                    artigo_id,
                ),
            )
            conn.commit()

    def inicializar_tabela_edicao_diaria(self) -> None:
        """Compatibility no-op; schema setup is exclusively migration-managed."""
        return None

    def salvar_edicao_diaria(self, data_edicao: str, stories: List[Dict]) -> None:
        """Insere ou substitui os 5 stories da edição diária."""
        criado_em = serialize_utc(utc_now())

        with self.get_connection() as conn:
            conn.executemany(
                """
                INSERT INTO edicao_diaria
                    (data_edicao, posicao, cluster_id, artigo_central_id,
                     macro_tema, score, aprovado, criado_em)
                VALUES (?, ?, ?, ?, ?, ?, 0, ?)
                ON CONFLICT(data_edicao, posicao) DO UPDATE SET
                    cluster_id       = excluded.cluster_id,
                    artigo_central_id = excluded.artigo_central_id,
                    macro_tema       = excluded.macro_tema,
                    score            = excluded.score,
                    aprovado         = 0,
                    criado_em        = excluded.criado_em;
                """,
                [
                    (
                        data_edicao,
                        s["posicao"],
                        s["cluster_id"],
                        s.get("artigo_central_id"),
                        s["macro_tema"],
                        s["score"],
                        criado_em,
                    )
                    for s in stories
                ],
            )
            conn.commit()

    def obter_edicao_diaria(self, data_edicao: str) -> List[Dict[str, Any]]:
        """Retorna stories da edição de uma data."""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT id, data_edicao, posicao, cluster_id, artigo_central_id,
                       macro_tema, score, aprovado, criado_em
                FROM edicao_diaria
                WHERE data_edicao = ?
                ORDER BY posicao ASC;
                """,
                (data_edicao,),
            )
            return [dict(row) for row in cursor.fetchall()]

    def salvar_edicao(
        self,
        data_edicao: str,
        conteudo_json: Union[Dict[str, Any], str],
        status: str = "aguardando_aprovacao_curador",
        titulo: Optional[str] = None,
        resumo: Optional[str] = None,
        html_newsletter: Optional[str] = None,
    ) -> int:
        """Salva uma edição completa na tabela edicoes."""
        agora = serialize_utc(utc_now())
        json_str = (
            json.dumps(conteudo_json, ensure_ascii=False)
            if isinstance(conteudo_json, (dict, list))
            else str(conteudo_json)
        )

        with self.get_connection() as conn:
            cursor = conn.cursor()
            insert_sql = """
                INSERT INTO edicoes (
                    data_edicao, status, titulo, resumo, conteudo_json,
                    html_newsletter, criado_em, atualizado_em
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?);
            """
            if self.is_postgres:
                insert_sql = insert_sql.rstrip().rstrip(";") + " RETURNING id"
            cursor.execute(
                insert_sql,
                (
                    data_edicao,
                    status,
                    titulo or f"The Agro News — Edição de {data_edicao}",
                    resumo or "As 5 principais notícias do agronegócio.",
                    json_str,
                    html_newsletter,
                    agora,
                    agora,
                ),
            )
            conn.commit()
            return cursor.lastrowid or 0

    def obter_edicao_por_data(self, data_edicao: str) -> Optional[Dict[str, Any]]:
        """Retorna edição de uma data específica."""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT id, data_edicao, status, titulo, resumo, conteudo_json,
                       html_newsletter, criado_em, atualizado_em
                FROM edicoes
                WHERE data_edicao = ?
                ORDER BY id DESC
                LIMIT 1;
                """,
                (data_edicao,),
            )
            row = cursor.fetchone()
            if not row:
                return None
            res = dict(row)
            try:
                res["conteudo_json"] = json.loads(res["conteudo_json"])
            except Exception:
                pass
            return res

    def atualizar_status_edicao(self, edicao_id: int, novo_status: str) -> bool:
        """Atualiza o status de uma edição por ID."""
        agora = serialize_utc(utc_now())
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "UPDATE edicoes SET status = ?, atualizado_em = ? WHERE id = ?;",
                (novo_status, agora, edicao_id),
            )
            conn.commit()
            return cursor.rowcount > 0

    def sincronizar_aprovacao_edicao(self, data_edicao: str, novo_status: str = "aprovado_curador") -> None:
        """Sincroniza atomicamente a aprovação em edicoes, edicao_diaria e artigos."""
        agora = serialize_utc(utc_now())
        with self.get_connection() as conn:
            conn.execute(
                "UPDATE edicoes SET status = ?, atualizado_em = ? WHERE data_edicao = ?;",
                (novo_status, agora, data_edicao),
            )
            conn.execute(
                "UPDATE edicao_diaria SET aprovado = 1 WHERE data_edicao = ?;",
                (data_edicao,),
            )
            cursor = conn.cursor()
            cursor.execute(
                "SELECT artigo_central_id FROM edicao_diaria WHERE data_edicao = ? AND artigo_central_id IS NOT NULL;",
                (data_edicao,),
            )
            ids = [r["artigo_central_id"] for r in cursor.fetchall()]
            if ids:
                placeholders = ",".join("?" for _ in ids)
                conn.execute(
                    f"UPDATE artigos SET aprovado_curador = 1 WHERE id IN ({placeholders});",
                    ids,
                )
            conn.commit()

    def obter_edicoes_aprovadas(self) -> List[Dict[str, Any]]:
        """Retorna todas as edições elegíveis com status aprovado."""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT id, data_edicao, status, titulo, resumo, conteudo_json,
                       html_newsletter, criado_em, atualizado_em
                FROM edicoes
                WHERE status IN ('aprovado', 'aprovado_curador', 'aprovado_enviado')
                ORDER BY data_edicao ASC;
                """
            )
            registros = []
            for row in cursor.fetchall():
                d = dict(row)
                try:
                    d["conteudo_json"] = json.loads(d["conteudo_json"])
                except Exception:
                    pass
                registros.append(d)
            return registros


# =============================================================================
# Adaptador PostgreSQL para simular API dbapi / sqlite3 com SQLAlchemy
# =============================================================================

class PostgresCursorWrapper:
    """Translate positional placeholders and preserve SQLAlchemy result semantics."""

    def __init__(self, sa_conn: SaConnection):
        self.sa_conn = sa_conn
        self._result = None
        self._buffered_rows: Optional[list[Any]] = None
        self._buffer_index = 0
        self.rowcount = -1
        self.lastrowid = None

    def _convert_query(self, query: str, params: Union[tuple, list, dict]) -> tuple[str, dict]:
        if isinstance(params, dict):
            return query, params

        values = tuple(params or ())
        output: list[str] = []
        bindings: dict[str, Any] = {}
        index = 0
        position = 0
        state = "normal"
        block_depth = 0
        dollar_delimiter: Optional[str] = None
        quote = ""

        while position < len(query):
            char = query[position]
            following = query[position + 1] if position + 1 < len(query) else ""

            if state == "single":
                output.append(char)
                if char == "\\" and following:
                    output.append(following)
                    position += 2
                    continue
                if char == "'" and following == "'":
                    output.append(following)
                    position += 2
                    continue
                if char == "'":
                    state = "normal"
                position += 1
                continue
            if state in {"double", "backtick"}:
                output.append(char)
                delimiter = '"' if state == "double" else "`"
                if char == delimiter and following == delimiter:
                    output.append(following)
                    position += 2
                    continue
                if char == delimiter:
                    state = "normal"
                position += 1
                continue
            if state == "bracket":
                output.append(char)
                if char == "]" and following == "]":
                    output.append(following)
                    position += 2
                    continue
                if char == "]":
                    state = "normal"
                position += 1
                continue
            if state == "line_comment":
                output.append(char)
                if char in "\r\n":
                    state = "normal"
                position += 1
                continue
            if state == "block_comment":
                if char == "/" and following == "*":
                    output.extend((char, following))
                    block_depth += 1
                    position += 2
                    continue
                if char == "*" and following == "/":
                    output.extend((char, following))
                    block_depth -= 1
                    position += 2
                    if block_depth == 0:
                        state = "normal"
                    continue
                output.append(char)
                position += 1
                continue
            if state == "dollar":
                if query.startswith(dollar_delimiter or "", position):
                    output.append(dollar_delimiter or "")
                    position += len(dollar_delimiter or "")
                    state = "normal"
                    continue
                output.append(char)
                position += 1
                continue

            if char == "'":
                state = "single"
                output.append(char)
                position += 1
                continue
            if char == '"':
                state = "double"
                output.append(char)
                position += 1
                continue
            if char == "`":
                state = "backtick"
                output.append(char)
                position += 1
                continue
            if char == "[":
                state = "bracket"
                output.append(char)
                position += 1
                continue
            if char == "-" and following == "-":
                state = "line_comment"
                output.extend((char, following))
                position += 2
                continue
            if char == "/" and following == "*":
                state = "block_comment"
                block_depth = 1
                output.extend((char, following))
                position += 2
                continue
            if char == "$":
                delimiter_match = re.match(r"\$[A-Za-z_][A-Za-z_0-9]*\$|\$\$", query[position:])
                if delimiter_match:
                    dollar_delimiter = delimiter_match.group(0)
                    output.append(dollar_delimiter)
                    position += len(dollar_delimiter)
                    state = "dollar"
                    continue
            if char == "?":
                if _is_postgres_question_operator(query, position):
                    output.append(char)
                else:
                    if index >= len(values):
                        raise ValueError(
                            "A quantidade de parâmetros posicionais não corresponde "
                            "aos placeholders SQL."
                        )
                    name = f"p{index}"
                    bindings[name] = values[index]
                    output.append(f":{name}")
                    index += 1
                position += 1
                continue

            output.append(char)
            position += 1

        if index != len(values):
            raise ValueError(
                "A quantidade de parâmetros posicionais não corresponde "
                "aos placeholders SQL."
            )
        return "".join(output), bindings

    def execute(self, query: str, params: Union[tuple, list, dict] = ()):
        converted_query, bindings = self._convert_query(query, params)
        self._buffered_rows = None
        self._buffer_index = 0
        self.lastrowid = None
        self._result = self.sa_conn.execute(text(converted_query), bindings)
        self.rowcount = self._result.rowcount
        if self._result.returns_rows and re.match(
            r"^\s*(?:/\*.*?\*/\s*)*INSERT\b",
            converted_query,
            flags=re.IGNORECASE | re.DOTALL,
        ):
            self._buffered_rows = list(self._result.fetchall())
            keys = [str(key).lower() for key in self._result.keys()]
            if keys == ["id"] and len(self._buffered_rows) == 1:
                self.lastrowid = self._buffered_rows[0][0]
        return self

    def executemany(self, query: str, seq_of_params: List[Union[tuple, list, dict]]):
        if not seq_of_params:
            self._result = None
            self._buffered_rows = []
            self._buffer_index = 0
            self.lastrowid = None
            self.rowcount = 0
            return self
        converted_query, _ = self._convert_query(query, seq_of_params[0])
        bindings = [
            self._convert_query(query, params)[1]
            for params in seq_of_params
        ]
        self._result = self.sa_conn.execute(text(converted_query), bindings)
        self._buffered_rows = None
        self._buffer_index = 0
        self.lastrowid = None
        self.rowcount = self._result.rowcount
        return self

    def fetchone(self) -> Optional[Dict[str, Any]]:
        if not self._result or not self._result.returns_rows:
            return None
        if self._buffered_rows is not None:
            if self._buffer_index >= len(self._buffered_rows):
                return None
            row = self._buffered_rows[self._buffer_index]
            self._buffer_index += 1
        else:
            row = self._result.fetchone()
        if row is None:
            return None
        return dict(row._mapping)

    def fetchall(self) -> List[Dict[str, Any]]:
        if not self._result or not self._result.returns_rows:
            return []
        if self._buffered_rows is not None:
            rows = self._buffered_rows[self._buffer_index :]
            self._buffer_index = len(self._buffered_rows)
        else:
            rows = self._result.fetchall()
        return [dict(r._mapping) for r in rows]


def _is_postgres_question_operator(query: str, position: int) -> bool:
    if position + 1 < len(query) and query[position + 1] in {"|", "&"}:
        return True
    before = query[:position].rstrip()
    after = query[position + 1 :].lstrip()
    if not before or not after:
        return False
    if before.endswith("@"):
        return True
    previous_word = re.search(r"([A-Za-z_][A-Za-z_0-9]*)$", before)
    if previous_word:
        if previous_word.group(1).upper() in {
            "SELECT", "WHERE", "AND", "OR", "ON", "WHEN", "THEN", "ELSE",
            "RETURNING", "VALUES", "SET", "BY", "LIMIT", "OFFSET", "AS",
            "FROM", "IN", "EXISTS", "NOT", "IS", "LIKE", "ILIKE", "BETWEEN",
            "CASE", "DISTINCT", "HAVING",
        }:
            return False
        previous_can_end_expression = True
    else:
        previous_can_end_expression = before[-1] in ")]'\""
    if not previous_can_end_expression:
        return False
    if after.startswith("?"):
        return True
    return after[0] in "'\"$ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz_0123456789("


class PostgresConnectionWrapper:
    """Wrapper sobre SQLAlchemy Connection que fornece context manager e interface compatível com sqlite3.Connection."""

    def __init__(self, engine: Engine, read_only: bool = False):
        self.engine = engine
        self.read_only = read_only
        self._sa_conn: Optional[SaConnection] = None
        self._trans = None

    def __enter__(self):
        self._sa_conn = self.engine.connect()
        self._begin_transaction()
        return self

    def _begin_transaction(self) -> None:
        connection = self._require_connection()
        self._trans = connection.begin()
        if self.read_only:
            connection.exec_driver_sql("SET TRANSACTION READ ONLY")

    def _require_connection(self) -> SaConnection:
        if self._sa_conn is None:
            raise RuntimeError("A conexão PostgreSQL não está aberta.")
        return self._sa_conn

    def __exit__(self, exc_type, _exc_val, _exc_tb):
        try:
            if exc_type is not None:
                if self._trans:
                    self._trans.rollback()
            else:
                if self._trans:
                    self._trans.commit()
        finally:
            if self._sa_conn:
                self._sa_conn.close()
                self._sa_conn = None
        return False

    def cursor(self) -> PostgresCursorWrapper:
        return PostgresCursorWrapper(self._require_connection())

    def execute(self, query: str, params: Union[tuple, list, dict] = ()):
        cur = self.cursor()
        cur.execute(query, params)
        return cur

    def executemany(self, query: str, seq_of_params: List[Union[tuple, list, dict]]):
        cur = self.cursor()
        cur.executemany(query, seq_of_params)
        return cur

    def commit(self):
        if self._trans and self._trans.is_active:
            self._trans.commit()
            self._begin_transaction()

    def rollback(self):
        if self._trans and self._trans.is_active:
            self._trans.rollback()
            self._begin_transaction()

    def close(self) -> None:
        if self._sa_conn is None:
            return
        try:
            if self._trans and self._trans.is_active:
                self._trans.rollback()
        finally:
            self._sa_conn.close()
            self._sa_conn = None
