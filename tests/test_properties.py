"""Testes de propriedade (Hypothesis): invariantes do cálculo e da normalização."""

from __future__ import annotations

import string

from hypothesis import assume, given
from hypothesis import strategies as st

from ode_alfa import cnpj, cpf

ALNUM = string.digits + string.ascii_uppercase
cnpj_base = st.text(alphabet=ALNUM, min_size=12, max_size=12)
cpf_base = st.text(alphabet=string.digits, min_size=9, max_size=9)


@given(cnpj_base)
def test_cnpj_com_dv_calculado_valida(base: str) -> None:
    assume(len(set(base)) > 1)
    r = cnpj.validate(base + cnpj.calculate_dv(base))
    assert r.valid and r.reason == "OK"


@given(cpf_base)
def test_cpf_com_dv_calculado_valida(base: str) -> None:
    assume(len(set(base)) > 1)
    assert cpf.is_valid(base + cpf.calculate_dv(base))


@given(cnpj_base)
def test_normalize_idempotente_e_inverso_de_format(base: str) -> None:
    raw = base + cnpj.calculate_dv(base)
    assert cnpj.normalize(raw) == raw
    assert cnpj.normalize(cnpj.normalize(raw)) == raw
    assert cnpj.normalize(cnpj.format(raw)) == raw
    assert cnpj.normalize(raw.lower()) == raw


@given(cnpj_base, st.integers(0, 1), st.sampled_from(string.digits))
def test_dv_adulterado_e_rejeitado(base: str, pos: int, novo: str) -> None:
    assume(len(set(base)) > 1)
    dv = cnpj.calculate_dv(base)
    assume(dv[pos] != novo)
    errado = dv[:pos] + novo + dv[pos + 1 :]
    r = cnpj.validate(base + errado)
    assert not r.valid and r.reason == "DV_MISMATCH" and r.expected_dv == dv


@given(cnpj_base, st.integers(0, 11), st.data())
def test_troca_congruente_mod_11_nao_muda_dv(base: str, i: int, data: st.DataObject) -> None:
    # Propriedade da regra oficial: se a diferença de valor é múltiplo de 11, o DV não muda.
    congruentes = [c for c in ALNUM if c != base[i] and (ord(c) - ord(base[i])) % 11 == 0]
    assume(congruentes)
    c = data.draw(st.sampled_from(congruentes))
    trocado = base[:i] + c + base[i + 1 :]
    assert cnpj.calculate_dv(trocado) == cnpj.calculate_dv(base)


@given(st.one_of(st.none(), st.booleans(), st.integers(), st.floats(), st.binary()))
def test_tipos_nao_texto_nunca_lancam(valor: object) -> None:
    for doc in (cpf, cnpj):
        r = doc.validate(valor)
        assert not r.valid
        assert r.reason in {"MISSING", "EXPECTED_ASCII_TEXT"}


@given(st.text())
def test_validate_nunca_lanca(valor: str) -> None:
    for doc in (cpf, cnpj):
        assert doc.validate(valor).reason in {
            "OK",
            "EXPECTED_ASCII_TEXT",
            "INVALID_FORMAT",
            "REPEATED_SEQUENCE",
            "DV_MISMATCH",
        }
