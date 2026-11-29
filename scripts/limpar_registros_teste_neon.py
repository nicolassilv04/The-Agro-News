"""
Simulação/limpeza estritamente limitada ao snapshot de fixtures confirmado.

Sem --apply, a conexão é READ ONLY. Aplicação exige flag, confirmação por
variável de ambiente e igualdade integral com o backup revisado.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

import psycopg

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from coleta.config import require_production_read_url


BACKUP_PATH = ROOT / "backups" / "neon_registros_teste_20261129T132018Z.json"
BACKUP_SHA256 = "8ad6de3a602984e26a87d5aac693b3b4869ab579e9e6872f25923e538c875d37"
INICIO_TESTES = "2026-11-29T12:49:00+00:00"
FIM_TESTES = "2026-11-29T12:55:00+00:00"
AUTORIZACAO = "CONFIRM_DELETE_TEST_FIXTURES"

FIXTURES = {
    51: ("https://example.com/artigo-sinc-1", "Canal Rural", "Artigo Central Teste"),
    52: ("https://agfeed.com.br/noticia-exemplo-01", "AgFeed", "Primeira versão"),
    54: ("https://canalrural.com.br/noticia-1", "Canal Rural", "Notícia 1"),
    55: ("https://canalrural.com.br/noticia-2", "Canal Rural", "Notícia 2 Nova"),
    56: ("https://portal.com/n1", "PortalNormal", "T"),
    57: ("https://agro.com/perene-01", "AgroSimulado", "Titulo https://agro.com/perene-01"),
    74: ("https://beefpoint.com.br/noticia-a", "BeefPoint", "A"),
    75: ("https://beefpoint.com.br/noticia-b", "BeefPoint", "B"),
    76: (
        "https://theagribiz.com/mercado/soja-alta-historica",
        "TheAgriBiz",
        "Soja bate recorde histórico",
    ),
}
for cycle in range(16):
    FIXTURES[58 + cycle] = (
        f"https://agro.com/noticia-ciclo-{cycle}",
        "AgroSimulado",
        f"Titulo https://agro.com/noticia-ciclo-{cycle}",
    )

TABLES = {
    "artigos": "id",
    "coleta_execucoes": "id",
    "monitor_execucoes": "id",
    "edicoes": "id",
    "edicao_diaria": "id",
}


def json_default(value):
    if isinstance(value, datetime):
        return value.isoformat()
    return str(value)


def record_dict(cursor, row):
    return dict(zip((column.name for column in cursor.description), row))


def as_utc(value):
    parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def canonical_record(record):
    return json.dumps(record, sort_keys=True, ensure_ascii=False, default=json_default)


def load_and_validate_backup():
    if not BACKUP_PATH.is_file():
        raise RuntimeError(f"Backup não encontrado: {BACKUP_PATH}")
    digest = hashlib.sha256(BACKUP_PATH.read_bytes()).hexdigest()
    if digest != BACKUP_SHA256:
        raise RuntimeError("Hash do backup diverge do snapshot revisado; abortando.")

    backup = json.loads(BACKUP_PATH.read_text(encoding="utf-8"))
    tables = backup.get("tabelas", {})
    expected_counts = {
        "artigos": 25,
        "coleta_execucoes": 19,
        "monitor_execucoes": 19,
        "edicoes": 1,
        "edicao_diaria": 1,
    }
    for table, expected in expected_counts.items():
        rows = tables.get(table)
        if not isinstance(rows, list) or len(rows) != expected:
            raise RuntimeError(f"Backup inválido para {table}: esperado {expected} registros.")
        if backup.get("quantidades", {}).get(table) != expected:
            raise RuntimeError(f"Contagem declarada inválida no backup para {table}.")

    backup_articles = {row.get("id"): row for row in tables["artigos"]}
    if set(backup_articles) != set(FIXTURES):
        raise RuntimeError("IDs no backup não correspondem exatamente às fixtures aprovadas.")
    for article_id, (url, portal, title) in FIXTURES.items():
        row = backup_articles[article_id]
        if (row.get("url"), row.get("portal_nome"), row.get("titulo")) != (url, portal, title):
            raise RuntimeError(f"Fixture do artigo {article_id} diverge do backup.")

    # O único vínculo na edição diária é uma colisão histórica com artigo original 1.
    daily = tables["edicao_diaria"][0]
    if (
        daily.get("id") != 1
        or daily.get("artigo_central_id") != 1
        or daily.get("cluster_id") != "cluster-1"
        or daily.get("data_edicao") != "2026-11-29"
    ):
        raise RuntimeError("Registro de edicao_diaria não corresponde à fixture revisada.")

    return backup


def fetch_table_rows(cursor, table, ids, *, for_update):
    if table not in TABLES:
        raise RuntimeError(f"Tabela fora da lista permitida: {table}")
    suffix = " FOR UPDATE" if for_update else ""
    cursor.execute(
        f'SELECT * FROM "{table}" WHERE id = ANY(%s) ORDER BY id{suffix}',
        (ids,),
    )
    return [record_dict(cursor, row) for row in cursor.fetchall()]


def validate_live_rows(cursor, backup, *, for_update):
    snapshot = backup["tabelas"]
    live = {}
    for table in TABLES:
        expected = snapshot[table]
        ids = [row["id"] for row in expected]
        live_rows = fetch_table_rows(cursor, table, ids, for_update=for_update)
        if len(live_rows) != len(expected):
            raise RuntimeError(f"Quantidade de {table} diverge do backup; nada será removido.")
        expected_by_id = {row["id"]: row for row in expected}
        for row in live_rows:
            if canonical_record(row) != canonical_record(expected_by_id[row["id"]]):
                raise RuntimeError(
                    f"Registro {table}.id={row['id']} diverge integralmente do backup."
                )
        live[table] = live_rows

    # Confirmar timestamps e comportamento dos logs de teste.
    for table, column in (
        ("coleta_execucoes", "inicio_em"),
        ("monitor_execucoes", "verificado_em"),
        ("edicoes", "criado_em"),
        ("edicao_diaria", "criado_em"),
    ):
        for row in live[table]:
            value = row.get(column)
            if value is None or not (as_utc(INICIO_TESTES) <= as_utc(value) < as_utc(FIM_TESTES)):
                raise RuntimeError(f"Timestamp fora da janela validada em {table}.id={row['id']}.")

    # Se surgir qualquer outro registro durante a mesma janela, não inferir sua
    # origem: abortar a limpeza e exigir uma nova investigação.
    for table, column in (
        ("coleta_execucoes", "inicio_em"),
        ("monitor_execucoes", "verificado_em"),
        ("edicoes", "criado_em"),
        ("edicao_diaria", "criado_em"),
    ):
        cursor.execute(
            f'SELECT id FROM "{table}" WHERE "{column}" >= %s AND "{column}" < %s ORDER BY id',
            (INICIO_TESTES, FIM_TESTES),
        )
        window_ids = [row[0] for row in cursor.fetchall()]
        backup_ids = [row["id"] for row in snapshot[table]]
        if window_ids != backup_ids:
            raise RuntimeError(
                f"Registros adicionais/ausentes na janela em {table}; "
                "origem indeterminada, abortando."
            )

    # As 50 notícias originais têm de continuar presentes, sem seleção para limpeza.
    cursor.execute("SELECT id FROM artigos WHERE id BETWEEN 1 AND 50 ORDER BY id")
    original_ids = [row[0] for row in cursor.fetchall()]
    if original_ids != list(range(1, 51)):
        raise RuntimeError("Os artigos originais 1–50 não correspondem ao conjunto esperado.")
    if {row["id"] for row in live["artigos"]} & set(original_ids):
        raise RuntimeError("A lista de artigos candidatos intersecta os IDs originais.")

    urls = [fixture[0] for fixture in FIXTURES.values()]
    cursor.execute(
        "SELECT id, url, portal_nome, titulo, criado_em FROM artigos WHERE url = ANY(%s)",
        (urls,),
    )
    found = {row[0]: row[1:] for row in cursor.fetchall()}
    if set(found) != set(FIXTURES):
        raise RuntimeError("As URLs artificiais não correspondem exatamente ao conjunto aprovado.")
    for article_id, (url, portal, title) in FIXTURES.items():
        actual = found[article_id]
        if actual[:3] != (url, portal, title):
            raise RuntimeError(f"Identidade da fixture artigo {article_id} diverge.")
        created = str(actual[3])
        if not (as_utc(INICIO_TESTES) <= as_utc(created) < as_utc(FIM_TESTES)):
            raise RuntimeError(f"Artigo {article_id} fora da janela temporal validada.")

    # Não apagar artigos candidatos que estejam referenciados por outras edições.
    candidate_ids = sorted(FIXTURES)
    cursor.execute(
        """
        SELECT id, data_edicao, posicao, artigo_central_id
        FROM edicao_diaria
        WHERE artigo_central_id = ANY(%s)
        """,
        (candidate_ids,),
    )
    candidate_refs = cursor.fetchall()
    if candidate_refs:
        raise RuntimeError(
            f"Existem referências adicionais a artigos candidatos: {candidate_refs}"
        )

    # A fixture de edicao_diaria referencia o artigo original 1. A limpeza futura
    # pode remover somente a linha artificial; nunca o artigo referenciado.
    cursor.execute("SELECT id, url FROM artigos WHERE id = 1")
    original_article = cursor.fetchone()
    if not original_article or original_article[0] != 1:
        raise RuntimeError("Artigo original ID 1 não está presente.")

    cursor.execute(
        """
        SELECT conrelid::regclass::text, confrelid::regclass::text, conname
        FROM pg_constraint
        WHERE contype = 'f'
          AND (conrelid::regclass::text LIKE 'public.%'
               OR confrelid::regclass::text LIKE 'public.%')
        ORDER BY 1, 2, 3
        """
    )
    foreign_keys = cursor.fetchall()
    return live, original_article, foreign_keys


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--confirm-cleanup", action="store_true")
    parser.add_argument("--confirm-production-read", action="store_true")
    args = parser.parse_args(argv)
    if not args.confirm_production_read:
        print("ERRO: use --confirm-production-read para autorizar a consulta.")
        return 2

    if args.apply:
        if not args.confirm_cleanup:
            print("ERRO: --apply exige também --confirm-cleanup.")
            return 2
        if os.getenv("TAN_ALLOW_NEON_TEST_CLEANUP") != AUTORIZACAO:
            print("ERRO: TAN_ALLOW_NEON_TEST_CLEANUP não contém a confirmação exigida.")
            return 2
        if os.getenv("TAN_ALLOW_PRODUCTION_CLEANUP") != "CONFIRM_NEON_FIXTURE_CLEANUP":
            print("ERRO: TAN_ALLOW_PRODUCTION_CLEANUP não contém a confirmação exigida.")
            return 2
        if os.getenv("TEST_DATABASE_URL"):
            print("ERRO: TEST_DATABASE_URL configurada; limpeza de produção bloqueada.")
            return 2

    try:
        url = require_production_read_url()
        backup = load_and_validate_backup()
    except (RuntimeError, ValueError, OSError, json.JSONDecodeError) as exc:
        print(f"ERRO: {exc}")
        return 2

    try:
        connection = (
            psycopg.connect(url)
            if args.apply
            else psycopg.connect(
                url, options="-c default_transaction_read_only=on"
            )
        )
        with connection as conn:
            with conn.cursor() as cur:
                if not args.apply:
                    cur.execute("SET TRANSACTION READ ONLY")
                live, original_article, foreign_keys = validate_live_rows(
                    cur, backup, for_update=args.apply
                )

                print("=== PLANO DE LIMPEZA CONTROLADA ===")
                print(f"Artigos artificiais exatos: {len(live['artigos'])}")
                for row in live["artigos"]:
                    print(
                        f"  artigo id={row['id']} | {row['portal_nome']} | "
                        f"{row['titulo']} | {row['url']}"
                    )
                for table in ("coleta_execucoes", "monitor_execucoes", "edicoes", "edicao_diaria"):
                    rows = live[table]
                    print(f"{table}: {len(rows)} registro(s), IDs {[row['id'] for row in rows]}")
                    if table == "coleta_execucoes":
                        for row in rows:
                            print(
                                f"  id={row['id']} início={row['inicio_em']} "
                                f"status={row['status']} novas={row['total_novas']} "
                                f"ignoradas={row['total_ignoradas']} erros={row['total_erros']}"
                            )
                    elif table == "monitor_execucoes":
                        for row in rows:
                            print(
                                f"  id={row['id']} verificado={row['verificado_em']} "
                                f"portais={row['total_portais']} inativos={row['portais_inativos']}"
                            )
                    elif table == "edicoes":
                        for row in rows:
                            print(
                                f"  id={row['id']} data={row['data_edicao']} "
                                f"status={row['status']} título={row['titulo']}"
                            )
                    elif table == "edicao_diaria":
                        for row in rows:
                            print(
                                f"  id={row['id']} data={row['data_edicao']} "
                                f"posição={row['posicao']} cluster={row['cluster_id']} "
                                f"artigo_central_id={row['artigo_central_id']}"
                            )
                print(
                    "Relacionamento preservado: edicao_diaria.id=1 aponta para "
                    f"artigos.id={original_article[0]} ({original_article[1]}). "
                    "A limpeza futura remove apenas a linha edicao_diaria artificial."
                )
                print(f"Foreign keys declaradas em public: {len(foreign_keys)}")
                for relation in foreign_keys:
                    print(f"  FK {relation[2]}: {relation[0]} -> {relation[1]}")
                print("Artigos originais preservados: IDs 1–50 (50 registros).")
                print("Nenhum artigo fora do snapshot será removido.")

                if not args.apply:
                    print("SIMULAÇÃO: nenhuma alteração realizada.")
                    return 0

                # Cada exclusão usa IDs vindos do backup e contagem exata.
                for table in (
                    "edicao_diaria",
                    "edicoes",
                    "monitor_execucoes",
                    "coleta_execucoes",
                    "artigos",
                ):
                    ids = [row["id"] for row in live[table]]
                    if not ids:
                        continue
                    cur.execute(
                        f'DELETE FROM "{table}" WHERE id = ANY(%s)',
                        (ids,),
                    )
                    if cur.rowcount != len(ids):
                        raise RuntimeError(
                            f"Quantidade excluída divergente em {table}; transação será revertida."
                        )

                cur.execute("SELECT id FROM artigos WHERE id BETWEEN 1 AND 50 ORDER BY id")
                if [row[0] for row in cur.fetchall()] != list(range(1, 51)):
                    raise RuntimeError("Validação pós-exclusão dos artigos originais falhou.")
    except Exception as exc:
        print(f"ERRO: {exc}")
        return 1

    print("Limpeza controlada concluída; IDs originais 1–50 verificados.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
