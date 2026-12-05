"""Command line: ``ode-alfa {validate,dv,format} {cpf,cnpj} VALUE``.

With VALUE ``-`` the values are read one per line from stdin.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Iterable, Sequence

from . import __version__, cnpj, cpf


def _values(value: str) -> Iterable[str]:
    if value == "-":
        for line in sys.stdin:
            yield line.rstrip("\n")
    else:
        yield value


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="ode-alfa",
        description="Validação matemática offline de CPF e CNPJ (numérico e alfanumérico).",
        epilog="Use '-' como VALOR para ler um identificador por linha da entrada padrão "
        "(evita expor CPF no histórico do shell).",
    )
    parser.add_argument("--version", action="version", version=f"ode-alfa {__version__}")
    parser.add_argument("operation", choices=["validate", "dv", "format"])
    parser.add_argument("kind", choices=["cpf", "cnpj"])
    parser.add_argument("value", metavar="VALOR")
    args = parser.parse_args(argv)
    doc = cpf if args.kind == "cpf" else cnpj
    status = 0
    for value in _values(args.value):
        try:
            if args.operation == "validate":
                result = doc.validate(value)
                print(result.reason)  # never echo the identifier itself
                if not result.valid:
                    status = max(status, 1)
            elif args.operation == "dv":
                print(doc.calculate_dv(value))
            else:
                print(doc.format(value))
        except ValueError as exc:
            print(str(exc))
            status = 2
    return status


if __name__ == "__main__":
    raise SystemExit(main())
