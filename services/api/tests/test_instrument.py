import dataclasses
from datetime import date

import pytest

from regtrace.clauses import Instrument
from regtrace.temporal import InstrumentTerms

TERMS = InstrumentTerms(date(2026, 11, 27), date(2027, 7, 1), True)


def test_stores_its_id_and_terms():
    instrument = Instrument("RBI/2026-27/311", TERMS)
    assert instrument.instrument_id == "RBI/2026-27/311"
    assert instrument.terms is TERMS


@pytest.mark.parametrize("bad_id", [None, 311, b"311", ["311"]], ids=["none", "int", "bytes", "list"])
def test_rejects_an_id_that_is_not_a_string(bad_id):
    with pytest.raises(TypeError, match="instrument_id"):
        Instrument(bad_id, TERMS)


@pytest.mark.parametrize("empty_id", ["", " ", "\t\n"], ids=["empty", "space", "whitespace"])
def test_rejects_an_empty_id(empty_id):
    with pytest.raises(ValueError, match="instrument_id"):
        Instrument(empty_id, TERMS)


@pytest.mark.parametrize(
    "bad_terms",
    [None, "terms", (date(2026, 11, 27), date(2027, 7, 1), True)],
    ids=["none", "string", "tuple"],
)
def test_rejects_terms_that_are_not_instrument_terms(bad_terms):
    with pytest.raises(TypeError, match="terms"):
        Instrument("RBI/2026-27/311", bad_terms)


def test_is_immutable():
    instrument = Instrument("RBI/2026-27/311", TERMS)
    with pytest.raises(dataclasses.FrozenInstanceError):
        instrument.instrument_id = "other"
    with pytest.raises(dataclasses.FrozenInstanceError):
        instrument.terms = TERMS


def test_equal_instruments_are_equal_and_hash_the_same():
    a = Instrument("RBI/2026-27/311", TERMS)
    b = Instrument("RBI/2026-27/311", InstrumentTerms(date(2026, 11, 27), date(2027, 7, 1), True))
    assert a == b
    assert hash(a) == hash(b)
    assert len({a, b}) == 1


def test_different_id_or_terms_are_not_equal():
    base = Instrument("RBI/2026-27/311", TERMS)
    assert base != Instrument("RBI/2026-27/312", TERMS)
    assert base != Instrument("RBI/2026-27/311", InstrumentTerms(date(2026, 11, 27), date(2027, 7, 2), True))
