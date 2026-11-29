"""Compatibility shim for the retired unversioned PostgreSQL schema script.

Use ``python -m coleta.migrations`` to inspect or apply versioned migrations.
This module intentionally performs no database access or schema changes.
"""

from __future__ import annotations

import sys


def main(argv: list[str] | None = None) -> int:
    del argv
    print(
        "ERRO: este script incremental foi desativado. "
        "Use python -m coleta.migrations status/check/upgrade."
    )
    return 2


if __name__ == "__main__":
    sys.exit(main())
