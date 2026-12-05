"""Adaptador CSV: BOM, delimitador, aspas, vazios, cabeçalhos e linhas malformadas."""

from __future__ import annotations

from pathlib import Path

import pytest

from ode_alfa import batch
from ode_alfa.adapters import csv as ocsv
from ode_alfa.errors import ConfigurationError, InputError


def escrever(tmp_path: Path, texto: str, encoding: str = "utf-8") -> Path:
    p = tmp_path / "entrada.csv"
    p.write_text(texto, encoding=encoding, newline="")
    return p


def test_le_como_texto_com_bom_e_zeros(tmp_path: Path) -> None:
    p = escrever(tmp_path, "id,CNPJ\n1,00.000.000/E08G-12\n2,00000000000191\n", "utf-8-sig")
    assert list(ocsv.iter_column(p, "CNPJ")) == ["00.000.000/E08G-12", "00000000000191"]


def test_delimitador_aspas_e_vazio(tmp_path: Path) -> None:
    p = escrever(tmp_path, 'id;CPF\n1;"123.456.789-09"\n2;\n\n3;  \n')
    assert list(ocsv.iter_column(p, "CPF", delimiter=";")) == ["123.456.789-09", "", "  "]
    vazios = list(ocsv.iter_column(p, "CPF", delimiter=";", blank_as_missing=True))
    assert vazios == ["123.456.789-09", None, None]
    s = batch.validate_many(vazios, "cpf")
    assert s.by_reason["MISSING"] == 2


@pytest.mark.parametrize(
    ("texto", "erro"),
    [
        ("", InputError),
        ("CPF,CPF\n1,2\n", InputError),
        ("a,b\n1,2\n", ConfigurationError),
        ("CPF,b\n1,2\n3\n", InputError),
    ],
)
def test_erros_de_estrutura(tmp_path: Path, texto: str, erro: type[Exception]) -> None:
    p = escrever(tmp_path, texto)
    with pytest.raises(erro):
        list(ocsv.iter_column(p, "CPF"))


def test_mensagem_de_erro_sem_dado(tmp_path: Path) -> None:
    p = escrever(tmp_path, "CPF,b\n123.456.789-09,2\n98765432100\n")
    with pytest.raises(InputError) as exc:
        list(ocsv.iter_column(p, "CPF"))
    assert "line 3" in str(exc.value)
    assert "98765432100" not in str(exc.value)


def test_arquivo_inexistente(tmp_path: Path) -> None:
    with pytest.raises(InputError):
        list(ocsv.iter_column(tmp_path / "nao.csv", "CPF"))


def test_codificacao_errada(tmp_path: Path) -> None:
    p = tmp_path / "latin.csv"
    p.write_bytes("CPF,nome\n123.456.789-09,João\n".encode("latin-1"))
    with pytest.raises(InputError):
        list(ocsv.iter_column(p, "CPF"))


def test_delimitador_invalido(tmp_path: Path) -> None:
    with pytest.raises(ConfigurationError):
        list(ocsv.iter_column(escrever(tmp_path, "CPF\n1\n"), "CPF", delimiter=";;"))


def test_write_results_atomico_e_sem_identificador(tmp_path: Path) -> None:
    saida = tmp_path / "res.csv"
    n = ocsv.write_results(saida, batch.iter_validate(["123.456.789-09", None], "cpf"))
    assert n == 2
    texto = saida.read_text(encoding="utf-8")
    assert texto.splitlines() == ["index,valid,reason", "0,true,OK", "1,false,MISSING"]
    assert "123" not in texto


def test_write_results_nao_deixa_arquivo_parcial(tmp_path: Path) -> None:
    p = escrever(tmp_path, "CPF,b\n123.456.789-09,2\n3\n")
    saida = tmp_path / "res.csv"
    with pytest.raises(InputError):
        ocsv.write_results(saida, batch.iter_validate(ocsv.iter_column(p, "CPF"), "cpf"))
    assert not saida.exists()
    assert not list(tmp_path.glob(".ode-alfa-*"))
