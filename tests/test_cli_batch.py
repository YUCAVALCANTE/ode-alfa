"""CLI ``ode-alfa batch``: códigos de saída, relatório, saída por linha e erros."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from ode_alfa.cli import main


def csv_(tmp_path: Path, linhas: list[str]) -> Path:
    p = tmp_path / "base.csv"
    p.write_text("id,CPF\n" + "".join(f"{i},{v}\n" for i, v in enumerate(linhas)), encoding="utf-8")
    return p


def test_sem_rejeicoes_sai_0(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    p = csv_(tmp_path, ["123.456.789-09"])
    assert main(["batch", "cpf", str(p), "--column", "CPF"]) == 0
    d = json.loads(capsys.readouterr().out)
    assert d["total"] == 1 and d["complete"] is True and d["execution"]["input_format"] == "csv"


def test_com_rejeicoes_sai_1_e_grava_arquivos(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    p = csv_(tmp_path, ["123.456.789-09", "123.456.789-00"])
    resumo, saida = tmp_path / "r.json", tmp_path / "s.csv"
    args = ["batch", "cpf", str(p), "--column", "CPF", "--summary", str(resumo)]
    assert main([*args, "--output", str(saida)]) == 1
    assert capsys.readouterr().out == ""
    assert json.loads(resumo.read_text(encoding="utf-8"))["by_reason"]["DV_MISMATCH"] == 1
    assert saida.read_text(encoding="utf-8").splitlines()[2] == "1,false,DV_MISMATCH"


def test_erro_no_meio_sai_2_incompleto(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    p = tmp_path / "ruim.csv"
    p.write_text("CPF,b\n123.456.789-09,1\n98765432100\n", encoding="utf-8")
    saida = tmp_path / "s.csv"
    assert main(["batch", "cpf", str(p), "--column", "CPF", "--output", str(saida)]) == 2
    out = capsys.readouterr()
    d = json.loads(out.out)
    assert d["complete"] is False and d["error"] == "INPUT_ERROR" and d["total"] == 1
    assert "INPUT_ERROR" in out.err and "98765432100" not in out.err
    assert not saida.exists()


def test_coluna_inexistente(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["batch", "cpf", str(csv_(tmp_path, [])), "--column", "X"]) == 2
    assert "CONFIGURATION_ERROR" in capsys.readouterr().err


def test_parquet_pela_extensao(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    pa = pytest.importorskip("pyarrow")
    pq = pytest.importorskip("pyarrow.parquet")
    p = tmp_path / "b.parquet"
    pq.write_table(pa.table({"CNPJ": ["12.ABC.345/01DE-35", None]}), p)
    assert main(["batch", "cnpj", str(p), "--column", "CNPJ"]) == 1
    d = json.loads(capsys.readouterr().out)
    assert d["execution"]["input_format"] == "parquet" and d["valid_alphanumeric"] == 1


def test_modo_antigo_continua(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["validate", "cpf", "123.456.789-09"]) == 0
    assert capsys.readouterr().out.strip() == "OK"


def test_help_lista_comandos(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit):
        main(["--help"])
    ajuda = capsys.readouterr().out
    assert "ode-alfa batch" in ajuda and "ode-alfa scan" in ajuda and "ode-alfa audit" in ajuda
