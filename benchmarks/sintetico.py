"""Benchmark sintético de validação (issue #8, parte 1).

Gera N CNPJs alfanuméricos e N CPFs válidos (sementes fixas, nenhum dado real), mede o tempo
só do cálculo (sem I/O) e informa identificadores por segundo e p95 por lote de 1 000.
Uso: python benchmarks/sintetico.py [N]   (padrão 200 000)
"""

from __future__ import annotations

import platform
import random
import statistics
import string
import sys
import time
from importlib.metadata import version

from ode_alfa import cnpj, cpf

N = int(sys.argv[1]) if len(sys.argv) > 1 else 200_000
rng = random.Random(2026)
ALFA = string.digits + string.ascii_uppercase


def amostra(kind: str) -> list[str]:
    if kind == "cnpj":
        bases = ["".join(rng.choices(ALFA, k=12)) for _ in range(N)]
        return [b + cnpj.calculate_dv(b) for b in bases]
    bases = ["".join(rng.choices(string.digits, k=9)) for _ in range(N)]
    return [b + cpf.calculate_dv(b) for b in bases]


def medir(fn, valores: list[str]) -> tuple[float, float]:
    lotes = []
    t0 = time.perf_counter()
    for i in range(0, len(valores), 1000):
        a = time.perf_counter()
        for v in valores[i : i + 1000]:
            fn(v)
        lotes.append(time.perf_counter() - a)
    total = time.perf_counter() - t0
    return len(valores) / total, statistics.quantiles(lotes, n=20)[18] * 1000


print(
    f"ode-alfa {version('ode-alfa')} · Python {platform.python_version()} · "
    f"{platform.system()} {platform.machine()} · {platform.processor() or 'cpu ?'} · N={N:,}"
)
alvos = [("ode-alfa", "cpf", cpf.validate), ("ode-alfa", "cnpj", cnpj.validate)]
try:
    from validate_docbr import CNPJ, CPF

    alvos += [
        ("validate-docbr", "cpf", CPF().validate),
        ("validate-docbr", "cnpj", CNPJ().validate),
    ]
except ImportError:
    pass
dados = {k: amostra(k) for k in ("cpf", "cnpj")}
print("| Biblioteca | Documento | ids/s | p95 por lote de 1 000 (ms) |")
print("|---|---|---:|---:|")
for nome, kind, fn in alvos:
    taxa, p95 = medir(fn, dados[kind])
    print(f"| {nome} | {kind.upper()} | {taxa:,.0f} | {p95:.2f} |")
