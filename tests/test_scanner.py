"""Scanner AST: positivos, negativos, ambíguos, comentários, strings, supressão e cobertura."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from ode_alfa.audit.scanner import scan_path, scan_source
from ode_alfa.cli import main
from ode_alfa.errors import ConfigurationError

POSITIVOS = """
import re
import numpy as np
import pandas as pd
df = pd.read_csv("x.csv", dtype={"CNPJ": int})
df["CNPJ"] = df["CNPJ"].astype("int64")
df = df.astype({"cpf": np.int64})
limpo = df["cnpj"].str.replace(r"\\D", "", regex=True)
cpf = re.sub(r"[^0-9]", "", cpf_bruto)
n = int(cnpj)
m = pd.to_numeric(df["CPF"])
z = cnpj_txt.zfill(14)
p = df["CPF"].str.pad(11, fillchar="0")
"""

NEGATIVOS = '''
import re
idade = int(idade_txt)
total = df["valor"].astype(int)
telefone = re.sub(r"\\D", "", telefone)
cnpj = re.sub(r"[./-]", "", cnpj)  # remove só a máscara: correto
s = "int(cnpj)"
# int(cnpj) num comentário
def doc():
    """int(cpf) numa docstring"""
x = cnpj.strip().upper()
'''


def regras(src: str) -> list[tuple[str, int, str]]:
    return [(f.rule_id, f.line, f.confidence) for f in scan_source(src)]


def test_positivos() -> None:
    achados = regras(POSITIVOS)
    assert achados == [
        ("ODE003", 5, "high"),
        ("ODE003", 6, "high"),
        ("ODE003", 7, "high"),
        ("ODE004", 8, "high"),
        ("ODE002", 9, "high"),
        ("ODE001", 10, "high"),
        ("ODE001", 11, "high"),
        ("ODE005", 12, "high"),
        ("ODE005", 13, "high"),
    ]


def test_negativos_sem_achados() -> None:
    assert regras(NEGATIVOS) == []


def test_ambiguo_vira_revisao() -> None:
    assert regras("x = int(documento)\ny = nr_inscricao.zfill(14)\n") == [
        ("ODE001", 1, "review"),
        ("ODE005", 2, "review"),
    ]


def test_digito_isolado() -> None:
    src = "a = int(doc[i]) * 2\nb = int(cpf[3])\nc = int(cnpj[i])\nd = int(cnpj[:8])\n"
    assert regras(src) == [("ODE001", 3, "high"), ("ODE001", 4, "high")]


def test_supressao_por_linha() -> None:
    src = "a = int(cnpj)  # ode-alfa: ignore[ODE001]\nb = int(cpf)  # ode-alfa: ignore\n"
    assert regras(src) == []
    assert regras("a = int(cnpj)  # ode-alfa: ignore[ODE005]\n") == [("ODE001", 1, "high")]


def test_achado_nao_traz_codigo_fonte() -> None:
    f = scan_source('x = int(cnpj or "12345678000195")\n', "m.py")[0]
    assert "12345678000195" not in repr(f) and f.path == "m.py" and f.column == 5


def test_nao_executa_o_codigo(tmp_path: Path) -> None:
    alvo = tmp_path / "boom.py"
    marca = tmp_path / "executou.txt"
    alvo.write_text(f"open({str(marca)!r}, 'w').write('x')\nn = int(cnpj)\n", encoding="utf-8")
    rep = scan_path(tmp_path)
    assert not marca.exists()
    assert [f.rule_id for f in rep.findings] == ["ODE001"]


def test_cobertura_da_varredura(tmp_path: Path) -> None:
    (tmp_path / "ok.py").write_text("n = int(cnpj)\n", encoding="utf-8")
    (tmp_path / "quebrado.py").write_text("def (:\n", encoding="utf-8")
    (tmp_path / "grande.py").write_text("x = 1\n" * 100, encoding="utf-8")
    (tmp_path / "latin.py").write_bytes("x = 'ção'\n".encode("latin-1"))
    for pasta in (".venv", "build", "vendor"):
        (tmp_path / pasta).mkdir()
        (tmp_path / pasta / "x.py").write_text("n = int(cpf)\n", encoding="utf-8")
    rep = scan_path(tmp_path, exclude=["vendor"], max_bytes=200)
    assert rep.files_scanned == 1 and len(rep.findings) == 1
    assert sorted((s.path, s.reason) for s in rep.skipped) == [
        ("grande.py", "TOO_LARGE"),
        ("latin.py", "UNREADABLE"),
        ("quebrado.py", "SYNTAX_ERROR"),
    ]
    assert rep.complete is False


def test_ignore_rule_e_erros(tmp_path: Path) -> None:
    (tmp_path / "a.py").write_text("n = int(cnpj)\nz = cpf.zfill(11)\n", encoding="utf-8")
    assert [f.rule_id for f in scan_path(tmp_path, ignore_rules=["ODE001"]).findings] == ["ODE005"]
    with pytest.raises(ConfigurationError):
        scan_path(tmp_path, ignore_rules=["ODE999"])
    with pytest.raises(ConfigurationError):
        scan_path(tmp_path / "nao-existe")


def test_cli_scan(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (tmp_path / "limpo.py").write_text("x = 1\n", encoding="utf-8")
    assert main(["scan", str(tmp_path)]) == 0
    assert json.loads(capsys.readouterr().out)["complete"] is True
    (tmp_path / "ruim.py").write_text("n = int(cnpj)\n", encoding="utf-8")
    saida = tmp_path / "f.json"
    assert main(["scan", str(tmp_path), "--output", str(saida)]) == 1
    d = json.loads(saida.read_text(encoding="utf-8"))
    assert d["findings"][0]["rule_id"] == "ODE001" and d["findings"][0]["path"] == "ruim.py"
    (tmp_path / "ruim.py").write_text("def (:\n", encoding="utf-8")
    assert main(["scan", str(tmp_path)]) == 2
    assert main(["scan", str(tmp_path / "nada")]) == 2


@pytest.mark.parametrize(
    "src",
    [
        'P = re.compile(r"\\D")\nx = P.sub("", cnpj)\n',
        '\nx = re.compile(r"[^0-9]+").sub("", cnpj)\n',
        '\nx = "".join(c for c in cnpj if c.isdigit())\n',
        '\nx = "".join([c for c in cnpj if c in "0123456789"])\n',
        '\nx = "".join(c for c in cnpj if c in string.digits)\n',
        '\nx = "".join(filter(str.isdigit, cnpj))\n',
        '\nx = "".join(filter(lambda c: c.isdigit(), cnpj))\n',
    ],
)
def test_remocao_de_nao_digitos_sem_re_sub(src: str) -> None:
    assert regras(src) == [("ODE002", 2, "high")]


LIMPA = 'def limpa(v):\n    return re.sub(r"\\D", "", v)\n'


@pytest.mark.parametrize(
    ("uso", "conf"),
    [
        ("x = limpa(cnpj)", "high"),
        ("x = limpa(documento)", "review"),
        ('x = df["CNPJ"].apply(limpa)', "high"),
        ("x = list(map(limpa, cnpjs))", "high"),
        ('x = df["CNPJ"].map(lambda v: re.sub(r"\\D", "", v))', "high"),
    ],
)
def test_funcao_auxiliar(uso: str, conf: str) -> None:
    assert regras(LIMPA + uso + "\n") == [("ODE006", 3, conf)]


def test_funcao_auxiliar_negativos() -> None:
    assert regras(LIMPA + "x = limpa(telefone)\n") == []
    # o parâmetro já se chama cnpj: um achado só, na própria operação
    src = 'def limpa(cnpj):\n    return re.sub(r"\\D", "", cnpj)\nx = limpa(cnpj)\n'
    assert regras(src) == [("ODE002", 2, "high")]
    # nome redefinido é ambíguo; função que tira só a máscara está correta
    assert regras(LIMPA + "def limpa(v):\n    return v\nx = limpa(cnpj)\n") == []
    assert regras('def m(v):\n    return re.sub(r"[./-]", "", v)\nx = m(cnpj)\n') == []
    assert regras('x = "".join(c for c in cnpj if c.isalnum())\n') == []


@pytest.mark.parametrize(
    "src",
    [
        'x = re.fullmatch(r"\\d{14}", cnpj)',
        'x = re.match(r"^\\d{2}\\.\\d{3}\\.\\d{3}/\\d{4}-\\d{2}$", cnpj)',
        'x = re.findall(r"\\d+", cnpj)',
        'x = df["CNPJ"].str.extract(r"(\\d+)")',
        "x = cnpj.isdigit()",
        'x = df["CNPJ"].str.isdigit()',
    ],
)
def test_so_digitos_em_cnpj(src: str) -> None:
    assert regras(src + "\n") == [("ODE007", 1, "review")]


def test_so_digitos_negativos() -> None:
    src = """
a = cpf.isdigit()
b = re.fullmatch(r"\\d{11}", cpf)
c = cnpj[i].isdigit()
d = re.fullmatch(r"[0-9A-Z]{12}\\d{2}", cnpj)
e = re.fullmatch(r"\\d{8}", cep)
"""
    assert regras(src) == []
