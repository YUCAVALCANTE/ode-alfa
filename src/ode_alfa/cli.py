"""Command line.

``ode-alfa {validate,dv,format} {cpf,cnpj} VALUE``: one value, or ``-`` for one per line on stdin.
``ode-alfa batch {cpf,cnpj} FILE --column NAME``: a CSV or Parquet column, with a JSON report.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Iterable, Iterator, Sequence

from . import __version__, cnpj, cpf


def _values(value: str) -> Iterable[str]:
    if value == "-":
        for line in sys.stdin:
            yield line.rstrip("\n")
    else:
        yield value


def _batch(argv: Sequence[str]) -> int:
    import time
    from pathlib import Path

    from . import batch, profiling
    from .errors import BatchError

    parser = argparse.ArgumentParser(
        prog="ode-alfa batch",
        description="Valida uma coluna de CSV ou Parquet e emite um relatório JSON agregado. "
        "Nenhum identificador é impresso ou gravado.",
        epilog="Saída: 0 sem rejeições, 1 com rejeições, 2 erro de configuração/E-S "
        "(execução incompleta: o relatório traz complete=false).",
    )
    parser.add_argument("kind", choices=["cpf", "cnpj"])
    parser.add_argument("path", metavar="ARQUIVO")
    parser.add_argument("--column", required=True, help="nome da coluna")
    parser.add_argument("--format", choices=["csv", "parquet"], help="padrão: pela extensão")
    parser.add_argument("--delimiter", default=",", help="CSV: delimitador (padrão ',')")
    parser.add_argument("--encoding", default="utf-8-sig", help="CSV: codificação")
    parser.add_argument(
        "--blank-as-missing", action="store_true", help="CSV: campo vazio vira MISSING"
    )
    parser.add_argument("--batch-size", type=int, default=65_536, help="Parquet: linhas por lote")
    parser.add_argument("--summary", metavar="JSON", help="grava o relatório (padrão: stdout)")
    parser.add_argument("--output", metavar="CSV", help="grava index,valid,reason por linha")
    args = parser.parse_args(argv)

    fmt = args.format or ("parquet" if Path(args.path).suffix.lower() == ".parquet" else "csv")
    if fmt == "parquet":
        from .adapters import parquet

        values = parquet.iter_column(args.path, args.column, batch_size=args.batch_size)
    else:
        from .adapters import csv

        values = csv.iter_column(
            args.path,
            args.column,
            delimiter=args.delimiter,
            encoding=args.encoding,
            blank_as_missing=args.blank_as_missing,
        )

    acc = batch.Summarizer(args.kind)

    def counted() -> Iterator[batch.BatchResult]:
        for r in batch.iter_validate(values, args.kind):
            acc.add(r)
            yield r

    complete, error = True, None
    start = time.perf_counter()
    try:
        if args.output:
            from .adapters.csv import write_results

            write_results(args.output, counted())
        else:
            for _ in counted():
                pass
    except BatchError as exc:
        complete, error = False, exc.code
        print(f"ode-alfa: {exc.code}: {exc}", file=sys.stderr)
    summary = acc.summary()
    report = profiling.build_report(
        summary,
        complete=complete,
        error=error,
        input_format=fmt,
        duration_seconds=time.perf_counter() - start,
    )
    text = profiling.to_json(report)
    if args.summary:
        Path(args.summary).write_text(text, encoding="utf-8")
    else:
        sys.stdout.write(text)
    if not complete:
        return 2
    return 1 if summary.invalid else 0


def main(argv: Sequence[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ["batch"]:
        return _batch(argv[1:])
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
