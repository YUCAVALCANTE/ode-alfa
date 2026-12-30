"""Auditoria de migração: máscara, letras e zeros perdidos, colisão, chaves e limites."""

from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest

from ode_alfa.audit.migration import compare
from ode_alfa.cli import main
from ode_alfa.errors import InputError

A1 = "00.000.000/E08G-12"  # alfanumérico público (primeira inscrição anunciada pela RFB)
A2 = "12.ABC.345/01DE-35"  # exemplo oficial da RFB
N1 = "11.222.333/0001-81"  # numérico


def test_categorias_fecham_e_sinalizam() -> None:
    antes = [("1", A1), ("2", N1), ("3", A2), ("4", "00000000000191"), ("5", N1), ("6", N1)]
    depois = [
        ("1", "00000000E08G12"),  # só máscara
        ("2", N1),  # igual
        ("3", "1234501"),  # letras removidas
        ("4", 191),  # virou número: zeros perdidos
        ("5", "11.222.333/0001-82"),  # DV adulterado
        ("7", A2),  # nova
    ]
    r = compare(antes, depois, "cnpj", keep_details=True)
    assert r.by_category == {
        "UNCHANGED": 1,
        "FORMAT_ONLY": 1,
        "CHANGED": 3,
        "MISSING_AFTER": 1,
        "NEW": 1,
        "UNCOMPARABLE": 0,
    }
    assert r.keys == 7 == sum(r.by_category.values())
    assert r.valid_to_invalid == 3 and r.collision_keys == 0 and not r.clean
    assert {d.key: d.category for d in r.details}["4"] == "CHANGED"


def test_colisao() -> None:
    antes = [("1", A1), ("2", "00000000000191")]
    depois = [("1", "00000000000191"), ("2", "00000000000191")]
    r = compare(antes, depois, "cnpj", keep_details=True)
    assert r.collision_groups == 1 and r.collision_keys == 2
    assert (r.unique_valid_before, r.unique_valid_after) == (2, 1)
    assert [d.collision for d in r.details] == [True, True]


def test_chave_duplicada_vazia_e_limpo() -> None:
    antes = [("1", A1), ("1", A2), ("", N1), (None, N1), ("2", N1)]
    depois = [("1", A1), ("2", "11222333000181")]
    r = compare(antes, depois, "cnpj")
    assert r.by_category["UNCOMPARABLE"] == 1 and r.by_category["FORMAT_ONLY"] == 1
    assert (r.duplicate_keys_before, r.blank_keys_before) == (1, 2)
    assert not r.clean
    assert compare([("1", A1)], [("1", A1), ("2", N1)], "cnpj").clean


def test_limite_de_linhas() -> None:
    with pytest.raises(InputError):
        compare([(str(i), N1) for i in range(5)], [], "cnpj", max_rows=4)


def gravar(p: Path, linhas: list[tuple[str, str]], col: str = "CNPJ") -> Path:
    with p.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["ID", col])
        w.writerows(linhas)
    return p


def test_cli_audit_csv(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    antes = gravar(tmp_path / "a.csv", [("1", A1), ("2", N1)])
    depois = gravar(tmp_path / "d.csv", [("1", "00000000812"), ("2", N1)], col="doc")
    det = tmp_path / "det.csv"
    args = ["audit", "cnpj", str(antes), str(depois), "--key", "ID", "--column", "CNPJ"]
    assert main([*args, "--after-column", "doc", "--details", str(det)]) == 1
    d = json.loads(capsys.readouterr().out)
    assert d["by_category"]["CHANGED"] == 1 and d["flags"]["valid_to_invalid"] == 1
    texto = det.read_text(encoding="utf-8")
    assert texto.splitlines()[1] == "1,CHANGED,true,false"
    assert "E08G" not in texto and "11222333" not in texto
    limpo = gravar(tmp_path / "l.csv", [("1", A1), ("2", N1)])
    assert main(["audit", "cnpj", str(antes), str(limpo), "--key", "ID", "--column", "CNPJ"]) == 0
    capsys.readouterr()
    assert main(["audit", "cnpj", str(antes), str(limpo), "--key", "X", "--column", "CNPJ"]) == 2
    assert json.loads(capsys.readouterr().out)["complete"] is False


def test_cli_audit_parquet_com_chave_numerica(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    pa = pytest.importorskip("pyarrow")
    pq = pytest.importorskip("pyarrow.parquet")
    antes, depois = tmp_path / "a.parquet", tmp_path / "d.parquet"
    pq.write_table(pa.table({"ID": [1, 2], "CNPJ": [A1, N1]}), antes)
    pq.write_table(pa.table({"ID": [1, 2], "CNPJ": ["00000000E08G12", N1]}), depois)
    args = ["audit", "cnpj", str(antes), str(depois), "--key", "ID", "--column", "CNPJ"]
    assert main(args) == 0
    d = json.loads(capsys.readouterr().out)
    assert d["by_category"]["FORMAT_ONLY"] == 1 and d["by_category"]["UNCHANGED"] == 1


# Válidos e distintos; sem as letras, os dois viram 123456700020 (12 dígitos, inválido).
C1, C2, SEM_LETRAS = "1A2345670B0020", "1B2345670A0020", "123456700020"


@pytest.mark.parametrize(
    "depois", [SEM_LETRAS, int(SEM_LETRAS), float(SEM_LETRAS), SEM_LETRAS.zfill(14)]
)
def test_colisao_silenciosa_com_valor_invalido(depois: object) -> None:
    r = compare(
        [("1", C1), ("2", C2), ("3", N1)], [("1", depois), ("2", depois), ("3", N1)], "cnpj"
    )
    assert (r.collision_groups, r.collision_keys, r.valid_to_invalid) == (1, 2, 2)


@pytest.mark.parametrize(
    "marcador", [None, "", "N/A", "0", 0, "1", "0" * 14, "9" * 14, float("nan"), True]
)
def test_marcador_nao_e_colisao(marcador: object) -> None:
    r = compare([("1", C1), ("2", C2)], [("1", marcador), ("2", marcador)], "cnpj")
    assert (r.collision_keys, r.valid_to_invalid) == (0, 2) and not r.clean


def test_mesma_empresa_repetida_nao_e_colisao() -> None:
    r = compare([("1", C1), ("2", C1)], [("1", SEM_LETRAS), ("2", SEM_LETRAS)], "cnpj")
    assert r.collision_keys == 0
