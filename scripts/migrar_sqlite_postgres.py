"""Planejamento e migração auditável de SQLite para PostgreSQL.

O modo padrão é somente leitura. A aplicação exige confirmações explícitas,
backups fornecidos pelo operador e uma transação PostgreSQL única.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import unicodedata
from collections import defaultdict
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import psycopg
from sqlalchemy.exc import SQLAlchemyError

BASE_DIR = Path(__file__).resolve().parents[1]
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

SQLITE_PATH = BASE_DIR / "data" / "tan_news.db"
BACKUP_DIR = BASE_DIR / "backups"

ARTICLE_COLUMNS = (
    "portal_nome", "url", "titulo", "lead", "corpo_texto", "publicado_em",
    "categoria", "idioma", "processado_status", "criado_em", "cluster_id",
    "sentimento", "intensidade_sentimento", "justificativa_sentimento",
    "embedding_json", "texto_final", "polymarket_pergunta",
    "polymarket_prob_sim", "polymarket_prob_nao", "polymarket_gatilho",
    "polymarket_prazo_dias", "macro_tema", "aprovado_curador",
    "ner_termos", "ner_categorias", "ner_tem_estrategico",
)
EDITION_COLUMNS = (
    "data_edicao", "status", "titulo", "resumo", "conteudo_json",
    "html_newsletter", "criado_em", "atualizado_em",
)
DAILY_COLUMNS = (
    "data_edicao", "posicao", "cluster_id", "artigo_central_id",
    "macro_tema", "score", "aprovado", "criado_em",
)
ARTICLE_REFERENCE_KEYS = {
    "artigo_central_id",
    "artigo_id",
    "article_id",
    "related_article_id",
}
TRACKING_QUERY_KEYS = {
    "fbclid",
    "gclid",
    "gbraid",
    "mc_cid",
    "mc_eid",
    "igshid",
    "yclid",
}


def normalizar_url(url: str) -> str:
    """Normaliza host, porta padrão, fragmento e parâmetros de rastreamento."""
    limpa = (url or "").strip()
    try:
        partes = urlsplit(limpa)
    except ValueError:
        return ""
    if not partes.scheme or not partes.netloc or not partes.hostname:
        return limpa

    esquema = partes.scheme.lower()
    host = partes.hostname.lower()
    if ":" in host and not host.startswith("["):
        host = f"[{host}]"
    try:
        porta = partes.port
    except ValueError:
        return limpa
    if porta and not (esquema == "http" and porta == 80) and not (
        esquema == "https" and porta == 443
    ):
        host = f"{host}:{porta}"

    query = [
        (chave, valor)
        for chave, valor in parse_qsl(partes.query, keep_blank_values=True)
        if not chave.lower().startswith("utm_")
        and chave.lower() not in TRACKING_QUERY_KEYS
    ]
    query.sort()
    caminho = partes.path.rstrip("/") or "/"
    return urlunsplit((esquema, host, caminho, urlencode(query), ""))


def hash_conteudo(conteudo: Any) -> str | None:
    """Retorna hash de texto suficientemente longo para ser sinal de duplicidade."""
    if not isinstance(conteudo, str):
        return None
    normalizado = _texto_normalizado(conteudo)
    if len(normalizado) < 120:
        return None
    return hashlib.sha256(normalizado.encode("utf-8")).hexdigest()


def _texto_normalizado(texto: Any) -> str:
    if not isinstance(texto, str):
        return ""
    return unicodedata.normalize("NFKC", " ".join(texto.split())).casefold()


def _json_canonico(valor: Any) -> str:
    return json.dumps(valor, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str)


def _ler_json(valor: Any, contexto: str) -> Any:
    if isinstance(valor, (dict, list)):
        return valor
    if not isinstance(valor, str):
        raise ValueError(f"JSON ausente ou inválido em {contexto}.")
    try:
        return json.loads(valor)
    except json.JSONDecodeError as exc:
        raise ValueError(f"JSON inválido em {contexto}.") from exc


def _referencias_artigos(valor: Any) -> set[int]:
    return {
        int(referencia.get("artigo_id", referencia.get("id")))
        for referencia in _referencias_artigos_detalhadas(valor)
    }


def _referencias_artigos_detalhadas(
    valor: Any,
    caminho: str = "$",
) -> list[dict[str, Any]]:
    detalhes: list[dict[str, Any]] = []
    if isinstance(valor, dict):
        for chave, item in valor.items():
            if chave in ARTICLE_REFERENCE_KEYS and item is not None:
                try:
                    artigo_id = int(item)
                except (TypeError, ValueError):
                    raise ValueError(f"Referência inválida no campo {chave}.")
                detalhes.append(
                    {"caminho": f"{caminho}.{chave}", "artigo_id": artigo_id}
                )
            detalhes.extend(
                _referencias_artigos_detalhadas(item, f"{caminho}.{chave}")
            )
    elif isinstance(valor, list):
        for indice, item in enumerate(valor):
            detalhes.extend(
                _referencias_artigos_detalhadas(item, f"{caminho}[{indice}]")
            )
    return detalhes


def _remapear_referencias(valor: Any, id_map: dict[int, int]) -> Any:
    if isinstance(valor, dict):
        resultado = {}
        for chave, item in valor.items():
            if chave in ARTICLE_REFERENCE_KEYS and item is not None:
                try:
                    id_antigo = int(item)
                except (TypeError, ValueError) as exc:
                    raise ValueError(f"Referência inválida no campo {chave}.") from exc
                if id_antigo not in id_map:
                    raise ValueError(f"Artigo SQLite referenciado sem mapeamento: {id_antigo}.")
                resultado[chave] = id_map[id_antigo]
            else:
                resultado[chave] = _remapear_referencias(item, id_map)
        return resultado
    if isinstance(valor, list):
        return [_remapear_referencias(item, id_map) for item in valor]
    return valor


def carregar_sqlite(sqlite_path: Path) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    sqlite_uri = f"file:{sqlite_path.resolve().as_posix()}?mode=ro"
    with closing(sqlite3.connect(sqlite_uri, uri=True)) as conn:
        conn.row_factory = sqlite3.Row
        integrity = conn.execute("PRAGMA integrity_check").fetchone()[0]
        if integrity != "ok":
            raise ValueError(f"SQLite reprovou integrity_check: {integrity}")
        if conn.execute("PRAGMA foreign_key_check").fetchone():
            raise ValueError("SQLite contém referências de chave estrangeira inválidas.")

        tables = {
            row[0]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            )
        }
        expected_columns = {
            "artigos": set(ARTICLE_COLUMNS) | {"id"},
            "edicoes": set(EDITION_COLUMNS) | {"id"},
            "edicao_diaria": set(DAILY_COLUMNS) | {"id"},
        }
        missing_tables = set(expected_columns) - tables
        if missing_tables:
            raise ValueError(
                f"SQLite sem tabelas editoriais necessárias: {', '.join(sorted(missing_tables))}."
            )
        for tabela, expected in expected_columns.items():
            actual = {
                row[1] for row in conn.execute(f'PRAGMA table_info("{tabela}")')
            }
            if actual != expected:
                raise ValueError(
                    f"SQLite {tabela} tem colunas diferentes do contrato; "
                    f"ausentes={sorted(expected - actual)}, extras={sorted(actual - expected)}."
                )
        artigos = [
            dict(row) for row in conn.execute("SELECT * FROM artigos ORDER BY id")
        ]
        edicoes = [
            dict(row) for row in conn.execute("SELECT * FROM edicoes ORDER BY id")
        ]
        edicao_diaria = [
            dict(row) for row in conn.execute("SELECT * FROM edicao_diaria ORDER BY id")
        ]
    return artigos, edicoes, edicao_diaria


def _contagens_auxiliares_sqlite(sqlite_path: Path) -> dict[str, int | None]:
    sqlite_uri = f"file:{sqlite_path.resolve().as_posix()}?mode=ro"
    with closing(sqlite3.connect(sqlite_uri, uri=True)) as conn:
        tables = {
            row[0]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            )
        }
        return {
            tabela: (
                int(conn.execute(f'SELECT COUNT(*) FROM "{tabela}"').fetchone()[0])
                if tabela in tables
                else None
            )
            for tabela in ("coleta_execucoes", "monitor_execucoes")
        }


def _metadados_tabelas(cur: Any, tabelas: tuple[str, ...]) -> dict[str, dict[str, dict[str, Any]]]:
    metadados = {}
    for tabela in tabelas:
        cur.execute(
            """
            SELECT column_name, is_nullable, column_default, data_type, is_identity
            FROM information_schema.columns
            WHERE table_schema = current_schema() AND table_name = %s
            """,
            (tabela,),
        )
        metadados[tabela] = {
            row[0]: {
                "nullable": row[1] == "YES",
                "default": row[2],
                "data_type": row[3],
                "identity": row[4] == "YES",
            }
            for row in cur.fetchall()
        }
    return metadados


def _colunas_tabela(cur: Any, tabela: str) -> set[str]:
    cur.execute(
        """
        SELECT column_name
        FROM information_schema.columns
        WHERE table_schema = current_schema() AND table_name = %s
        """,
        (tabela,),
    )
    return {row[0] for row in cur.fetchall()}


def carregar_snapshot_neon(cur: Any) -> dict[str, Any]:
    tabelas = ("artigos", "edicoes", "edicao_diaria")
    colunas = {
        tabela: _colunas_tabela(cur, tabela)
        for tabela in tabelas
    }
    metadados_colunas = _metadados_tabelas(cur, tabelas)
    article_select = ", ".join(("id", *ARTICLE_COLUMNS))
    cur.execute(f"SELECT {article_select} FROM artigos ORDER BY id")
    artigos = [
        dict(zip(("id", *ARTICLE_COLUMNS), row))
        for row in cur.fetchall()
    ]

    cur.execute(
        """
        SELECT id, data_edicao, status, titulo, resumo, conteudo_json,
               html_newsletter, criado_em, atualizado_em
        FROM edicoes
        """
    )
    edicoes = [
        dict(zip(("id", *EDITION_COLUMNS), row))
        for row in cur.fetchall()
    ]

    cur.execute(
        """
        SELECT id, data_edicao, posicao, cluster_id, artigo_central_id,
               macro_tema, score, aprovado, criado_em
        FROM edicao_diaria
        """
    )
    edicao_diaria = [
        dict(zip(("id", *DAILY_COLUMNS), row))
        for row in cur.fetchall()
    ]
    cur.execute(
        """
        SELECT pg_get_constraintdef(oid)
        FROM pg_constraint
        WHERE conrelid = 'artigos'::regclass AND contype = 'c'
        """
    )
    checks_artigos = [str(row[0]) for row in cur.fetchall()]
    status_check = next(
        (
            check
            for check in checks_artigos
            if "processado_status" in check
            and re.search(r"\b(?:ANY|IN)\b", check, flags=re.IGNORECASE)
        ),
        None,
    )
    status_check_valores = (
        re.findall(r"'((?:[^']|'')*)'", status_check)
        if status_check
        else None
    )
    cur.execute(
        """
        SELECT schemaname, sequencename, last_value, start_value,
               increment_by, cache_size
        FROM pg_sequences
        WHERE schemaname = current_schema()
          AND sequencename = split_part(
              pg_get_serial_sequence('artigos', 'id'), '.', 2
          )
        """
    )
    sequence_row = cur.fetchone()
    article_sequence = (
        dict(
            zip(
                (
                    "schema",
                    "name",
                    "last_value",
                    "start_value",
                    "increment_by",
                    "cache_size",
                ),
                sequence_row,
            )
        )
        if sequence_row
        else None
    )
    auxiliary_counts = {}
    for tabela in ("coleta_execucoes", "monitor_execucoes"):
        cur.execute(f'SELECT COUNT(*) FROM "{tabela}"')
        auxiliary_counts[tabela] = int(cur.fetchone()[0])
    return {
        "columns": colunas,
        "column_metadata": metadados_colunas,
        "checks_artigos": checks_artigos,
        "processado_status_allowed": status_check_valores,
        "artigos": artigos,
        "edicoes": edicoes,
        "edicao_diaria": edicao_diaria,
        "article_sequence": article_sequence,
        "auxiliary_counts": auxiliary_counts,
    }


def _payload_edicao(edicao: dict[str, Any], conteudo: Any) -> dict[str, Any]:
    return {
        "data_edicao": edicao.get("data_edicao"),
        "status": edicao.get("status"),
        "titulo": edicao.get("titulo"),
        "resumo": edicao.get("resumo"),
        "conteudo_json": _json_canonico(conteudo),
        "html_newsletter": edicao.get("html_newsletter"),
        "criado_em": edicao.get("criado_em"),
        "atualizado_em": edicao.get("atualizado_em"),
    }


def _assinatura_edicao(edicao: dict[str, Any], conteudo: Any) -> str:
    return _json_canonico(_payload_edicao(edicao, conteudo))


def _payload_diario(item: dict[str, Any], artigo_id: int | None) -> dict[str, Any]:
    return {
        "data_edicao": item.get("data_edicao"),
        "posicao": item.get("posicao"),
        "cluster_id": item.get("cluster_id"),
        "artigo_central_id": artigo_id,
        "macro_tema": item.get("macro_tema"),
        "score": item.get("score"),
        "aprovado": item.get("aprovado"),
        "criado_em": item.get("criado_em"),
    }


def _assinatura_diario(item: dict[str, Any], artigo_id: int | None) -> str:
    return _json_canonico(_payload_diario(item, artigo_id))


def _valor_artigo_comparavel(campo: str, valor: Any) -> Any:
    if campo not in {"publicado_em", "criado_em"} or valor is None:
        return valor
    if isinstance(valor, str):
        try:
            valor = datetime.fromisoformat(valor.replace("Z", "+00:00"))
        except ValueError:
            return valor
    if not isinstance(valor, datetime):
        return valor
    if valor.tzinfo is None:
        return ("naive", valor.isoformat())
    return ("utc", valor.astimezone(timezone.utc).isoformat())


def _campos_artigo_divergentes(
    sqlite_artigo: dict[str, Any],
    neon_artigo: dict[str, Any],
    *,
    ignorar_url: bool = False,
) -> list[str]:
    divergentes = []
    for campo in ARTICLE_COLUMNS:
        if campo == "url" and ignorar_url:
            continue
        origem = sqlite_artigo.get(campo)
        destino = neon_artigo.get(campo)
        if campo == "url":
            iguais = normalizar_url(str(origem or "")) == normalizar_url(
                str(destino or "")
            )
        else:
            iguais = _valor_artigo_comparavel(
                campo, origem
            ) == _valor_artigo_comparavel(campo, destino)
        if not iguais:
            divergentes.append(campo)
    return divergentes


def _projetar_mapeamento_ids(
    plano_insercoes: list[dict[str, Any]],
    id_map: dict[int, int],
    sequence: dict[str, Any] | None,
) -> dict[int, int | None]:
    projetado: dict[int, int | None] = dict(id_map)
    if sequence is None:
        for item in plano_insercoes:
            for artigo_id in item["ids_sqlite"]:
                projetado[artigo_id] = None
        return projetado

    incremento = int(sequence["increment_by"])
    ultimo_id = sequence["last_value"]
    proximo_id = (
        int(sequence["start_value"])
        if ultimo_id is None
        else int(ultimo_id) + incremento
    )
    for item in plano_insercoes:
        for artigo_id in item["ids_sqlite"]:
            projetado[artigo_id] = proximo_id
        proximo_id += incremento
    return projetado


def _intervalo_mapeamentos(mapeamento: dict[int, int | None]) -> list[str]:
    pares = sorted(
        (origem, destino)
        for origem, destino in mapeamento.items()
        if destino is not None
    )
    if not pares:
        return []
    intervalos = []
    inicio_origem, inicio_destino = pares[0]
    fim_origem, fim_destino = pares[0]
    for origem, destino in pares[1:]:
        if origem == fim_origem + 1 and destino == fim_destino + 1:
            fim_origem, fim_destino = origem, destino
            continue
        intervalos.append(
            f"{inicio_origem}-{fim_origem} -> {inicio_destino}-{fim_destino}"
            if inicio_origem != fim_origem
            else f"{inicio_origem} -> {inicio_destino}"
        )
        inicio_origem = fim_origem = origem
        inicio_destino = fim_destino = destino
    intervalos.append(
        f"{inicio_origem}-{fim_origem} -> {inicio_destino}-{fim_destino}"
        if inicio_origem != fim_origem
        else f"{inicio_origem} -> {inicio_destino}"
    )
    return intervalos


def construir_plano(
    artigos: list[dict[str, Any]],
    edicoes: list[dict[str, Any]],
    edicao_diaria: list[dict[str, Any]],
    snapshot: dict[str, Any],
) -> dict[str, Any]:
    conflitos: list[str] = []
    avisos_hash: list[dict[str, Any]] = []
    grupos_hash_sqlite: dict[str, list[int]] = defaultdict(list)
    grupos_hash_identidade_sqlite: dict[tuple[str, str, str], list[int]] = defaultdict(list)
    motivos_mapeamento: dict[int, str] = {}
    referencias_conteudo: list[dict[str, Any]] = []
    referencias_diario: list[dict[str, Any]] = []
    colunas_necessarias = {
        "artigos": set(ARTICLE_COLUMNS) | {"id"},
        "edicoes": set(EDITION_COLUMNS) | {"id"},
        "edicao_diaria": set(DAILY_COLUMNS) | {"id"},
    }
    for tabela, necessarias in colunas_necessarias.items():
        ausentes = necessarias - snapshot["columns"].get(tabela, set())
        if ausentes:
            conflitos.append(f"{tabela}: colunas ausentes no Neon: {', '.join(sorted(ausentes))}")

    por_url_neon: dict[str, list[dict[str, Any]]] = defaultdict(list)
    por_hash_neon: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for artigo in snapshot["artigos"]:
        url_normalizada = normalizar_url(str(artigo.get("url") or ""))
        if url_normalizada:
            por_url_neon[url_normalizada].append(artigo)
        digest = hash_conteudo(artigo.get("corpo_texto"))
        if digest:
            por_hash_neon[digest].append(artigo)

    grupos_sqlite: dict[str, list[dict[str, Any]]] = defaultdict(list)
    ids_sqlite = {int(artigo["id"]) for artigo in artigos}
    for artigo in artigos:
        for campo, metadado in snapshot.get("column_metadata", {}).get(
            "artigos", {}
        ).items():
            if not metadado["nullable"] and artigo.get(campo) is None:
                conflitos.append(
                    f"artigo SQLite {artigo.get('id')}: {campo} é obrigatório "
                    "no Neon, mas está nulo na origem."
                )
        valores_status = snapshot.get("processado_status_allowed")
        if valores_status is not None and artigo.get("processado_status") not in valores_status:
            conflitos.append(
                f"artigo SQLite {artigo.get('id')}: processado_status "
                f"{artigo.get('processado_status')!r} não permitido pelo CHECK do Neon."
            )
        digest = hash_conteudo(artigo.get("corpo_texto"))
        if digest:
            artigo_id = int(artigo["id"])
            grupos_hash_sqlite[digest].append(artigo_id)
            grupos_hash_identidade_sqlite[
                (
                    digest,
                    str(artigo.get("portal_nome") or "").casefold(),
                    str(artigo.get("titulo") or "").strip().casefold(),
                )
            ].append(artigo_id)
        url = str(artigo.get("url") or "").strip()
        obrigatorios = ("portal_nome", "titulo", "corpo_texto", "criado_em")
        ausentes = [campo for campo in obrigatorios if not str(artigo.get(campo) or "").strip()]
        if not url or not normalizar_url(url).startswith(("http://", "https://")):
            ausentes.append("url HTTP(S)")
        if ausentes:
            conflitos.append(
                f"artigo SQLite {artigo.get('id')}: campos obrigatórios ausentes/inválidos ({', '.join(ausentes)})"
            )
            continue
        grupos_sqlite[normalizar_url(url)].append(artigo)

    id_map: dict[int, int] = {}
    novas_insercoes: list[dict[str, Any]] = []
    urls_existentes = 0
    hashes_existentes = 0
    duplicados_locais = 0
    ids_planejados: set[int] = set()

    for url_normalizada, grupo in grupos_sqlite.items():
        assinaturas = {
            _json_canonico({campo: artigo.get(campo) for campo in ARTICLE_COLUMNS})
            for artigo in grupo
        }
        if len(assinaturas) > 1:
            conflitos.append(
                f"registros SQLite com a mesma URL normalizada têm conteúdo divergente: {url_normalizada}"
            )
            continue
        destino = por_url_neon.get(url_normalizada, [])
        if len(destino) > 1:
            conflitos.append(f"URL normalizada ambígua no Neon: {url_normalizada}")
            continue
        if destino:
            divergentes = _campos_artigo_divergentes(grupo[0], destino[0])
            if divergentes:
                conflitos.append(
                    f"SQLite artigo {grupo[0]['id']} corresponde por URL normalizada "
                    f"ao Neon {destino[0]['id']}, mas diverge em "
                    f"{', '.join(divergentes)}; nenhum dos dois será sobrescrito."
                )
                continue
            for artigo in grupo:
                artigo_id = int(artigo["id"])
                id_map[artigo_id] = int(destino[0]["id"])
                motivos_mapeamento[artigo_id] = "url_normalizada_identica"
            urls_existentes += len(grupo)
            continue

        representante = grupo[0]
        if len(grupo) > 1:
            duplicados_locais += len(grupo) - 1

        digest = hash_conteudo(representante.get("corpo_texto"))
        correspondencias_hash = por_hash_neon.get(digest, []) if digest else []
        correspondencias_exatas = [
            item
            for item in correspondencias_hash
            if str(item.get("portal_nome") or "").casefold()
            == str(representante.get("portal_nome") or "").casefold()
            and str(item.get("titulo") or "").strip().casefold()
            == str(representante.get("titulo") or "").strip().casefold()
        ]
        if len(correspondencias_exatas) == 1:
            divergentes = _campos_artigo_divergentes(
                representante,
                correspondencias_exatas[0],
                ignorar_url=True,
            )
            if divergentes:
                conflitos.append(
                    f"SQLite artigo {representante['id']} corresponde por hash, "
                    f"título e portal ao Neon {correspondencias_exatas[0]['id']}, "
                    f"mas diverge em {', '.join(divergentes)}; "
                    "nenhum registro será descartado."
                )
                continue
            for artigo in grupo:
                artigo_id = int(artigo["id"])
                id_map[artigo_id] = int(correspondencias_exatas[0]["id"])
                motivos_mapeamento[artigo_id] = "hash_titulo_portal_identicos"
            hashes_existentes += len(grupo)
            continue
        if len(correspondencias_exatas) > 1:
            conflitos.append(
                f"hash de conteúdo corresponde a vários artigos Neon: IDs "
                f"{', '.join(str(item['id']) for item in correspondencias_exatas)}"
            )
            continue
        if correspondencias_hash:
            avisos_hash.append(
                {
                    "ids_sqlite": [int(item["id"]) for item in grupo],
                    "ids_neon": [int(item["id"]) for item in correspondencias_hash],
                }
            )
        novas_insercoes.append(
            {"artigo": representante, "ids_sqlite": [int(item["id"]) for item in grupo]}
        )
        ids_planejados.update(int(item["id"]) for item in grupo)

    ids_processaveis = set(id_map) | ids_planejados
    for edicao in edicoes:
        try:
            conteudo = _ler_json(
                edicao.get("conteudo_json"),
                f"edicoes SQLite id={edicao.get('id')}",
            )
            referencias = _referencias_artigos_detalhadas(conteudo)
            referencias_conteudo.extend(
                {
                    "edicao_sqlite_id": int(edicao["id"]),
                    **referencia,
                }
                for referencia in referencias
            )
            orfaos = {ref["artigo_id"] for ref in referencias} - ids_processaveis
            if orfaos:
                conflitos.append(
                    f"edição SQLite {edicao.get('id')} referencia artigos sem migração: "
                    f"{', '.join(map(str, sorted(orfaos)))}"
                )
        except ValueError as exc:
            conflitos.append(str(exc))

    for item in edicao_diaria:
        artigo_id = item.get("artigo_central_id")
        if artigo_id is not None:
            referencias_diario.append(
                {
                    "edicao_diaria_sqlite_id": int(item["id"]),
                    "artigo_id": int(artigo_id),
                }
            )
        if artigo_id is not None and int(artigo_id) not in ids_processaveis:
            conflitos.append(
                f"edicao_diaria SQLite id={item.get('id')} referencia artigo sem migração: {artigo_id}"
            )

    edicoes_neon = {
        _assinatura_edicao(
            item,
            _ler_json(item.get("conteudo_json"), f"edicoes Neon id={item.get('id')}"),
        )
        for item in snapshot["edicoes"]
    }
    edicoes_planejadas: list[dict[str, Any]] = []
    edicoes_existentes = 0
    for edicao in edicoes:
        try:
            conteudo = _ler_json(
                edicao.get("conteudo_json"),
                f"edicoes SQLite id={edicao.get('id')}",
            )
        except ValueError:
            continue
        referencias = _referencias_artigos(conteudo)
        if referencias.issubset(id_map):
            conteudo_mapeado = _remapear_referencias(conteudo, id_map)
            assinatura = _assinatura_edicao(edicao, conteudo_mapeado)
            if assinatura in edicoes_neon:
                edicoes_existentes += 1
                continue
            edicoes_neon.add(assinatura)
        edicoes_planejadas.append({"edicao": edicao, "conteudo": conteudo})

    diario_neon = {}
    for item in snapshot["edicao_diaria"]:
        posicao = item.get("posicao")
        if posicao is None:
            conflitos.append(
                f"edicao_diaria Neon id={item.get('id')} sem posição."
            )
            continue
        diario_neon[(str(item.get("data_edicao")), int(posicao))] = item
    diario_planejado: list[dict[str, Any]] = []
    diario_existente = 0
    for item in edicao_diaria:
        posicao = item.get("posicao")
        if posicao is None:
            conflitos.append(
                f"edicao_diaria SQLite id={item.get('id')} sem posição."
            )
            continue
        chave = (str(item.get("data_edicao")), int(posicao))
        existente = diario_neon.get(chave)
        artigo_id = item.get("artigo_central_id")
        artigo_mapeado = id_map.get(int(artigo_id)) if artigo_id is not None else None
        if existente:
            if artigo_id is not None and int(artigo_id) not in id_map:
                conflitos.append(
                    f"edicao_diaria ({chave[0]}, posição {chave[1]}) já existe no Neon e "
                    "depende de um ID SQLite ainda não resolvido"
                )
                continue
            if _assinatura_diario(existente, existente.get("artigo_central_id")) == _assinatura_diario(item, artigo_mapeado):
                diario_existente += 1
                continue
            conflitos.append(
                f"conflito de conteúdo em edicao_diaria ({chave[0]}, posição {chave[1]}); "
                "nenhum registro será sobrescrito"
            )
            continue
        diario_neon[chave] = item
        diario_planejado.append(item)

    ids_neon = {int(item["id"]) for item in snapshot["artigos"]}
    mapeamento_projetado = _projetar_mapeamento_ids(
        novas_insercoes,
        id_map,
        snapshot.get("article_sequence"),
    )
    grupos_hash_duplicados = [
        ids for ids in grupos_hash_sqlite.values() if len(ids) > 1
    ]
    grupos_hash_identidade_duplicados = [
        ids for ids in grupos_hash_identidade_sqlite.values() if len(ids) > 1
    ]
    return {
        "conflitos": conflitos,
        "avisos_hash": avisos_hash,
        "grupos_hash_duplicados_sqlite": grupos_hash_duplicados,
        "grupos_hash_identidade_duplicados_sqlite": grupos_hash_identidade_duplicados,
        "novas_insercoes": novas_insercoes,
        "id_map": id_map,
        "motivos_mapeamento": motivos_mapeamento,
        "mapeamento_projetado": mapeamento_projetado,
        "ids_colisao_numerica": sorted(ids_sqlite & ids_neon),
        "referencias_conteudo": referencias_conteudo,
        "referencias_diario": referencias_diario,
        "ids_sqlite": ids_sqlite,
        "urls_existentes": urls_existentes,
        "hashes_existentes": hashes_existentes,
        "duplicados_locais": duplicados_locais,
        "edicoes_planejadas": edicoes_planejadas,
        "edicoes_existentes": edicoes_existentes,
        "diario_planejado": diario_planejado,
        "diario_existente": diario_existente,
    }


def _inserir_artigos(cur: Any, plano: dict[str, Any]) -> int:
    inseridos = 0
    campos = ", ".join(ARTICLE_COLUMNS)
    placeholders = ", ".join(["%s"] * len(ARTICLE_COLUMNS))
    sql = f"INSERT INTO artigos ({campos}) VALUES ({placeholders}) ON CONFLICT (url) DO NOTHING RETURNING id"

    for item in plano["novas_insercoes"]:
        artigo = item["artigo"]
        valores = []
        for campo in ARTICLE_COLUMNS:
            valor = artigo.get(campo)
            if campo == "processado_status" and not valor:
                valor = "pendente"
            elif campo == "categoria" and not valor:
                valor = "geral"
            elif campo == "idioma" and not valor:
                valor = "pt"
            elif campo in {"aprovado_curador", "ner_tem_estrategico"} and valor is None:
                valor = 0
            valores.append(valor)

        cur.execute(sql, valores)
        retorno = cur.fetchone()
        if retorno:
            novo_id = int(retorno[0])
            inseridos += 1
            motivo = "inserido"
        else:
            cur.execute(
                f"SELECT id, {campos} FROM artigos WHERE url = %s",
                (artigo["url"],),
            )
            existente = cur.fetchone()
            if not existente:
                raise RuntimeError("Conflito de URL sem artigo correspondente no Neon.")
            artigo_neon = {
                str(campo): valor
                for campo, valor in zip(("id", *ARTICLE_COLUMNS), existente)
            }
            divergentes = _campos_artigo_divergentes(artigo, artigo_neon)
            if divergentes:
                raise RuntimeError("Artigo concorrente com conteúdo diferente; transação abortada.")
            novo_id = int(artigo_neon["id"])
            motivo = "url_idempotente_identica"
        for id_sqlite in item["ids_sqlite"]:
            plano["id_map"][id_sqlite] = novo_id
            plano["motivos_mapeamento"][id_sqlite] = motivo
    return inseridos


def _inserir_edicoes(cur: Any, plano: dict[str, Any], snapshot: dict[str, Any]) -> int:
    assinaturas = {
        _assinatura_edicao(
            item,
            _ler_json(item.get("conteudo_json"), f"edicoes Neon id={item.get('id')}"),
        )
        for item in snapshot["edicoes"]
    }
    inseridos = 0
    for item in plano["edicoes_planejadas"]:
        edicao = item["edicao"]
        conteudo = _remapear_referencias(item["conteudo"], plano["id_map"])
        assinatura = _assinatura_edicao(edicao, conteudo)
        if assinatura in assinaturas:
            continue
        valores = [edicao.get(campo) for campo in EDITION_COLUMNS]
        valores[4] = _json_canonico(conteudo)
        cur.execute(
            f"INSERT INTO edicoes ({', '.join(EDITION_COLUMNS)}) "
            f"VALUES ({', '.join(['%s'] * len(EDITION_COLUMNS))}) RETURNING id",
            valores,
        )
        cur.fetchone()
        assinaturas.add(assinatura)
        inseridos += 1
    return inseridos


def _inserir_edicao_diaria(cur: Any, plano: dict[str, Any], snapshot: dict[str, Any]) -> int:
    existentes = {}
    for item in snapshot["edicao_diaria"]:
        posicao = item.get("posicao")
        if posicao is None:
            raise RuntimeError(
                f"edicao_diaria Neon id={item.get('id')} sem posição."
            )
        existentes[(str(item.get("data_edicao")), int(posicao))] = item
    inseridos = 0
    for item in plano["diario_planejado"]:
        artigo_id = item.get("artigo_central_id")
        novo_artigo_id = plano["id_map"].get(int(artigo_id)) if artigo_id is not None else None
        posicao = item.get("posicao")
        if posicao is None:
            raise RuntimeError(
                f"edicao_diaria SQLite id={item.get('id')} sem posição."
            )
        chave = (str(item.get("data_edicao")), int(posicao))
        atual = existentes.get(chave)
        if atual:
            if _assinatura_diario(atual, atual.get("artigo_central_id")) == _assinatura_diario(item, novo_artigo_id):
                continue
            raise RuntimeError(
                f"Conflito de edicao_diaria em {chave[0]}, posição {chave[1]}."
            )
        valores = [item.get(campo) for campo in DAILY_COLUMNS]
        valores[3] = novo_artigo_id
        cur.execute(
            f"INSERT INTO edicao_diaria ({', '.join(DAILY_COLUMNS)}) "
            f"VALUES ({', '.join(['%s'] * len(DAILY_COLUMNS))}) "
            "ON CONFLICT (data_edicao, posicao) DO NOTHING RETURNING id",
            valores,
        )
        retorno = cur.fetchone()
        if retorno:
            inseridos += 1
        else:
            cur.execute(
                """
                SELECT id, data_edicao, posicao, cluster_id, artigo_central_id,
                       macro_tema, score, aprovado, criado_em
                FROM edicao_diaria WHERE data_edicao = %s AND posicao = %s
                """,
                chave,
            )
            retorno_atual = cur.fetchone()
            atual = (
                {
                    str(campo): valor
                    for campo, valor in zip(("id", *DAILY_COLUMNS), retorno_atual)
                }
                if retorno_atual
                else None
            )
            if not atual or _assinatura_diario(atual, atual.get("artigo_central_id")) != _assinatura_diario(item, novo_artigo_id):
                raise RuntimeError(
                    f"Conflito concorrente em edicao_diaria {chave[0]}, posição {chave[1]}."
                )
        existentes[chave] = _payload_diario(item, novo_artigo_id)
    return inseridos


def _sha256_arquivo(caminho: Path) -> str:
    digest = hashlib.sha256()
    with caminho.open("rb") as arquivo:
        for bloco in iter(lambda: arquivo.read(1024 * 1024), b""):
            digest.update(bloco)
    return digest.hexdigest()


def _validar_backup_sqlite(sqlite_path: Path, backup_path: Path) -> None:
    if backup_path.resolve() == sqlite_path.resolve():
        raise ValueError("--backup-sqlite precisa ser distinto do banco SQLite de origem.")
    if not backup_path.is_file() or backup_path.stat().st_size == 0:
        raise ValueError("--backup-sqlite precisa existir e não pode estar vazio.")
    origem = carregar_sqlite(sqlite_path)
    backup = carregar_sqlite(backup_path)
    if origem != backup:
        raise ValueError(
            "O backup SQLite não contém os mesmos registros editoriais da origem."
        )
    if _contagens_auxiliares_sqlite(sqlite_path) != _contagens_auxiliares_sqlite(
        backup_path
    ):
        raise ValueError(
            "O backup SQLite não contém as mesmas contagens auxiliares da origem."
        )


def _validar_backup_neon(backup_path: Path) -> None:
    if not backup_path.is_file() or backup_path.stat().st_size == 0:
        raise ValueError("--backup-neon precisa existir e não pode estar vazio.")
    pg_restore = shutil.which("pg_restore")
    if not pg_restore:
        raise RuntimeError(
            "pg_restore não está instalado; não é possível validar um backup PostgreSQL restaurável."
        )
    try:
        resultado = subprocess.run(
            [pg_restore, "--list", str(backup_path)],
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise RuntimeError(
            "Não foi possível validar o backup PostgreSQL com pg_restore."
        ) from exc
    if resultado.returncode != 0:
        raise ValueError(
            "--backup-neon não é um dump PostgreSQL restaurável reconhecido por pg_restore."
        )


def _estado_migrations_neon(neon_url: str) -> dict[str, Any]:
    from coleta.db import DatabaseManager
    from coleta.migrations.runner import MigrationRunner, compare_schema

    manager = DatabaseManager(
        database_url=neon_url,
        read_only=True,
        validate_schema=False,
    )
    try:
        if manager.engine is None:
            raise RuntimeError("Não foi possível abrir o engine PostgreSQL somente leitura.")
        runner = MigrationRunner(manager.engine, "postgresql")
        status = runner.status()
        with manager.engine.connect() as connection:
            erros_schema = runner._known_legacy_schema_errors(connection)
            erros_schema_atual = compare_schema(
                connection,
                "postgresql",
                runner.migrations[-1].expected_schema,
            )
        schema_valido = not erros_schema or not erros_schema_atual
        return {
            "managed": bool(status["managed"]),
            "current_version": status["current_version"],
            "latest_version": status["latest_version"],
            "pending": [
                migration.migration_id for migration in status["pending"]
            ],
            "errors": list(status["errors"]),
            "schema_valid": schema_valido,
            "known_legacy_schema": not erros_schema and bool(erros_schema_atual),
            "schema_errors": (
                erros_schema_atual if erros_schema else []
            ),
        }
    finally:
        manager.close()


def _transacao_somente_leitura(cur: Any) -> bool:
    cur.execute("SHOW transaction_read_only")
    row = cur.fetchone()
    if row is None:
        raise RuntimeError("O PostgreSQL não informou o modo da transação.")
    return str(row[0]).lower() == "on"


def _salvar_relatorio(caminho: Path, relatorio: dict[str, Any]) -> None:
    caminho.write_text(
        json.dumps(relatorio, ensure_ascii=False, indent=2, default=str) + "\n",
        encoding="utf-8",
    )


def _resumo(
    plano: dict[str, Any],
    totais: dict[str, int],
    estado_migrations: dict[str, Any],
) -> None:
    print("=== PLANO SQLITE -> NEON ===")
    print(f"Artigos SQLite: {totais['artigos_sqlite']}")
    print(f"Artigos encontrados no Neon: {totais['artigos_neon']}")
    print(
        "Artigos no Neon após aplicação (estimativa): "
        f"{totais['artigos_neon'] + len(plano['novas_insercoes'])}"
    )
    print(f"Artigos já correspondentes por URL: {plano['urls_existentes']}")
    print(f"Artigos já correspondentes por hash + título + portal: {plano['hashes_existentes']}")
    print(f"Artigos novos candidatos: {len(plano['novas_insercoes'])}")
    print(f"Registros SQLite agrupados como duplicados exatos: {plano['duplicados_locais']}")
    print(
        "Grupos SQLite com hash repetido (apenas sinalização, sem descarte): "
        f"{len(plano['grupos_hash_duplicados_sqlite'])}"
    )
    print(
        "Grupos com hash, título e portal repetidos (sem descarte): "
        f"{len(plano['grupos_hash_identidade_duplicados_sqlite'])}"
    )
    print(
        "IDs numéricos de origem que colidem com IDs existentes no Neon: "
        f"{plano['ids_colisao_numerica']}"
    )
    print(
        "Mapeamento projetado (a confirmar por INSERT ... RETURNING): "
        f"{_intervalo_mapeamentos(plano['mapeamento_projetado'])}"
    )
    for artigo_id in plano["ids_colisao_numerica"]:
        destino = plano["mapeamento_projetado"].get(artigo_id)
        print(f"  ID SQLite {artigo_id} -> ID Neon projetado {destino}")
    referencias = [
        (
            f"edição SQLite {item['edicao_sqlite_id']} {item['caminho']}: "
            f"artigo {item['artigo_id']} -> "
            f"{plano['mapeamento_projetado'].get(item['artigo_id'])}"
        )
        for item in plano["referencias_conteudo"]
    ]
    referencias.extend(
        (
            f"posição diária SQLite {item['edicao_diaria_sqlite_id']}: "
            f"artigo {item['artigo_id']} -> "
            f"{plano['mapeamento_projetado'].get(item['artigo_id'])}"
        )
        for item in plano["referencias_diario"]
    )
    print(f"Referências editoriais a remapear: {len(referencias)}")
    for referencia in referencias:
        print(f"  {referencia}")
    print(f"Edições SQLite: {totais['edicoes_sqlite']}")
    print(f"Edições encontradas no Neon: {totais['edicoes_neon']}")
    print(f"Edições já presentes integralmente: {plano['edicoes_existentes']}")
    print(f"Edições candidatas: {len(plano['edicoes_planejadas'])}")
    print(f"Posições diárias SQLite: {totais['diario_sqlite']}")
    print(f"Posições diárias encontradas no Neon: {totais['diario_neon']}")
    print(f"Posições diárias já presentes: {plano['diario_existente']}")
    print(f"Posições diárias candidatas: {len(plano['diario_planejado'])}")
    coleta_sqlite = (
        str(totais["coleta_sqlite"])
        if totais["coleta_sqlite"] is not None
        else "tabela ausente"
    )
    monitor_sqlite = (
        str(totais["monitor_sqlite"])
        if totais["monitor_sqlite"] is not None
        else "tabela ausente"
    )
    print(f"Execuções de coleta no SQLite (não migradas por este script): {coleta_sqlite}")
    print(f"Execuções de monitoramento no SQLite (não migradas por este script): {monitor_sqlite}")
    print(
        "Execuções já existentes no Neon, preservadas: "
        f"coleta={totais['coleta_neon']}, monitoramento={totais['monitor_neon']}"
    )
    print(
        "Schema migrations Neon: "
        f"managed={estado_migrations['managed']}, "
        f"versão={estado_migrations['current_version']}, "
        f"latest={estado_migrations['latest_version']}, "
        f"pendentes={estado_migrations['pending']}"
    )
    if not estado_migrations["managed"]:
        print(
            "Baseline validado necessário antes de qualquer aplicação; "
            f"schema pré-migração reconhecido={estado_migrations['schema_valid']}."
        )
    if estado_migrations["schema_errors"]:
        for erro in estado_migrations["schema_errors"]:
            print(f"  Divergência de schema: {erro}")
    print(f"Artigos com possível coincidência de hash para revisão: {len(plano['avisos_hash'])}")
    for aviso in plano["avisos_hash"]:
        print(
            "  Revisar possível cópia: SQLite "
            f"{aviso['ids_sqlite']} / Neon {aviso['ids_neon']}."
        )
    if plano["conflitos"]:
        print(f"Conflitos bloqueadores: {len(plano['conflitos'])}")
        for conflito in plano["conflitos"]:
            print(f"  - {conflito}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Migração auditável SQLite -> Neon PostgreSQL.")
    parser.add_argument("--sqlite", type=Path, default=SQLITE_PATH)
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Simula somente leitura; é o comportamento padrão.",
    )
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--confirm-neon", action="store_true")
    parser.add_argument("--confirm-production-read", action="store_true")
    parser.add_argument("--confirm-production-write", action="store_true")
    parser.add_argument("--backup-sqlite", type=Path)
    parser.add_argument("--backup-neon", type=Path)
    args = parser.parse_args(argv)
    backup_sqlite = args.backup_sqlite
    backup_neon = args.backup_neon

    if args.dry_run and args.execute:
        print("ERRO: --dry-run não pode ser combinado com --execute.")
        return 2
    if not args.sqlite.exists():
        print(f"ERRO: SQLite não encontrado: {args.sqlite}")
        return 2
    if not args.confirm_production_read:
        print("ERRO: use --confirm-production-read para autorizar a consulta.")
        return 2
    if args.execute:
        if not (args.confirm_neon and args.confirm_production_write):
            print("ERRO: --execute exige --confirm-neon e --confirm-production-write.")
            return 2
        if os.getenv("TAN_ALLOW_PRODUCTION_MIGRATION") != "CONFIRM_NEON_MIGRATION":
            print("ERRO: TAN_ALLOW_PRODUCTION_MIGRATION não contém a confirmação exigida.")
            return 2
        if backup_sqlite is None or backup_neon is None:
            print("ERRO: --execute exige --backup-sqlite e --backup-neon atuais.")
            return 2

    try:
        relatorio_path: Path | None = None
        relatorio: dict[str, Any] = {}
        transacao_commitada = False
        from coleta.config import require_production_read_url

        neon_url = require_production_read_url()
        estado_migrations = _estado_migrations_neon(neon_url)
        if args.execute and (
            not estado_migrations["managed"]
            or estado_migrations["errors"]
            or estado_migrations["current_version"]
            != estado_migrations["latest_version"]
            or estado_migrations["pending"]
            or not estado_migrations["schema_valid"]
        ):
            raise RuntimeError(
                "Aplicação bloqueada: schema_migrations precisa estar validado "
                "na versão mais recente antes da migração de dados."
            )
        if args.execute:
            if backup_sqlite is None or backup_neon is None:
                raise RuntimeError("Backups obrigatórios não foram fornecidos.")
            _validar_backup_sqlite(args.sqlite, backup_sqlite)
            _validar_backup_neon(backup_neon)
        artigos, edicoes, edicao_diaria = carregar_sqlite(args.sqlite)
        auxiliares_sqlite = _contagens_auxiliares_sqlite(args.sqlite)
        modo_leitura = not args.execute
        opcoes = "-c default_transaction_read_only=on" if modo_leitura else None
        with psycopg.connect(neon_url, options=opcoes) as neon:
            with neon.cursor() as cur:
                if args.execute:
                    cur.execute("SET TRANSACTION ISOLATION LEVEL SERIALIZABLE")
                    cur.execute(
                        "SELECT pg_advisory_xact_lock(hashtext('tan.sqlite-to-neon-migration'))"
                    )
                snapshot = carregar_snapshot_neon(cur)
                plano = construir_plano(artigos, edicoes, edicao_diaria, snapshot)
                if not estado_migrations["schema_valid"]:
                    plano["conflitos"].append(
                        "schema do Neon não corresponde ao schema canônico nem ao "
                        "perfil legado conhecido; migração bloqueada."
                    )
                totais = {
                    "artigos_sqlite": len(artigos),
                    "edicoes_sqlite": len(edicoes),
                    "diario_sqlite": len(edicao_diaria),
                    "artigos_neon": len(snapshot["artigos"]),
                    "edicoes_neon": len(snapshot["edicoes"]),
                    "diario_neon": len(snapshot["edicao_diaria"]),
                    "coleta_sqlite": auxiliares_sqlite["coleta_execucoes"],
                    "monitor_sqlite": auxiliares_sqlite["monitor_execucoes"],
                    "coleta_neon": snapshot["auxiliary_counts"]["coleta_execucoes"],
                    "monitor_neon": snapshot["auxiliary_counts"]["monitor_execucoes"],
                }
                _resumo(plano, totais, estado_migrations)
                if plano["conflitos"]:
                    print("Migração bloqueada; nenhum dado será alterado.")
                    return 2
                if not args.execute:
                    if modo_leitura:
                        if not _transacao_somente_leitura(cur):
                            raise RuntimeError("A conexão de simulação não está em modo somente leitura.")
                    print("Nenhuma alteração realizada (simulação somente leitura).")
                    return 0

                if backup_sqlite is None or backup_neon is None:
                    raise RuntimeError("Backups obrigatórios não foram fornecidos.")
                backup_sqlite_validado = backup_sqlite
                backup_neon_validado = backup_neon
                if _transacao_somente_leitura(cur):
                    raise RuntimeError("A transação de aplicação não permite escrita.")

                BACKUP_DIR.mkdir(parents=True, exist_ok=True)
                timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
                relatorio_path = BACKUP_DIR / f"migracao_sqlite_neon_{timestamp}.json"
                hashes_backups = {
                    "sqlite_sha256": _sha256_arquivo(backup_sqlite_validado),
                    "neon_sha256": _sha256_arquivo(backup_neon_validado),
                }
                relatorio = {
                    "status": "em_execucao",
                    "criado_em_utc": datetime.now(timezone.utc).isoformat(),
                    "sqlite": str(args.sqlite.resolve()),
                    "backups": {
                        "sqlite": str(backup_sqlite_validado.resolve()),
                        "neon": str(backup_neon_validado.resolve()),
                        **hashes_backups,
                    },
                    "contagens_origem": totais,
                }
                with relatorio_path.open("x", encoding="utf-8") as arquivo:
                    json.dump(relatorio, arquivo, ensure_ascii=False, indent=2)
                    arquivo.write("\n")

                artigos_inseridos = _inserir_artigos(cur, plano)
                edicoes_inseridas = _inserir_edicoes(cur, plano, snapshot)
                diario_inserido = _inserir_edicao_diaria(cur, plano, snapshot)

        transacao_commitada = True
        relatorio.update(
            {
                "status": "concluida",
                "concluido_em_utc": datetime.now(timezone.utc).isoformat(),
                "migrados": {
                    "artigos": artigos_inseridos,
                    "edicoes": edicoes_inseridas,
                    "edicao_diaria": diario_inserido,
                },
                "total_mapeamentos_artigos": len(plano["id_map"]),
                "mapeamentos_artigos": {
                    str(origem): destino
                    for origem, destino in sorted(plano["id_map"].items())
                },
                "motivos_mapeamento": {
                    str(origem): motivo
                    for origem, motivo in sorted(
                        plano["motivos_mapeamento"].items()
                    )
                },
            }
        )
        _salvar_relatorio(relatorio_path, relatorio)
        print(
            "Migração concluída em uma transação. "
            f"Artigos: {artigos_inseridos}; edições: {edicoes_inseridas}; "
            f"posições diárias: {diario_inserido}."
        )
        print(f"Relatório local: {relatorio_path}")
        return 0
    except (
        OSError,
        sqlite3.Error,
        psycopg.Error,
        SQLAlchemyError,
        RuntimeError,
        ValueError,
    ) as exc:
        if relatorio_path and relatorio and not transacao_commitada:
            relatorio.update(
                {
                    "status": "rollback",
                    "falha": type(exc).__name__,
                    "atualizado_em_utc": datetime.now(timezone.utc).isoformat(),
                }
            )
            try:
                _salvar_relatorio(relatorio_path, relatorio)
            except OSError:
                print("ERRO: não foi possível registrar o rollback no relatório local.")
        if transacao_commitada:
            print(
                "ERRO: transação concluída, mas o relatório local não pôde ser "
                f"atualizado ({type(exc).__name__})."
            )
        else:
            detalhe = f": {exc}" if isinstance(exc, RuntimeError) else ""
            print(
                "ERRO: migração interrompida e transação revertida "
                f"({type(exc).__name__}){detalhe}."
            )
        return 1


if __name__ == "__main__":
    sys.exit(main())
