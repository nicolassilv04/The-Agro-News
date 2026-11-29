"""
Backup somente leitura dos registros artificiais identificados no Neon.

O diretório backups/ é ignorado pelo Git. Nenhuma operação de escrita é executada.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import psycopg

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from coleta.config import require_production_read_url

BACKUP_DIR = ROOT / "backups"
INICIO_TESTES = "2026-11-29T12:49:00+00:00"
FIM_TESTES = "2026-11-29T12:55:00+00:00"


ARTIGO_URLS = [
    "https://example.com/artigo-sinc-1",
    "https://agfeed.com.br/noticia-exemplo-01",
    "https://canalrural.com.br/noticia-1",
    "https://canalrural.com.br/noticia-2",
    "https://portal.com/n1",
    "https://agro.com/perene-01",
    "https://beefpoint.com.br/noticia-a",
    "https://beefpoint.com.br/noticia-b",
    "https://theagribiz.com/mercado/soja-alta-historica",
]


def json_default(value):
    if isinstance(value, (datetime,)):
        return value.isoformat()
    return str(value)


def fetch_records(cursor):
    if cursor.description is None:
        raise RuntimeError("A consulta de backup não retornou colunas.")
    columns = [column.name for column in cursor.description]
    return [dict(zip(columns, row)) for row in cursor.fetchall()]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Cria backup somente leitura de fixtures Neon.")
    parser.add_argument("--confirm-production-read", action="store_true")
    args = parser.parse_args(argv)
    if not args.confirm_production_read:
        print("ERRO: use --confirm-production-read para autorizar a consulta.")
        return 2
    try:
        url = require_production_read_url()
    except (RuntimeError, ValueError) as exc:
        print(f"ERRO: {exc}")
        return 2

    with psycopg.connect(url, options="-c default_transaction_read_only=on") as conn:
        with conn.transaction():
            conn.execute("SET TRANSACTION READ ONLY")
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT * FROM artigos
                    WHERE url = ANY(%s)
                       OR url LIKE 'https://agro.com/noticia-ciclo-%%'
                    ORDER BY id
                    """,
                    (ARTIGO_URLS,),
                )
                artigos = fetch_records(cur)

                cur.execute(
                    """
                    SELECT * FROM coleta_execucoes
                    WHERE inicio_em >= %s AND inicio_em < %s
                    ORDER BY id
                    """,
                    (INICIO_TESTES, FIM_TESTES),
                )
                coletadas = fetch_records(cur)

                cur.execute(
                    """
                    SELECT * FROM monitor_execucoes
                    WHERE verificado_em >= %s AND verificado_em < %s
                    ORDER BY id
                    """,
                    (INICIO_TESTES, FIM_TESTES),
                )
                monitoradas = fetch_records(cur)

                cur.execute(
                    """
                    SELECT * FROM edicoes
                    WHERE criado_em >= %s AND criado_em < %s
                    ORDER BY id
                    """,
                    (INICIO_TESTES, FIM_TESTES),
                )
                edicoes = fetch_records(cur)

                cur.execute(
                    """
                    SELECT * FROM edicao_diaria
                    WHERE criado_em >= %s AND criado_em < %s
                    ORDER BY id
                    """,
                    (INICIO_TESTES, FIM_TESTES),
                )
                edicoes_diarias = fetch_records(cur)

    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    path = BACKUP_DIR / f"neon_registros_teste_{stamp}.json"
    payload = {
        "gerado_em": datetime.now(timezone.utc).isoformat(),
        "origem": "Neon PostgreSQL",
        "tabelas": {
            "artigos": artigos,
            "coleta_execucoes": coletadas,
            "monitor_execucoes": monitoradas,
            "edicoes": edicoes,
            "edicao_diaria": edicoes_diarias,
        },
        "quantidades": {
            "artigos": len(artigos),
            "coleta_execucoes": len(coletadas),
            "monitor_execucoes": len(monitoradas),
            "edicoes": len(edicoes),
            "edicao_diaria": len(edicoes_diarias),
        },
    }
    with path.open("x", encoding="utf-8") as backup_file:
        backup_file.write(
            json.dumps(payload, ensure_ascii=False, indent=2, default=json_default)
        )
    print(f"Backup criado: {path}")
    print(json.dumps(payload["quantidades"], ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
