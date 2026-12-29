from datetime import date, timedelta

import pytest

from regtrace.temporal import (
    AdoptedOn,
    AdoptionStatusRequired,
    AdoptionUnknown,
    InstrumentTerms,
    InvalidAdoptionDate,
    NotAdopted,
    effective_date,
)

# Instrument 311: issued 2026-11-27, applies to everyone from 2027-07-01.
ISSUED = date(2026, 11, 27)
START = date(2027, 7, 1)


# --- Group A: not adopted -------------------------------------------------

@pytest.mark.parametrize("allowed", [True, False], ids=["allowed", "not_allowed"])
def test_not_adopted_starts_on_the_default_start(allowed):
    terms = InstrumentTerms(ISSUED, START, allowed)
    assert effective_date(terms, NotAdopted()) == START


# --- Group D: adoption status unknown -------------------------------------

def test_unknown_status_with_early_adoption_allowed_requires_a_status():
    terms = InstrumentTerms(ISSUED, START, True)
    with pytest.raises(AdoptionStatusRequired) as excinfo:
        effective_date(terms, AdoptionUnknown())
    assert excinfo.value.terms is terms


def test_unknown_status_with_early_adoption_not_allowed_starts_on_the_default_start():
    terms = InstrumentTerms(ISSUED, START, False)
    assert effective_date(terms, AdoptionUnknown()) == START


# --- Group B: early adoption allowed, bank adopted on a date ---------------

def test_adoption_between_issuance_and_default_start_uses_the_adoption_date():
    terms = InstrumentTerms(ISSUED, START, True)
    adopted = date(2027, 5, 1)
    assert effective_date(terms, AdoptedOn(adopted)) == adopted


def test_adoption_before_issuance_is_clamped_to_the_issue_date():
    # Business assumption, not a regulatory fact: an adoption date before
    # issued_on cannot take effect before the instrument exists.
    terms = InstrumentTerms(ISSUED, START, True)
    assert effective_date(terms, AdoptedOn(date(2026, 10, 15))) == ISSUED


def test_adoption_after_default_start_cannot_delay_the_default_start():
    # default_start is mandatory for everyone, so adopting late changes nothing.
    terms = InstrumentTerms(ISSUED, START, True)
    assert effective_date(terms, AdoptedOn(date(2027, 9, 1))) == START


def test_adoption_exactly_on_default_start_uses_the_default_start():
    terms = InstrumentTerms(ISSUED, START, True)
    assert effective_date(terms, AdoptedOn(START)) == START


def test_adoption_exactly_on_issue_date_uses_the_issue_date():
    terms = InstrumentTerms(ISSUED, START, True)
    assert effective_date(terms, AdoptedOn(ISSUED)) == ISSUED


# --- Group C: early adoption NOT allowed, bank adopted on a date -----------

NOT_ALLOWED = InstrumentTerms(ISSUED, START, False)


@pytest.mark.parametrize(
    "adopted",
    [date(2027, 5, 1), date(2027, 6, 30), date(2026, 10, 15)],
    ids=["before_default", "one_day_before_default", "before_issuance"],
)
def test_early_adoption_not_allowed_rejects_adoption_before_default_start(adopted):
    # The pre-issuance clamp applies only when early adoption is allowed.
    with pytest.raises(InvalidAdoptionDate) as excinfo:
        effective_date(NOT_ALLOWED, AdoptedOn(adopted))
    assert excinfo.value.adoption_date == adopted
    assert excinfo.value.default_start == START
    assert excinfo.value.reason


@pytest.mark.parametrize(
    "adopted",
    [START, date(2027, 9, 1)],
    ids=["on_default_start", "after_default_start"],
)
def test_early_adoption_not_allowed_accepts_adoption_on_or_after_default_start(adopted):
    assert effective_date(NOT_ALLOWED, AdoptedOn(adopted)) == START


# --- Group E: retroactive instrument (default_start before issued_on) -------
# Assumption, not a regulatory fact: the software accepts a default_start before
# issued_on and makes no claim that it is legally valid.

RETRO_START = date(2026, 10, 1)
RETRO_ALLOWED = InstrumentTerms(ISSUED, RETRO_START, True)
RETRO_NOT_ALLOWED = InstrumentTerms(ISSUED, RETRO_START, False)


def test_retroactive_not_adopted_uses_the_default_start_as_given():
    assert effective_date(RETRO_ALLOWED, NotAdopted()) == RETRO_START


def test_retroactive_pre_issuance_adoption_gives_default_start_later_than_adoption():
    # Required edge case: the 2026-09-01 adoption is clamped to issuance, then
    # min() picks default_start. The result is LATER than the adoption date.
    adopted = date(2026, 9, 1)
    result = effective_date(RETRO_ALLOWED, AdoptedOn(adopted))
    assert result == RETRO_START
    assert result > adopted


def test_retroactive_later_adoption_is_not_later_than_not_adopting():
    assert effective_date(RETRO_ALLOWED, AdoptedOn(date(2026, 12, 1))) == RETRO_START


def test_retroactive_not_allowed_rejects_adoption_before_default_start():
    with pytest.raises(InvalidAdoptionDate) as excinfo:
        effective_date(RETRO_NOT_ALLOWED, AdoptedOn(date(2026, 9, 1)))
    assert excinfo.value.adoption_date == date(2026, 9, 1)
    assert excinfo.value.default_start == RETRO_START


def test_retroactive_unknown_status_still_requires_a_status():
    with pytest.raises(AdoptionStatusRequired):
        effective_date(RETRO_ALLOWED, AdoptionUnknown())


# --- Group F: wrong kinds of input -------------------------------------------

@pytest.mark.parametrize(
    "bad_adoption",
    [None, "NotAdopted", NotAdopted, 20270701, date(2027, 5, 1)],
    ids=["none", "string", "class_not_instance", "int", "bare_date"],
)
def test_rejects_anything_that_is_not_an_adoption_state(bad_adoption):
    with pytest.raises(TypeError):
        effective_date(InstrumentTerms(ISSUED, START, True), bad_adoption)


@pytest.mark.parametrize(
    "bad_terms",
    [None, "terms", (ISSUED, START, True)],
    ids=["none", "string", "tuple"],
)
def test_rejects_terms_that_are_not_instrument_terms(bad_terms):
    with pytest.raises(TypeError):
        effective_date(bad_terms, NotAdopted())


def test_accepts_a_subclass_of_an_adoption_state():
    class RecordedNotAdopted(NotAdopted):
        pass

    terms = InstrumentTerms(ISSUED, START, True)
    assert effective_date(terms, RecordedNotAdopted()) == START


def test_accepts_a_subclass_of_instrument_terms():
    class Amendment(InstrumentTerms):
        pass

    assert effective_date(Amendment(ISSUED, START, True), NotAdopted()) == START


# --- Group G: consistency rules across many dates ----------------------------

def _every_ten_days(first, last):
    day = first
    while day <= last:
        yield day
        day += timedelta(days=10)


SWEEP = list(_every_ten_days(date(2026, 8, 1), date(2027, 12, 31)))


@pytest.mark.parametrize(
    "terms",
    [InstrumentTerms(ISSUED, START, True), RETRO_ALLOWED],
    ids=["normal", "retroactive"],
)
def test_adopting_never_starts_later_than_not_adopting(terms):
    baseline = effective_date(terms, NotAdopted())
    for day in SWEEP:
        assert effective_date(terms, AdoptedOn(day)) <= baseline, day


def test_adoption_never_starts_before_issuance_for_normal_terms():
    terms = InstrumentTerms(ISSUED, START, True)
    for day in SWEEP:
        assert effective_date(terms, AdoptedOn(day)) >= ISSUED, day


def test_without_early_adoption_the_result_is_the_default_start_or_an_error():
    for day in SWEEP:
        if day < START:
            with pytest.raises(InvalidAdoptionDate):
                effective_date(NOT_ALLOWED, AdoptedOn(day))
        else:
            assert effective_date(NOT_ALLOWED, AdoptedOn(day)) == START, day
