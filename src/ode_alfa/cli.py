"""Command line.

``ode-alfa {validate,dv,format} {cpf,cnpj} VALUE``: one value, or ``-`` for one per line on stdin.
``ode-alfa batch {cpf,cnpj} FILE --column NAME``: a CSV or Parquet column, with a JSON report.
``ode-alfa scan PATH``: static scan of Python code for destructive identifier handling.
``ode-alfa audit {cpf,cnpj} BEFORE AFTER --key K --column C``: before/after migration audit.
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


def _write_json(data: object, path: str | None) -> None:
    import json
    from pathlib import Path

    text = json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    if path:
        Path(path).write_text(text, encoding="utf-8")
    else:
        sys.stdout.write(text)


def _scan(argv: Sequence[str]) -> int:
    from .audit import scanner
    from .errors import BatchError

    parser = argparse.ArgumentParser(
        prog="ode-alfa scan",
        description="Procura em código Python operações que destroem CPF/CNPJ (conversão "
        "numérica, regex que remove letras, zfill...). Não executa nem altera o código.",
        epilog="Saída: 0 sem achados, 1 com achados, 2 varredura incompleta ou erro. "
        "Suprima uma linha com '# ode-alfa: ignore[ODE001]'.",
    )
    parser.add_argument("path", metavar="CAMINHO")
    parser.add_argument("--output", metavar="JSON", help="grava o relatório (padrão: stdout)")
    parser.add_argument("--exclude", action="append", default=[], help="glob a ignorar")
    parser.add_argument("--ignore", action="append", default=[], help="regra a ignorar")
    parser.add_argument("--max-bytes", type=int, default=scanner.DEFAULT_MAX_BYTES)
    args = parser.parse_args(argv)
    try:
        report = scanner.scan_path(
            args.path, exclude=args.exclude, ignore_rules=args.ignore, max_bytes=args.max_bytes
        )
    except BatchError as exc:
        print(f"ode-alfa: {exc.code}: {exc}", file=sys.stderr)
        return 2
    _write_json(scanner.report_to_dict(report), args.output)
    if report.findings:
        return 1
    if not report.complete:
        print("ode-alfa: some files could not be analysed (see files_skipped)", file=sys.stderr)
        return 2
    return 0


def _audit(argv: Sequence[str]) -> int:
    from pathlib import Path

    from .audit import migration
    from .errors import BatchError

    parser = argparse.ArgumentParser(
        prog="ode-alfa audit",
        description="Compara a mesma coluna antes e depois de uma migração, pareando pela chave "
        "estável, e conta mudanças, perdas de validade e colisões. Sem identificadores na saída.",
        epilog="Saída: 0 sem perdas, 1 com mudanças/perdas/colisões, 2 erro.",
    )
    parser.add_argument("kind", choices=["cpf", "cnpj"])
    parser.add_argument("before", metavar="ANTES")
    parser.add_argument("after", metavar="DEPOIS")
    parser.add_argument("--key", required=True, help="coluna da chave estável (ex.: ID interno)")
    parser.add_argument("--column", required=True, help="coluna do identificador")
    parser.add_argument("--after-column", help="nome da coluna no arquivo DEPOIS, se diferente")
    parser.add_argument("--delimiter", default=",", help="CSV: delimitador")
    parser.add_argument("--max-rows", type=int, default=migration.DEFAULT_MAX_ROWS)
    parser.add_argument("--summary", metavar="JSON", help="grava o relatório (padrão: stdout)")
    parser.add_argument(
        "--details", metavar="CSV", help="grava key,category,valid_to_invalid,collision"
    )
    args = parser.parse_args(argv)

    def rows(path: str, column: str) -> Iterator[tuple[object, object]]:
        if Path(path).suffix.lower() == ".parquet":
            from .adapters import parquet

            src = parquet.iter_columns(path, [args.key, column], text_columns=[])
        else:
            from .adapters import csv

            src = csv.iter_columns(path, [args.key, column], delimiter=args.delimiter)
        return migration.iter_pairs(src)

    try:
        rep = migration.compare(
            rows(args.before, args.column),
            rows(args.after, args.after_column or args.column),
            args.kind,
            max_rows=args.max_rows,
            keep_details=bool(args.details),
        )
    except BatchError as exc:
        print(f"ode-alfa: {exc.code}: {exc}", file=sys.stderr)
        _write_json({"schema_version": "1", "complete": False, "error": exc.code}, args.summary)
        return 2
    if args.details:
        import csv as _csv

        with open(args.details, "w", encoding="utf-8", newline="") as f:
            w = _csv.writer(f)
            w.writerow(["key", "category", "valid_to_invalid", "collision"])
            for d in rep.details:
                flags = [str(d.valid_to_invalid).lower(), str(d.collision).lower()]
                w.writerow([d.key, d.category, *flags])
    _write_json(rep.to_dict(), args.summary)
    return 0 if rep.clean else 1


def main(argv: Sequence[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ["batch"]:
        return _batch(argv[1:])
    if argv[:1] == ["scan"]:
        return _scan(argv[1:])
    if argv[:1] == ["audit"]:
        return _audit(argv[1:])
    parser = argparse.ArgumentParser(
        prog="ode-alfa",
        description="Validação matemática offline de CPF e CNPJ (numérico e alfanumérico).",
        epilog="Use '-' como VALOR para ler um identificador por linha da entrada padrão "
        "(evita expor CPF no histórico do shell). Outros comandos: 'ode-alfa batch' (CSV/Parquet), "
        "'ode-alfa scan' (código Python) e 'ode-alfa audit' (migração); use --help em cada um.",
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
