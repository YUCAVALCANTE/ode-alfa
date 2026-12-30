"""Chave de acesso: DV (NT Conjunta DFe 2025.001), CNPJ alfanumérico embutido e CLI."""

from __future__ import annotations

import pytest

from ode_alfa import cnpj, nfe_key
from ode_alfa.cli import main

NUM = "52060433009911002506550120000007800267301615"  # exemplo numérico público


def dv_do_anexo(base: str) -> str:
    """Transcrição independente do Anexo II da nota técnica (direita para a esquerda, 2 a 9)."""
    soma, peso = 0, 2
    for c in reversed(base):
        soma += (ord(c) - 48) * peso
        peso = 2 if peso == 9 else peso + 1
    dv = 11 - soma % 11
    return "0" if dv >= 10 else str(dv)


def alfa() -> str:
    base = "352612" + "12ABC34501DE35" + "55001000000123" + "1" + "12345678"
    assert len(base) == 43
    return base + dv_do_anexo(base)


def test_numerica_e_alfanumerica() -> None:
    assert nfe_key.is_valid(NUM)
    r = nfe_key.validate(alfa().lower())
    assert r and r.reason == "OK" and r.normalized == alfa()
    assert alfa() not in repr(r)
    grupos = " ".join(alfa()[i : i + 4] for i in range(0, 44, 4))
    assert nfe_key.normalize(grupos) == alfa()


def test_dv_igual_ao_do_anexo() -> None:
    for n in range(500):
        base = f"{n:06d}" + "12ABC34501DE35"[: n % 13].ljust(12, "7") + f"{n * 7919:025d}"
        assert nfe_key.calculate_dv(base) == dv_do_anexo(base)


def test_motivos() -> None:
    assert nfe_key.validate(None).reason == "MISSING"
    assert nfe_key.validate(int(NUM)).reason == "EXPECTED_ASCII_TEXT"
    assert nfe_key.validate(NUM[:-1]).reason == "INVALID_FORMAT"
    assert nfe_key.validate("A" + NUM[1:]).reason == "INVALID_FORMAT"  # letra fora do CNPJ
    r = nfe_key.validate(NUM[:-1] + "4")
    assert (r.reason, r.expected_dv) == ("DV_MISMATCH", "5")
    with pytest.raises(ValueError, match="INVALID_BASE"):
        nfe_key.calculate_dv(NUM)


def test_cnpj_do_emitente() -> None:
    assert nfe_key.issuer_cnpj(alfa()) == "12ABC34501DE35"
    assert cnpj.is_valid(nfe_key.issuer_cnpj(NUM))
    assert nfe_key.issuer_cnpj(NUM[:6] + "00012345678909" + NUM[20:]) is None  # campo com CPF


def test_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["validate", "chave", NUM]) == 0
    assert main(["validate", "chave", NUM[:-1] + "4"]) == 1
    assert main(["dv", "chave", NUM[:-1]]) == 0
    assert main(["dv", "chave", "x"]) == 2
    assert capsys.readouterr().out.split() == ["OK", "DV_MISMATCH", "5", "INVALID_BASE"]
    with pytest.raises(SystemExit):
        main(["format", "chave", NUM])
