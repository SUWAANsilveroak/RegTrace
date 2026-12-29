from dataclasses import FrozenInstanceError
from datetime import date, datetime

import pytest

from regtrace.temporal import InstrumentTerms

ISSUED = date(2026, 11, 27)
START = date(2027, 7, 1)

BAD_DATES = [
    datetime(2026, 11, 27, 9, 30),
    "2026-11-27",
    20261127,
    None,
]
BAD_DATE_IDS = ["datetime", "string", "int", "none"]


@pytest.mark.parametrize("allowed", [True, False])
def test_accepts_both_boolean_values(allowed):
    terms = InstrumentTerms(ISSUED, START, allowed)
    assert terms.early_adoption_allowed is allowed


def test_keeps_the_dates_it_was_given():
    terms = InstrumentTerms(ISSUED, START, True)
    assert terms.issued_on == ISSUED
    assert terms.default_start == START


@pytest.mark.parametrize("bad_flag", ["False", 0, 1, None], ids=["string", "zero", "one", "none"])
def test_rejects_anything_but_a_real_boolean(bad_flag):
    with pytest.raises(TypeError, match="InstrumentTerms.early_adoption_allowed"):
        InstrumentTerms(ISSUED, START, bad_flag)


@pytest.mark.parametrize("bad_date", BAD_DATES, ids=BAD_DATE_IDS)
def test_rejects_non_plain_date_for_issued_on(bad_date):
    with pytest.raises(TypeError, match="InstrumentTerms.issued_on"):
        InstrumentTerms(bad_date, START, True)


@pytest.mark.parametrize("bad_date", BAD_DATES, ids=BAD_DATE_IDS)
def test_rejects_non_plain_date_for_default_start(bad_date):
    with pytest.raises(TypeError, match="InstrumentTerms.default_start"):
        InstrumentTerms(ISSUED, bad_date, True)


@pytest.mark.parametrize("field, new_value", [
    ("issued_on", date(2026, 1, 1)),
    ("default_start", date(2026, 1, 1)),
    ("early_adoption_allowed", False),
])
def test_is_immutable(field, new_value):
    terms = InstrumentTerms(ISSUED, START, True)
    with pytest.raises(FrozenInstanceError):
        setattr(terms, field, new_value)


def test_accepts_a_retroactive_default_start():
    # Assumption, not a regulatory fact: whether a default_start before
    # issued_on is legally valid is unresolved. The software does not
    # reject it and makes no claim that it is valid.
    retroactive_start = date(2026, 10, 1)
    terms = InstrumentTerms(ISSUED, retroactive_start, True)
    assert terms.default_start == retroactive_start
    assert terms.default_start < terms.issued_on


def test_equal_terms_are_equal_and_hashable():
    first = InstrumentTerms(ISSUED, START, True)
    second = InstrumentTerms(ISSUED, START, True)
    assert first == second
    assert hash(first) == hash(second)
