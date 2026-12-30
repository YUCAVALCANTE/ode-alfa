"""Scanner de SQL, regra do 0001, chave de acesso e saída SARIF."""

from __future__ import annotations

import builtins
import json
from pathlib import Path

import pytest

from ode_alfa.audit.sarif import to_sarif
from ode_alfa.audit.scanner import scan_path, scan_source
from ode_alfa.cli import main
from ode_alfa.errors import ConfigurationError, MissingDependencyError

pytest.importorskip("sqlglot")
from ode_alfa.audit.sql import UnsupportedSQL, scan_sql


def regras(sql: str, dialect: str | None = None) -> list[str]:
    return [f.rule_id for f in scan_sql(sql, dialect=dialect)]


@pytest.mark.parametrize(
    ("dialeto", "sql", "regra"),
    [
        (None, "SELECT CAST(c.cnpj AS BIGINT) FROM c", "ODE001"),
        ("postgres", "SELECT cnpj::numeric(14) FROM c", "ODE001"),
        ("tsql", "SELECT TRY_CONVERT(bigint, cnpj) FROM c", "ODE001"),
        ("bigquery", "SELECT SAFE_CAST(cnpj AS INT64) FROM c", "ODE001"),
        ("oracle", "SELECT TO_NUMBER(nr_cnpj) FROM c", "ODE001"),
        ("postgres", "SELECT regexp_replace(cnpj, '[^0-9]', '', 'g') FROM c", "ODE002"),
        ("snowflake", "SELECT REGEXP_REPLACE(cnpj, '\\\\D', '') FROM c", "ODE002"),
        ("bigquery", "SELECT REGEXP_REPLACE(cnpj, r'\\D', '') FROM c", "ODE002"),
        ("oracle", "SELECT REGEXP_REPLACE(cnpj, '[^0-9]') FROM c", "ODE002"),
        (None, "CREATE TABLE c (id INT, cnpj BIGINT)", "ODE003"),
        (None, "ALTER TABLE c ALTER COLUMN cnpj TYPE BIGINT", "ODE003"),
        (None, "ALTER TABLE c ADD COLUMN cnpj NUMERIC(14)", "ODE003"),
        ("postgres", "SELECT lpad(cnpj, 14, '0') FROM c", "ODE005"),
        ("tsql", "SELECT RIGHT(REPLICATE('0', 14) + cnpj, 14) FROM c", "ODE005"),
        ("postgres", "SELECT 1 FROM c WHERE cnpj ~ '^[0-9]{14}$'", "ODE007"),
        (None, "SELECT 1 FROM c WHERE SUBSTRING(cnpj, 9, 4) = '0001'", "ODE008"),
        (None, "SELECT CAST(chave_nfe AS BIGINT) FROM n", "ODE001"),
    ],
)
def test_sql_positivos(dialeto: str | None, sql: str, regra: str) -> None:
    assert regras(sql, dialeto) == [regra]


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT CAST(valor AS BIGINT) FROM c",
        "SELECT CAST(LENGTH(cnpj) AS INT), COUNT(cnpj) FROM c",
        "SELECT CAST(CASE WHEN cnpj = 'x' THEN 1 ELSE 0 END AS INT) FROM c",
        "SELECT CAST(cnpj AS VARCHAR(14)) FROM c",
        "CREATE TABLE c (id BIGINT, cnpj CHAR(14))",
        "SELECT 'CAST(cnpj AS BIGINT)' -- CAST(cnpj AS BIGINT)",
        "SELECT CAST(cnpj AS BIGINT) FROM c -- ode-alfa: ignore[ODE001]",
        "SELECT 1 FROM c WHERE cpf ~ '^[0-9]{11}$'",
    ],
)
def test_sql_negativos(sql: str) -> None:
    assert regras(sql, "postgres") == []


def test_posicao_e_jinja() -> None:
    sql = (
        "{{ config(\n  materialized='table'\n) }}\n"
        "{% if x %}\nSELECT\n  CAST(cnpj AS BIGINT)\nFROM {{ ref('clientes') }}\n{% endif %}\n"
    )
    com_config = sql.replace("{{ config(\n  materialized='table'\n) }}\n", "")
    f = scan_sql(com_config)[0]
    assert (f.line, f.column) == (3, 8)
    assert [(x.rule_id, x.line) for x in scan_sql(sql)] == [("ODE001", 6)]


def test_sql_nao_analisado(tmp_path: Path) -> None:
    with pytest.raises(UnsupportedSQL):
        scan_sql("GRANT SELECT ON c TO cnpj_reader; VACUUM cnpj_clientes")
    (tmp_path / "ruim.sql").write_text("SELECT FROM WHERE ((", encoding="utf-8")
    (tmp_path / "ok.SQL").write_text("SELECT CAST(cnpj AS BIGINT) FROM c", encoding="utf-8")
    rep = scan_path(tmp_path, sql=True)
    assert [s.reason for s in rep.skipped] == ["SYNTAX_ERROR"] and len(rep.findings) == 1
    assert scan_path(tmp_path).files_scanned == 0  # sem sql=True, nada muda
    with pytest.raises(ConfigurationError):
        scan_path(tmp_path, sql=True, dialect="klingon")


def test_sem_sqlglot(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    real = builtins.__import__

    def falso(name: str, *a: object, **k: object) -> object:
        if name == "sqlglot":
            raise ImportError
        return real(name, *a, **k)  # type: ignore[arg-type]

    monkeypatch.setattr(builtins, "__import__", falso)
    with pytest.raises(MissingDependencyError):
        scan_path(tmp_path, sql=True)


def test_0001_e_chave_em_python() -> None:
    src = (
        'a = cnpj[8:12] == "0001"\n'
        "b = int(chave_nfe)\n"
        'c = re.fullmatch(r"\\d{44}", chNFe)\n'
        'd = codigo == "0001"\n'
        "e = int(chave_acesso)\n"
        "f = int(chave_primaria)\n"
        "g = int(chave_negocio)\n"
    )
    assert [(f.rule_id, f.line, f.confidence) for f in scan_source(src)] == [
        ("ODE008", 1, "review"),
        ("ODE001", 2, "high"),
        ("ODE007", 3, "review"),
        ("ODE001", 5, "review"),
    ]


def test_sarif(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    src = tmp_path / "src"
    src.mkdir()
    (src / "a b.py").write_text("n = int(cnpj)\n", encoding="utf-8")
    (src / "q.sql").write_text("SELECT 1 FROM c WHERE cnpj ~ '^[0-9]{14}$'", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    assert main(["scan", "src", "--dialect", "postgres", "--format", "sarif"]) == 1
    run = json.loads(capsys.readouterr().out)["runs"][0]
    loc = [r["locations"][0]["physicalLocation"] for r in run["results"]]
    assert [x["artifactLocation"]["uri"] for x in loc] == ["src/a%20b.py", "src/q.sql"]
    assert [r["level"] for r in run["results"]] == ["warning", "note"]
    ids = [r["id"] for r in run["tool"]["driver"]["rules"]]
    assert all(ids[r["ruleIndex"]] == r["ruleId"] for r in run["results"])
    (src / "x.py").write_text("def (", encoding="utf-8")
    doc = to_sarif(scan_path(src))
    assert '"executionSuccessful": false' in json.dumps(doc)
