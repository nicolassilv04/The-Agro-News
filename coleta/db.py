"""
Camada de persistência e banco de dados para o pipeline de coleta.
Suporta SQLite nativo (padrão) e PostgreSQL com restrição de unicidade na URL.
Sprint 2 - Dupla A (Cards 8.1 e 8.7 / US-1, US-2, US-7).
Sprint 3 - Suporte a colunas ML: cluster_id, sentimento, intensidade, justificativa, embedding_json.
Suporte a segmentação por verticais de notícias (categoria/idioma).
Sprint 4 - Tabela edicao_diaria para seleção greedy dos 5 stories diários.
"""

import json
import sqlite3
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Dict, Any, Optional, Set

from coleta.config import SQLITE_DB_PATH, DATABASE_URL

logger = logging.getLogger("coleta.db")


class DatabaseManager:
    """
    Gerenciador de banco de dados resiliente com verificação prévia de links,
    deduplicação garantida por restrição de unicidade e log de auditoria.
    """

    def __init__(self, db_path: Optional[Path] = None):
        self.db_path = db_path or SQLITE_DB_PATH
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.inicializar_banco()

    def get_connection(self) -> sqlite3.Connection:
        """Cria e retorna uma conexão com o banco SQLite."""
        conn = sqlite3.connect(
            str(self.db_path),
            timeout=30.0,
            detect_types=sqlite3.PARSE_DECLTYPES,
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode = WAL;")  # Modo WAL para alta concorrência
        conn.execute("PRAGMA synchronous = NORMAL;")
        return conn

    def inicializar_banco(self) -> None:
        """Cria as tabelas e índices necessários caso não existam."""
        with self.get_connection() as conn:
            cursor = conn.cursor()

            # Tabela de artigos (com suporte a categoria da vertical: brasil, pecuaria, business, international)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS artigos (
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
                    criado_em TEXT NOT NULL
                );
            """)

            # Migração suave: verificar se as colunas categoria e idioma já existem
            cursor.execute("PRAGMA table_info(artigos);")
            colunas = {row["name"] for row in cursor.fetchall()}
            if "categoria" not in colunas:
                cursor.execute("ALTER TABLE artigos ADD COLUMN categoria TEXT DEFAULT 'geral';")
            if "idioma" not in colunas:
                cursor.execute("ALTER TABLE artigos ADD COLUMN idioma TEXT DEFAULT 'pt';")

            # Sprint 3 — Migração suave: colunas de análise ML
            if "cluster_id" not in colunas:
                cursor.execute("ALTER TABLE artigos ADD COLUMN cluster_id TEXT;")
            if "sentimento" not in colunas:
                cursor.execute("ALTER TABLE artigos ADD COLUMN sentimento TEXT;")
            if "intensidade_sentimento" not in colunas:
                cursor.execute("ALTER TABLE artigos ADD COLUMN intensidade_sentimento INTEGER;")
            if "justificativa_sentimento" not in colunas:
                cursor.execute("ALTER TABLE artigos ADD COLUMN justificativa_sentimento TEXT;")
            if "embedding_json" not in colunas:
                cursor.execute("ALTER TABLE artigos ADD COLUMN embedding_json TEXT;")

            # Sprint 4 — Colunas editoriais, Polymarket, NER e aprovação
            colunas_sprint4 = [
                ("texto_final", "TEXT"),
                ("polymarket_pergunta", "TEXT"),
                ("polymarket_prob_sim", "INTEGER"),
                ("polymarket_prob_nao", "INTEGER"),
                ("polymarket_gatilho", "TEXT"),
                ("polymarket_prazo_dias", "INTEGER"),
                ("macro_tema", "TEXT"),
                ("aprovado_curador", "INTEGER DEFAULT 0"),
                ("ner_termos", "TEXT"),
                ("ner_categorias", "TEXT"),
                ("ner_tem_estrategico", "INTEGER DEFAULT 0"),
            ]
            for col_nome, col_tipo in colunas_sprint4:
                if col_nome not in colunas:
                    cursor.execute(f"ALTER TABLE artigos ADD COLUMN {col_nome} {col_tipo};")

            # Índices ML para queries frequentes
            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_artigos_cluster_id ON artigos(cluster_id);
            """)
            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_artigos_processado ON artigos(processado_status);
            """)
            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_artigos_publicado ON artigos(publicado_em);
            """)

            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_artigos_url ON artigos(url);
            """)
            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_artigos_categoria ON artigos(categoria);
            """)

            # Tabela de auditoria de execuções do agendador
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS coleta_execucoes (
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
                );
            """)

            # Sprint 4 — Tabela de execuções do monitor de portais
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS monitor_execucoes (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    verificado_em TEXT NOT NULL,
                    total_portais INTEGER NOT NULL,
                    portais_inativos INTEGER NOT NULL,
                    portais_inativos_nomes TEXT,
                    alerta_enviado_telegram INTEGER DEFAULT 0,
                    alerta_enviado_discord INTEGER DEFAULT 0
                );
            """)

            # Tabela de edições da newsletter (Sprint 4 - Card 8.15 / Tarefa 3)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS edicoes (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    data_edicao TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'aguardando_aprovacao_curador',
                    titulo TEXT,
                    resumo TEXT,
                    conteudo_json TEXT NOT NULL,
                    html_newsletter TEXT,
                    criado_em TEXT NOT NULL,
                    atualizado_em TEXT
                );
            """)
            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_edicoes_data ON edicoes(data_edicao);
            """)
            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_edicoes_status ON edicoes(status);
            """)

            conn.commit()
            logger.info("Banco de dados inicializado com sucesso em %s", self.db_path)

        # Sprint 4 — inicializar tabela de edição diária
        self.inicializar_tabela_edicao_diaria()

    def url_existe(self, url: str) -> bool:
        """
        Verificação prévia: verifica se a URL já existe no banco de dados.
        Retorna True se já existir, evitando o download e processamento pesado.
        """
        url_normalizada = url.strip()
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT 1 FROM artigos WHERE url = ? LIMIT 1;", (url_normalizada,))
            return cursor.fetchone() is not None

    def obter_urls_existentes(self, urls: List[str]) -> Set[str]:
        """
        Recebe uma lista de URLs candidatas e retorna o subconjunto que JÁ existe no banco.
        Otimização em lote para descartar links repetidos em uma única consulta.
        """
        if not urls:
            return set()

        urls_limpas = [u.strip() for u in urls if u and u.strip()]
        if not urls_limpas:
            return set()

        encontradas: Set[str] = set()
        with self.get_connection() as conn:
            cursor = conn.cursor()
            # Fazer a busca em blocos de até 500 para respeitar limites do SQLite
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
        Se a URL já existir (devido à restrição UNIQUE), a inserção é ignorada
        sem gerar exceção impeditiva, retornando False.
        Retorna True caso a matéria tenha sido inserida com sucesso.
        """
        url_limpa = url.strip()
        criado_em = datetime.now(timezone.utc).isoformat()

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
                # rowcount será 1 se inseriu, 0 se houve conflito de URL
                return cursor.rowcount > 0
        except sqlite3.IntegrityError:
            logger.debug("Conflito de unicidade ignorado para a URL: %s", url_limpa)
            return False
        except Exception as exc:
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
        """
        Registra o log consolidado de um ciclo do agendador na tabela de auditoria.
        """
        duracao = (fim_em - inicio_em).total_seconds()
        detalhes_str = json.dumps(detalhes or {}, ensure_ascii=False)

        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                INSERT INTO coleta_execucoes (
                    inicio_em, fim_em, duracao_segundos, status,
                    total_encontradas, total_novas, total_ignoradas, total_erros, detalhes_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    inicio_em.isoformat(),
                    fim_em.isoformat(),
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
        """Retorna métricas gerais sobre a base de dados de artigos e execuções."""
        with self.get_connection() as conn:
            cursor = conn.cursor()

            cursor.execute("SELECT COUNT(*) AS total FROM artigos;")
            total_artigos = cursor.fetchone()["total"]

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

    # =========================================================================
    # Sprint 3 — Métodos de suporte ao pipeline ML (clustering + sentimento)
    # =========================================================================

    def atualizar_cluster_id(self, artigo_id: int, cluster_id: str) -> None:
        """Persiste o cluster_id calculado pelo DBSCAN em um artigo específico."""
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
        """Persiste a classificação de sentimento e marca o artigo como processado."""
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
        """Persiste o vetor de embedding serializado como JSON (lista de floats)."""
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
        """
        Atualiza cluster_id e embedding_json para múltiplos artigos em uma
        única transação — reduz round-trips ao banco durante o processamento em lote.

        Cada item de ``registros`` deve ter as chaves:
          ``id`` (int), ``cluster_id`` (str), ``embedding_json`` (str)
        """
        with self.get_connection() as conn:
            conn.executemany(
                "UPDATE artigos SET cluster_id = ?, embedding_json = ? WHERE id = ?;",
                [(r["cluster_id"], r["embedding_json"], r["id"]) for r in registros],
            )
            conn.commit()

    def obter_artigos_pendentes_ml(self) -> List[Dict[str, Any]]:
        """
        Retorna todos os artigos que ainda não foram processados pelo pipeline ML
        (cluster_id IS NULL), incluindo apenas os campos necessários para embedding.
        """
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
        """
        Retorna artigos publicados nas últimas 24 horas com seus dados de clustering
        e sentimento — base para o ranking de clusters.
        """
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT id, portal_nome, titulo, lead, publicado_em, categoria,
                       cluster_id, sentimento, intensidade_sentimento,
                       justificativa_sentimento, embedding_json
                FROM artigos
                WHERE publicado_em >= datetime('now', '-24 hours')
                   OR criado_em >= datetime('now', '-24 hours')
                ORDER BY publicado_em DESC;
                """
            )
            return [dict(row) for row in cursor.fetchall()]

    # =========================================================================
    # Sprint 4 — Métodos do monitor de saúde dos portais
    # =========================================================================

    def registrar_verificacao_monitor(
        self,
        verificado_em: str,
        total_portais: int,
        portais_inativos: int,
        nomes_inativos: List[str],
        alerta_telegram: bool,
        alerta_discord: bool,
    ) -> None:
        """Persiste resultado de verificação do monitor na tabela monitor_execucoes."""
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
        logger.debug(
            "Verificação monitor registrada: %d portais inativos em %s",
            portais_inativos,
            verificado_em,
        )

    def obter_artigos_por_portal_ultimas_24h(
        self, portal_nome: str
    ) -> tuple[int, Optional[str]]:
        """
        Retorna (count, ultimo_criado_em) para o portal nas últimas 24h.
        Usa a coluna criado_em como referência (timestamp de ingestão no banco).
        """
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT COUNT(*) AS cnt, MAX(criado_em) AS ultimo
                FROM artigos
                WHERE criado_em >= datetime('now', '-24 hours')
                  AND portal_nome = ?;
                """,
                (portal_nome,),
            )
            row = cursor.fetchone()
            if row:
                return int(row["cnt"]), row["ultimo"]
            return 0, None

    def obter_artigos_por_cluster(self, cluster_id: str) -> List[Dict[str, Any]]:
        """Retorna todos os artigos pertencentes a um cluster específico."""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT id, portal_nome, titulo, lead, publicado_em, cluster_id,
                       sentimento, intensidade_sentimento, justificativa_sentimento,
                       embedding_json
                FROM artigos
                WHERE cluster_id = ?
                ORDER BY publicado_em DESC;
                """,
                (cluster_id,),
            )
            return [dict(row) for row in cursor.fetchall()]

    # =========================================================================
    # Sprint 4 — Polymarket
    # =========================================================================

    def atualizar_polymarket(self, artigo_id: int, previsao) -> None:
        """Salva dados Polymarket no artigo. Faz migração suave das colunas."""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            # Migração suave (colunas podem não existir ainda)
            cursor.execute("PRAGMA table_info(artigos);")
            cols = {r["name"] for r in cursor.fetchall()}
            for col, tipo in [
                ("polymarket_pergunta", "TEXT"),
                ("polymarket_prob_sim", "INTEGER"),
                ("polymarket_prob_nao", "INTEGER"),
                ("polymarket_gatilho", "TEXT"),
                ("polymarket_prazo_dias", "INTEGER"),
            ]:
                if col not in cols:
                    cursor.execute(f"ALTER TABLE artigos ADD COLUMN {col} {tipo};")

            cursor.execute(
                """
                UPDATE artigos SET
                    polymarket_pergunta=?,
                    polymarket_prob_sim=?,
                    polymarket_prob_nao=?,
                    polymarket_gatilho=?,
                    polymarket_prazo_dias=?
                WHERE id=?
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

    # =========================================================================
    # Sprint 4 — Edição diária (seleção greedy dos 5 stories)
    # =========================================================================

    def inicializar_tabela_edicao_diaria(self) -> None:
        """Cria a tabela de edição diária se não existir (migração suave)."""
        with self.get_connection() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS edicao_diaria (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    data_edicao TEXT NOT NULL,
                    posicao INTEGER NOT NULL,
                    cluster_id TEXT NOT NULL,
                    artigo_central_id INTEGER,
                    macro_tema TEXT NOT NULL,
                    score REAL NOT NULL,
                    aprovado INTEGER NOT NULL DEFAULT 0,
                    criado_em TEXT NOT NULL,
                    UNIQUE(data_edicao, posicao)
                );
            """)
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_edicao_data
                ON edicao_diaria(data_edicao);
            """)
            conn.commit()
            logger.debug("Tabela edicao_diaria verificada/criada.")

    def salvar_edicao_diaria(self, data_edicao: str, stories: List[Dict]) -> None:
        """
        Insere/substitui os stories da edição diária.

        Args:
            data_edicao: Data no formato 'YYYY-MM-DD'.
            stories: Lista de dicts com as chaves:
                     posicao (int), cluster_id (str), artigo_central_id (int|None),
                     macro_tema (str), score (float).
        """
        criado_em = __import__("datetime").datetime.now(
            __import__("datetime").timezone.utc
        ).isoformat()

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
        logger.info(
            "Edição diária %s salva: %d stories persistidos.", data_edicao, len(stories)
        )

    def obter_edicao_diaria(self, data_edicao: str) -> List[Dict[str, Any]]:
        """
        Retorna os stories da edição de uma data específica, ordenados por posição.

        Args:
            data_edicao: Data no formato 'YYYY-MM-DD'.

        Returns:
            Lista de dicts com todos os campos da tabela edicao_diaria.
        """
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

    # =========================================================================
    # Sprint 4 — Métodos de suporte a edições da newsletter (Tarefas 2 e 3)
    # =========================================================================

    def salvar_edicao(
        self,
        data_edicao: str,
        conteudo_json: Dict[str, Any] | str,
        status: str = "aguardando_aprovacao_curador",
        titulo: Optional[str] = None,
        resumo: Optional[str] = None,
        html_newsletter: Optional[str] = None,
    ) -> int:
        """
        Salva uma edição completa no banco de dados com status aguardando_aprovacao_curador.
        """
        agora = datetime.now(timezone.utc).isoformat()
        json_str = (
            json.dumps(conteudo_json, ensure_ascii=False)
            if isinstance(conteudo_json, (dict, list))
            else str(conteudo_json)
        )

        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                INSERT INTO edicoes (
                    data_edicao, status, titulo, resumo, conteudo_json,
                    html_newsletter, criado_em, atualizado_em
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?);
                """,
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
        """Retorna a edição mais recente de uma data específica."""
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
        """Atualiza o status de uma edição por ID (compatibilidade)."""
        agora = datetime.now(timezone.utc).isoformat()
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "UPDATE edicoes SET status = ?, atualizado_em = ? WHERE id = ?;",
                (novo_status, agora, edicao_id),
            )
            conn.commit()
            return cursor.rowcount > 0

    def sincronizar_aprovacao_edicao(self, data_edicao: str, novo_status: str = "aprovado_curador") -> None:
        """
        Sincroniza atomicamente a aprovação em todas as entidades relacionadas:
        tabela `edicoes`, tabela `edicao_diaria` e artigos associados àquela edição.
        """
        agora = datetime.now(timezone.utc).isoformat()
        with self.get_connection() as conn:
            # 1. Atualizar na tabela edicoes
            conn.execute(
                "UPDATE edicoes SET status = ?, atualizado_em = ? WHERE data_edicao = ?;",
                (novo_status, agora, data_edicao),
            )
            # 2. Atualizar na tabela edicao_diaria
            conn.execute(
                "UPDATE edicao_diaria SET aprovado = 1 WHERE data_edicao = ?;",
                (data_edicao,),
            )
            # 3. Atualizar artigos centrais daquela edicao_diaria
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
            logger.info("Edição %s e seus %d artigos sincronizados como '%s'.", data_edicao, len(ids), novo_status)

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


