"""Testes do núcleo: exemplos oficiais e públicos, entradas inválidas e propriedades do DV."""

import random
import string

import pytest

from ode_alfa import Validation, cnpj, cpf
from ode_alfa.cli import main

# "12345678909" com dígitos de largura total (U+FF10...), comuns em textos colados de PDFs.
LARGURA_TOTAL = "".join(chr(0xFF10 + int(c)) for c in "12345678909")


# Exemplos públicos: CPF didático (documentação), CNPJ do Banco do Brasil (00.000.000/0001-91)
# e a primeira inscrição alfanumérica anunciada pela Receita Federal em 31/07/2026.
def test_cpf_exemplo() -> None:
    assert cpf.calculate_dv("123456789") == "09"
    assert cpf.is_valid("123.456.789-09")
    assert cpf.is_valid("12345678909")
    assert cpf.format("12345678909") == "123.456.789-09"


def test_cnpj_numerico() -> None:
    assert cnpj.calculate_dv("000000000001") == "91"
    assert cnpj.is_valid("00.000.000/0001-91")


def test_cnpj_alfanumerico_oficial() -> None:
    # Documento da Receita: base 00000000E08G, S1 = 175 (DV1 = 1), S2 = 229 (DV2 = 2).
    assert cnpj.calculate_dv("00000000E08G") == "12"
    assert cnpj.calculate_dv("00000000e08g") == "12"
    assert cnpj.is_valid("00.000.000/E08G-12")
    assert cnpj.normalize("00.000.000/e08g-12") == "00000000E08G12"
    assert cnpj.format("00000000E08G12") == "00.000.000/E08G-12"


def test_resultado_estruturado() -> None:
    r = cnpj.validate("00.000.000/E08G-13")
    assert r == Validation(False, "00000000E08G13", "DV_MISMATCH", "12")
    assert not r
    assert cnpj.validate(None).reason == "MISSING"
    assert cnpj.validate("00000000000000").reason == "REPEATED_SEQUENCE"
    assert cpf.validate("111.111.111-11").reason == "REPEATED_SEQUENCE"
    assert cpf.validate(12345678909).reason == "EXPECTED_ASCII_TEXT"
    assert cpf.validate(LARGURA_TOTAL).reason == "EXPECTED_ASCII_TEXT"
    assert cpf.validate("123.456.789/09").reason == "INVALID_FORMAT"


@pytest.mark.parametrize(
    "valor",
    [
        None,
        12345678909,
        "",
        "   ",
        "111.111.111-11",
        "123.456.789/09",
        "123456789-09",
        "123.456.78909",
        "1234567890",
        "123456789090",
        LARGURA_TOTAL,
        "12345678908",
    ],
)
def test_cpf_invalidos(valor: object) -> None:
    assert cpf.is_valid(valor) is False


@pytest.mark.parametrize(
    "valor",
    [
        "00.000.000/E08G-1A",
        "00000000E08G1",
        "00.000.000E08G-12",
        "00 000 000 E08G 12",
        "00.000.000/É08G-12",
        191,
        "00000000E08G12 extra",
    ],
)
def test_cnpj_invalidos(valor: object) -> None:
    assert cnpj.is_valid(valor) is False


def test_base_invalida() -> None:
    for fn, base in [
        (cnpj.calculate_dv, "123"),
        (cpf.calculate_dv, "ABC123456"),
        (cpf.calculate_dv, None),
    ]:
        with pytest.raises(ValueError):
            fn(base)


def test_espacos_nas_pontas_sao_aceitos() -> None:
    assert cnpj.is_valid("  00.000.000/E08G-12\n")


def test_dv_calculado_sempre_valida() -> None:
    rnd = random.Random(42)
    simbolos = string.digits + string.ascii_uppercase
    for _ in range(2000):
        base = "".join(rnd.choice(simbolos) for _ in range(12))
        completo = base + cnpj.calculate_dv(base)
        if len(set(completo)) > 1:
            assert cnpj.is_valid(completo)
            assert cnpj.normalize(cnpj.format(completo)) == completo
        b = "".join(rnd.choice(string.digits) for _ in range(9))
        c = b + cpf.calculate_dv(b)
        if len(set(c)) > 1:
            assert cpf.is_valid(c)


def test_troca_de_um_caractere() -> None:
    # Módulo 11 detecta a troca de um caractere, exceto quando os valores (ASCII - 48) diferem
    # por múltiplo de 11. Com letras isso acontece: 6<->A, 7<->B, 8<->C, 9<->D, A<->L etc.
    # É uma limitação da regra oficial do CNPJ alfanumérico, documentada no README.
    valido = "00000000E08G12"
    nao_detectadas = []
    for i in range(14):
        for ch in string.digits + ("" if i >= 12 else string.ascii_uppercase):
            if ch == valido[i]:
                continue
            trocado = valido[:i] + ch + valido[i + 1 :]
            if (ord(ch) - ord(valido[i])) % 11:
                assert not cnpj.is_valid(trocado)
            else:
                nao_detectadas.append(trocado)
                assert cnpj.is_valid(trocado)
    assert "00000000E08G12".replace("8", "C") in nao_detectadas


def test_cli(capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch) -> None:
    assert main(["validate", "cnpj", "00.000.000/E08G-12"]) == 0
    assert main(["validate", "cpf", "123.456.789-10"]) == 1
    assert main(["dv", "cnpj", "00000000E08G"]) == 0
    assert main(["format", "cpf", "12345678909"]) == 0
    assert main(["dv", "cpf", "12"]) == 2
    saida = capsys.readouterr().out.split()
    assert saida == ["OK", "DV_MISMATCH", "12", "123.456.789-09", "INVALID_BASE"]
    assert "12345678910" not in " ".join(saida)  # nunca ecoa o CPF

    import io

    monkeypatch.setattr("sys.stdin", io.StringIO("123.456.789-09\n111.111.111-11\n"))
    assert main(["validate", "cpf", "-"]) == 1
    assert capsys.readouterr().out.split() == ["OK", "REPEATED_SEQUENCE"]


def test_repr_nao_expoe_identificador() -> None:
    r = cpf.validate("123.456.789-09")
    assert r.normalized == "12345678909"
    assert "12345678909" not in repr(r)
    assert "12345678909" not in str(r)
