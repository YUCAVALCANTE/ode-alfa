"""Adaptador Parquet (extra opcional): schema, nulos, vários lotes e tipos numéricos."""

from __future__ import annotations

from pathlib import Path

import pytest

from ode_alfa import batch
from ode_alfa.errors import ConfigurationError, InputError, SchemaError

pa = pytest.importorskip("pyarrow")
pq = pytest.importorskip("pyarrow.parquet")
from ode_alfa.adapters import parquet as opq  # noqa: E402


def gravar(tmp_path: Path, tabela: object, nome: str = "t.parquet") -> Path:
    p = tmp_path / nome
    pq.write_table(tabela, p, row_group_size=3)
    return p


def test_string_com_nulos_em_varios_lotes(tmp_path: Path) -> None:
    valores = ["12.ABC.345/01DE-35", None, "00000000000191", "x", None, "12ABC34501DE35", "a"]
    p = gravar(tmp_path, pa.table({"CNPJ": pa.array(valores, pa.string()), "n": range(7)}))
    lidos = list(opq.iter_column(p, "CNPJ", batch_size=2))
    assert lidos == valores
    s = batch.validate_many(lidos, "cnpj")
    assert (s.total, s.valid, s.by_reason["MISSING"]) == (7, 3, 2)


def test_large_string(tmp_path: Path) -> None:
    p = gravar(tmp_path, pa.table({"CPF": pa.array(["123.456.789-09"], pa.large_string())}))
    assert list(opq.iter_column(p, "CPF")) == ["123.456.789-09"]


def test_coluna_numerica_rejeitada_antes_de_ler(tmp_path: Path) -> None:
    p = gravar(tmp_path, pa.table({"CNPJ": pa.array([191], pa.int64())}))
    with pytest.raises(SchemaError):
        list(opq.iter_column(p, "CNPJ"))


def test_coluna_ausente_e_arquivo_invalido(tmp_path: Path) -> None:
    p = gravar(tmp_path, pa.table({"a": ["1"]}))
    with pytest.raises(ConfigurationError):
        list(opq.iter_column(p, "CNPJ"))
    ruim = tmp_path / "ruim.parquet"
    ruim.write_bytes(b"nao e parquet")
    with pytest.raises(InputError):
        list(opq.iter_column(ruim, "CNPJ"))
    with pytest.raises(ConfigurationError):
        list(opq.iter_column(p, "a", batch_size=0))


def test_sem_pyarrow_mensagem_clara(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from ode_alfa.errors import MissingDependencyError

    monkeypatch.setitem(__import__("sys").modules, "pyarrow", None)
    with pytest.raises(MissingDependencyError, match=r"ode-alfa\[parquet\]"):
        list(opq.iter_column(tmp_path / "x.parquet", "CNPJ"))
