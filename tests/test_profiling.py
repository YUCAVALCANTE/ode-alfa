"""Relatório JSON: versionado, determinístico, sem NaN e sem identificadores."""

from __future__ import annotations

import json
import math

import pytest

from ode_alfa import __version__, batch, profiling


def test_relatorio_reconciliado_e_sem_dados() -> None:
    s = batch.validate_many(["123.456.789-09", "123.456.789-00", None], "cpf")
    r = profiling.build_report(s, input_format="csv", duration_seconds=0.5)
    texto = profiling.to_json(r)
    d = json.loads(texto)
    assert d["schema_version"] == "1" and d["package_version"] == __version__
    assert d["complete"] is True and d["error"] is None
    assert d["total"] == d["valid"] + d["invalid"] == sum(d["by_reason"].values()) == 3
    assert d["execution"]["rows_per_second"] == 6.0
    assert "12345678909" not in texto and "123.456" not in texto
    assert profiling.to_json(r) == texto  # determinístico


def test_vazio_sem_nan() -> None:
    d = profiling.build_report(batch.validate_many([], "cnpj"))
    assert d["valid_rate"] is None
    json.loads(profiling.to_json(d))


def test_recusa_nao_finito() -> None:
    d = profiling.build_report(batch.validate_many(["x"], "cpf"))
    d["execution"]["duration_seconds"] = math.nan
    with pytest.raises(ValueError):
        profiling.to_json(d)


def test_incompleto_marcado() -> None:
    d = profiling.build_report(batch.validate_many([], "cpf"), complete=False, error="INPUT_ERROR")
    assert d["complete"] is False and d["error"] == "INPUT_ERROR"
