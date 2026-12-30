"""Ensaio da limpeza legada: fusões, invalidações, sintéticos e CLI."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from ode_alfa import cnpj
from ode_alfa.audit.simulate import TRANSFORMS, simulate, synthetic_cnpjs
from ode_alfa.cli import main
from ode_alfa.errors import ConfigurationError, InputError

C1, C2 = "1A2345670B0020", "1B2345670A0020"  # sem as letras, os dois viram 123456700020
N1 = "11.222.333/0001-81"


@pytest.mark.parametrize("transform", TRANSFORMS)
def test_fusao(transform: str) -> None:
    r = simulate([C1, C2, C2, N1, None, "lixo"], "cnpj", transform)
    assert (r.rows, r.rows_ignored, r.documents) == (6, 2, 3)
    assert (r.merged_documents, r.merged_groups, r.safe) == (2, 1, False)


def test_base_so_numerica_e_segura() -> None:
    assert simulate([N1, "00000000000191"], "cnpj", "digits").safe
    r = simulate(["00000000000191"], "cnpj", "digits-int")  # perde os zeros
    assert r.invalidated == 1 and r.merged_documents == 0


def test_funcao_propria() -> None:
    so_mascara = simulate([C1, C2], "cnpj", lambda v: v.lower())
    assert so_mascara.safe and so_mascara.transform == "custom"
    r = simulate([C1, N1], "cnpj", lambda v: int(v))
    assert r.errors == 1 and not r.safe
    raiz = simulate(["11222333000181", "11222333000262"], "cnpj", lambda v: v[:8])
    assert raiz.merged_documents == 2


def test_sinteticos() -> None:
    a = list(synthetic_cnpjs(200, seed=7))
    assert a == list(synthetic_cnpjs(200, seed=7)) != list(synthetic_cnpjs(200, seed=8))
    assert len(set(a)) == 200
    assert all(cnpj.is_valid(x) and not x.isdigit() for x in a)
    r = simulate([N1], "cnpj", synthetic=2000)
    assert (r.documents, r.synthetic) == (2001, 2000) and r.merged_documents > 0


def test_erros() -> None:
    with pytest.raises(ConfigurationError):
        simulate([], "cnpj", "nada")
    with pytest.raises(ConfigurationError):
        simulate([], "cpf", synthetic=1)
    with pytest.raises(ConfigurationError):
        simulate([], "cnpj", synthetic=-1)
    with pytest.raises(InputError):
        simulate([C1, C2], "cnpj", max_rows=1)
    with pytest.raises(InputError):
        simulate([], "cnpj", synthetic=5, max_rows=2)


def test_cli(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    f = tmp_path / "b.csv"
    f.write_text(f"ID,CNPJ\n1,{C1}\n2,{C2}\n", encoding="utf-8")
    assert main(["simulate", "cnpj", str(f), "--column", "CNPJ"]) == 1
    out = capsys.readouterr().out
    assert json.loads(out)["merged_documents"] == 2 and "2345670" not in out
    f.write_text(f"ID,CNPJ\n1,{N1}\n", encoding="utf-8")
    assert main(["simulate", "cnpj", str(f), "--column", "CNPJ"]) == 0
    assert main(["simulate", "cnpj", "--synthetic", "500"]) == 1
    capsys.readouterr()
    assert main(["simulate", "cnpj", str(f), "--column", "X"]) == 2
    assert json.loads(capsys.readouterr().out)["complete"] is False
    for args in (["simulate", "cnpj"], ["simulate", "cnpj", str(f)]):
        with pytest.raises(SystemExit):
            main(args)


def test_cli_parquet(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    pa = pytest.importorskip("pyarrow")
    pq = pytest.importorskip("pyarrow.parquet")
    f = tmp_path / "b.parquet"
    pq.write_table(pa.table({"CNPJ": [C1, C2]}), f)
    assert main(["simulate", "cnpj", str(f), "--column", "CNPJ"]) == 1
    assert json.loads(capsys.readouterr().out)["merged_groups"] == 1
