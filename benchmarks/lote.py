"""Benchmark de ponta a ponta do lote (BENCH-01): CSV e Parquet, 100 mil e 1 milhão de linhas.

Dados sintéticos com semente fixa (nenhum dado real): 90% CNPJs válidos (metade alfanuméricos),
o resto com DV errado, formato inválido ou vazio. Mede, por cenário, a mediana de 3 execuções do
tempo total (leitura + validação + resumo), linhas/s e, numa execução separada, o pico de memória
alocada pelo Python (tracemalloc), para mostrar que o resumo em streaming não cresce com o volume.

Uso: pip install "ode-alfa[parquet]" && python benchmarks/lote.py [pasta_temporaria]
"""

from __future__ import annotations

import os
import platform
import random
import statistics
import string
import sys
import tempfile
import time
import tracemalloc
from collections.abc import Callable, Iterable
from importlib.metadata import version
from pathlib import Path

from ode_alfa import batch, cnpj
from ode_alfa.adapters import csv as ocsv

rng = random.Random(2026)
ALFA = string.digits + string.ascii_uppercase


def valor() -> str:
    u = rng.random()
    alfabeto = ALFA if rng.random() < 0.5 else string.digits
    base = "".join(rng.choices(alfabeto, k=12))
    if u < 0.90:
        return cnpj.format(base + cnpj.calculate_dv(base))
    if u < 0.95:
        return base + "00"
    if u < 0.98:
        return base[:10]
    return ""


def gerar(pasta: Path, n: int) -> tuple[Path, Path | None]:
    valores = [valor() for _ in range(n)]
    p_csv = pasta / f"b{n}.csv"
    with p_csv.open("w", encoding="utf-8", newline="") as f:
        f.write("id,CNPJ\n")
        f.writelines(f"{i},{v}\n" for i, v in enumerate(valores))
    try:
        import pyarrow as pa
        import pyarrow.parquet as pq
    except ImportError:
        return p_csv, None
    p_pq = pasta / f"b{n}.parquet"
    pq.write_table(pa.table({"id": range(n), "CNPJ": valores}), p_pq)
    return p_csv, p_pq


def rodar(fonte: Callable[[], Iterable[str | None]]) -> batch.BatchSummary:
    return batch.validate_many(fonte(), "cnpj")


def main() -> None:
    pasta = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(tempfile.mkdtemp(prefix="ode-bench-"))
    pasta.mkdir(parents=True, exist_ok=True)
    print(
        f"ode-alfa {version('ode-alfa')} · Python {platform.python_version()} · "
        f"{platform.system()} {platform.release()} · {platform.machine()} · "
        f"{os.cpu_count()} CPUs lógicas"
    )
    print("| Formato | Linhas | Tamanho (MB) | Mediana (s) | Linhas/s | Pico Python (KB) |")
    print("|---|---:|---:|---:|---:|---:|")
    for n in (100_000, 1_000_000):
        p_csv, p_pq = gerar(pasta, n)
        cenarios: list[tuple[str, Path, Callable[[], Iterable[str | None]]]] = [
            ("CSV", p_csv, lambda p=p_csv: ocsv.iter_column(p, "CNPJ")),
        ]
        if p_pq is not None:
            from ode_alfa.adapters import parquet as opq

            cenarios.append(("Parquet", p_pq, lambda p=p_pq: opq.iter_column(p, "CNPJ")))
        for nome, caminho, fonte in cenarios:
            rodar(fonte)  # aquecimento
            tempos = []
            for _ in range(3):
                t0 = time.perf_counter()
                s = rodar(fonte)
                tempos.append(time.perf_counter() - t0)
            assert s.total == n
            tracemalloc.start()
            rodar(fonte)
            pico = tracemalloc.get_traced_memory()[1] / 2**10
            tracemalloc.stop()
            med = statistics.median(tempos)
            mb = caminho.stat().st_size / 2**20
            print(f"| {nome} | {n:,} | {mb:.1f} | {med:.2f} | {n / med:,.0f} | {pico:,.0f} |")


if __name__ == "__main__":
    main()
