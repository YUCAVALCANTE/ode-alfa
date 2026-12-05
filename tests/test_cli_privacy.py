"""Privacidade da CLI e das exceções: o identificador não aparece onde não foi pedido."""

from __future__ import annotations

import io

import pytest

from ode_alfa import cpf
from ode_alfa.cli import main

CPF_DIDATICO = "123.456.789-09"


@pytest.mark.parametrize("valor", [CPF_DIDATICO, "123.456.789-00", "123456789"])
def test_validate_nao_ecoa(valor: str, capsys: pytest.CaptureFixture[str]) -> None:
    main(["validate", "cpf", valor])
    saida = capsys.readouterr()
    digitos = "".join(c for c in valor if c.isdigit())
    assert digitos not in saida.out.replace(".", "").replace("-", "")
    assert digitos not in saida.err


def test_stdin_nao_ecoa(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr("sys.stdin", io.StringIO(f"{CPF_DIDATICO}\n12345678900\n"))
    assert main(["validate", "cpf", "-"]) == 1
    assert capsys.readouterr().out.split() == ["OK", "DV_MISMATCH"]


def test_excecoes_trazem_so_o_codigo() -> None:
    for chamada in (lambda: cpf.normalize("123.456.78909"), lambda: cpf.calculate_dv("12345")):
        with pytest.raises(ValueError) as exc:
            chamada()
        assert str(exc.value) in {"INVALID_FORMAT", "INVALID_BASE"}


def test_format_nao_valida() -> None:
    # Documentado: format aplica a máscara mesmo com DV errado.
    assert cpf.format("12345678900") == "123.456.789-00"
    assert not cpf.is_valid("12345678900")
