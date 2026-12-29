import dataclasses
from datetime import date, datetime, timedelta

import pytest

from regtrace.clauses import ClauseVersion, Instrument, ValidityInterval, validity
from regtrace.temporal import (
    AdoptedOn,
    AdoptionStatusRequired,
    AdoptionUnknown,
    InstrumentTerms,
    InvalidAdoptionDate,
    NotAdopted,
)

# Illustrative test data, not regulatory facts. Intervals are [start, end).
ORIG = Instrument("ORIG", InstrumentTerms(date(2025, 1, 1), date(2025, 4, 1), False))
I311 = Instrument("RBI/2026-27/311", InstrumentTerms(date(2026, 11, 27), date(2027, 7, 1), True))

V1 = ClauseVersion("MD/68", "v1", ORIG, I311)  # substituted by 311
V2 = ClauseVersion("MD/68", "v2", I311)  # open


# --- ValidityInterval ---------------------------------------------------------

def test_an_open_interval_has_no_end():
    interval = ValidityInterval(date(2027, 7, 1), None)
    assert interval.start == date(2027, 7, 1)
    assert interval.end is None
    assert interval.is_empty is False


@pytest.mark.parametrize(
    "day, expected",
    [
        (date(2027, 6, 30), False),
        (date(2027, 7, 1), True),
        (date(2027, 7, 2), True),
        (date(2099, 1, 1), True),
    ],
    ids=["day_before_start", "on_start", "day_after", "far_future"],
)
def test_open_interval_contains(day, expected):
    assert ValidityInterval(date(2027, 7, 1), None).contains(day) is expected


@pytest.mark.parametrize(
    "day, expected",
    [
        (date(2027, 6, 30), False),
        (date(2027, 7, 1), True),
        (date(2027, 7, 9), True),
        (date(2027, 7, 10), False),
        (date(2027, 7, 11), False),
    ],
    ids=["day_before_start", "on_start", "last_day", "on_end", "day_after_end"],
)
def test_closed_interval_includes_start_and_excludes_end(day, expected):
    assert ValidityInterval(date(2027, 7, 1), date(2027, 7, 10)).contains(day) is expected


@pytest.mark.parametrize(
    "start, end",
    [(date(2027, 7, 1), date(2027, 7, 1)), (date(2027, 7, 1), date(2027, 6, 1))],
    ids=["end_equals_start", "end_before_start"],
)
def test_an_interval_that_ends_on_or_before_its_start_is_empty_and_contains_nothing(start, end):
    interval = ValidityInterval(start, end)
    assert interval.is_empty is True
    for day in (start - timedelta(days=1), start, end, end - timedelta(days=1), start + timedelta(days=1)):
        assert interval.contains(day) is False, day


@pytest.mark.parametrize("bad", [None, "2027-07-01", 20270701, datetime(2027, 7, 1, 9)], ids=["none", "str", "int", "datetime"])
def test_interval_rejects_a_bad_start(bad):
    with pytest.raises(TypeError, match="start"):
        ValidityInterval(bad, None)


@pytest.mark.parametrize("bad", ["2027-07-01", 20270701, datetime(2027, 7, 1, 9)], ids=["str", "int", "datetime"])
def test_interval_rejects_a_bad_end(bad):
    with pytest.raises(TypeError, match="end"):
        ValidityInterval(date(2027, 1, 1), bad)


@pytest.mark.parametrize("bad", [None, "2027-07-01", datetime(2027, 7, 1, 9)], ids=["none", "str", "datetime"])
def test_contains_rejects_a_bad_day(bad):
    with pytest.raises(TypeError):
        ValidityInterval(date(2027, 1, 1), None).contains(bad)


def test_interval_is_immutable_and_comparable():
    interval = ValidityInterval(date(2027, 1, 1), None)
    with pytest.raises(dataclasses.FrozenInstanceError):
        interval.start = date(2028, 1, 1)
    assert interval == ValidityInterval(date(2027, 1, 1), None)
    assert interval != ValidityInterval(date(2027, 1, 1), date(2028, 1, 1))
    assert hash(interval) == hash(ValidityInterval(date(2027, 1, 1), None))


# --- validity(): per-bank intervals derived from the instruments ---------------

@pytest.mark.parametrize(
    "adoptions, v1_end, v2_start",
    [
        ({I311.instrument_id: NotAdopted()}, date(2027, 7, 1), date(2027, 7, 1)),
        ({I311.instrument_id: AdoptedOn(date(2027, 3, 15))}, date(2027, 3, 15), date(2027, 3, 15)),
        ({I311.instrument_id: AdoptedOn(date(2027, 7, 1))}, date(2027, 7, 1), date(2027, 7, 1)),
        ({I311.instrument_id: AdoptedOn(date(2027, 9, 1))}, date(2027, 7, 1), date(2027, 7, 1)),
        # Adoption before issuance is clamped to issued_on (agreed assumption).
        ({I311.instrument_id: AdoptedOn(date(2026, 10, 15))}, date(2026, 11, 27), date(2026, 11, 27)),
    ],
    ids=["not_adopted", "early", "on_default", "late", "pre_issuance"],
)
def test_substitution_is_contiguous_for_every_adoption(adoptions, v1_end, v2_start):
    assert validity(V1, adoptions) == ValidityInterval(date(2025, 4, 1), v1_end)
    assert validity(V2, adoptions) == ValidityInterval(v2_start, None)


def test_the_instrument_that_ends_one_version_starts_the_next_on_the_same_day():
    adoptions = {I311.instrument_id: AdoptedOn(date(2027, 2, 2))}
    assert validity(V1, adoptions).end == validity(V2, adoptions).start


def test_an_open_version_has_no_end():
    assert validity(V2, {I311.instrument_id: NotAdopted()}).end is None


def test_a_missing_adoption_is_treated_as_unknown_and_not_as_not_adopted():
    # ORIG forbids early adoption, so unknown is answerable.
    assert validity(ClauseVersion("MD/1", "t", ORIG), {}).start == date(2025, 4, 1)
    # 311 allows early adoption, so a missing entry cannot be answered.
    with pytest.raises(AdoptionStatusRequired) as excinfo:
        validity(V2, {})
    assert excinfo.value.terms is I311.terms


def test_an_explicit_unknown_behaves_like_a_missing_entry():
    with pytest.raises(AdoptionStatusRequired):
        validity(V2, {I311.instrument_id: AdoptionUnknown()})
    with pytest.raises(AdoptionStatusRequired):
        validity(V1, {I311.instrument_id: AdoptionUnknown()})


def test_unknown_adoption_of_a_no_early_adoption_instrument_is_answerable():
    assert validity(V1, {ORIG.instrument_id: AdoptionUnknown(), I311.instrument_id: NotAdopted()}).start == date(2025, 4, 1)


def test_contradictory_adoption_data_raises():
    with pytest.raises(InvalidAdoptionDate):
        validity(V1, {ORIG.instrument_id: AdoptedOn(date(2025, 1, 15)), I311.instrument_id: NotAdopted()})


def test_a_retroactive_instrument_starts_on_its_default_start():
    retro = Instrument("RETRO", InstrumentTerms(date(2026, 11, 27), date(2026, 10, 1), True))
    assert validity(ClauseVersion("MD/1", "t", retro), {"RETRO": NotAdopted()}).start == date(2026, 10, 1)


def test_an_amendment_that_starts_before_the_version_it_amends_gives_an_empty_interval():
    # Late original, early amendment: for this bank the version never applies.
    late = Instrument("LATE", InstrumentTerms(date(2026, 1, 1), date(2028, 1, 1), False))
    early = Instrument("EARLY", InstrumentTerms(date(2026, 11, 1), date(2027, 7, 1), False))
    interval = validity(ClauseVersion("MD/1", "t", late, early), {})
    assert interval == ValidityInterval(date(2028, 1, 1), date(2027, 7, 1))
    assert interval.is_empty is True


@pytest.mark.parametrize("bad", [None, "version", V1.introduced_by], ids=["none", "string", "instrument"])
def test_validity_rejects_a_version_that_is_not_a_clause_version(bad):
    with pytest.raises(TypeError):
        validity(bad, {})


@pytest.mark.parametrize("bad", [None, [], "adoptions", [("a", NotAdopted())]], ids=["none", "list", "string", "pairs"])
def test_validity_rejects_adoptions_that_are_not_a_mapping(bad):
    with pytest.raises(TypeError, match="adoptions"):
        validity(V1, bad)


def test_validity_rejects_an_adoption_value_that_is_not_an_adoption_state():
    with pytest.raises(TypeError):
        validity(V1, {ORIG.instrument_id: "nope", I311.instrument_id: NotAdopted()})
