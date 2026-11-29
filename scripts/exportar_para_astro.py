"""
Script CLI para exportação de edições aprovadas do SQLite para o Portal Astro.
Uso:
  python scripts/exportar_para_astro.py --data 2026-11-26
  python scripts/exportar_para_astro.py --todas-aprovadas
  python scripts/exportar_para_astro.py --data 2026-11-26 --force
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from coleta.db import DatabaseManager
from coleta.config import require_production_read_url
from analise.exportador_astro import ExportadorAstro

logger = logging.getLogger("scripts.exportar_para_astro")


def exportar_por_data(data_str: str, force: bool = False) -> None:
    db = DatabaseManager()
    exportador = ExportadorAstro()

    edicao = db.obter_edicao_por_data(data_str)
    if not edicao:
        logger.error("Nenhuma edição encontrada para a data '%s'.", data_str)
        sys.exit(1)

    try:
        res = exportador.exportar_edicao(edicao, forcar_status=force)
        print("\n" + "=" * 60)
        print("  EXPORTAÇÃO ASTRO CONCLUÍDA COM SUCESSO!")
        print("=" * 60)
        print(f"  Edição ID : {res['edition_id']}")
        print(f"  Data      : {res['data_edicao']}")
        print(f"  Notícias  : {len(res['noticias_exportadas'])} exportadas")
        for f in res["arquivos_gerados"]:
            print(f"    - {f}")
        print("=" * 60 + "\n")
    except Exception as exc:
        logger.error("Falha na exportação da edição %s: %s", data_str, exc)
        sys.exit(1)


def exportar_todas_aprovadas(force: bool = False) -> None:
    db = DatabaseManager()
    exportador = ExportadorAstro()

    with db.get_connection() as conn:
        cursor = conn.cursor()
        query = (
            "SELECT * FROM edicoes ORDER BY data_edicao ASC;"
            if force
            else "SELECT * FROM edicoes WHERE status IN ('aprovado', 'aprovado_curador', 'aprovado_enviado') ORDER BY data_edicao ASC;"
        )
        cursor.execute(query)
        rows = [dict(r) for r in cursor.fetchall()]

    if not rows:
        print("Nenhuma edição elegível encontrada para exportação.")
        return

    print(f"Exportando {len(rows)} edições encontradas...")
    total_sucesso = 0
    for ed in rows:
        try:
            res = exportador.exportar_edicao(ed, forcar_status=force)
            print(f"  [OK] Edição {res['data_edicao']} -> {len(res['noticias_exportadas'])} notícias")
            total_sucesso += 1
        except Exception as exc:
            print(f"  [ERRO] Edição {ed.get('data_edicao')}: {exc}")

    print(f"\nConcluído: {total_sucesso}/{len(rows)} edições exportadas.")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Exporta edições aprovadas do SQLite para o portal Astro (SSG).")
    grupo = parser.add_mutually_exclusive_group(required=True)
    grupo.add_argument(
        "--data",
        type=str,
        help="Data da edição no formato YYYY-MM-DD (ex: 2026-11-26).",
    )
    grupo.add_argument(
        "--todas-aprovadas",
        action="store_true",
        help="Exporta todas as edições com status aprovado.",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Permite exportar ignorando a checagem de status aprovado (somente para testes e preview).",
    )
    parser.add_argument("--confirm-export", action="store_true")
    parser.add_argument("--confirm-production-read", action="store_true")

    args = parser.parse_args(argv)
    if not args.confirm_export:
        print("ERRO: use --confirm-export para autorizar a gravação dos arquivos Astro.")
        return 2
    if os.getenv("TAN_ENV") == "production":
        if not args.confirm_production_read:
            print("ERRO: production exige --confirm-production-read.")
            return 2
        try:
            require_production_read_url()
        except (RuntimeError, ValueError) as exc:
            print(f"ERRO: {exc}")
            return 2
    elif os.getenv("TAN_ENV") not in {"development", "test"}:
        print("ERRO: defina TAN_ENV explicitamente.")
        return 2

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

    if args.data:
        exportar_por_data(args.data, force=args.force)
    elif args.todas_aprovadas:
        exportar_todas_aprovadas(force=args.force)
    return 0


if __name__ == "__main__":
    main()
