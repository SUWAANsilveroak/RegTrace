from datetime import date, datetime, timedelta

import pytest

from regtrace.temporal import (
    AdoptedOn,
    AdoptionStatusRequired,
    AdoptionUnknown,
    InstrumentTerms,
    InvalidAdoptionDate,
    NotAdopted,
    effective_date,
    is_in_force,
)

# is_in_force answers one question: does the instrument LEGALLY apply to this
# bank on this date? It does not model what the bank knew or could access then.

# Instrument 311: issued 2026-11-27, applies to everyone from 2027-07-01.
ISSUED = date(2026, 11, 27)
START = date(2027, 7, 1)
ALLOWED = InstrumentTerms(ISSUED, START, True)
NOT_ALLOWED = InstrumentTerms(ISSUED, START, False)

# Assumption, not a regulatory fact: the software accepts a default_start before
# issued_on and makes no claim that it is legally valid.
RETRO_START = date(2026, 10, 1)
RETRO_ALLOWED = InstrumentTerms(ISSUED, RETRO_START, True)
RETRO_NOT_ALLOWED = InstrumentTerms(ISSUED, RETRO_START, False)


def case(case_id, terms, adoption, as_of, expected):
    return pytest.param(terms, adoption, as_of, expected, id=case_id)


# --- Groups H, I, K, L: the boolean answer -----------------------------------

ANSWER_CASES = [
    # H: not adopted. In force from default_start, whatever the flag says.
    case("H-allowed-day_before_default", ALLOWED, NotAdopted(), date(2027, 6, 30), False),
    case("H-allowed-on_default", ALLOWED, NotAdopted(), date(2027, 7, 1), True),
    case("H-allowed-day_after_default", ALLOWED, NotAdopted(), date(2027, 7, 2), True),
    case("H-allowed-far_after", ALLOWED, NotAdopted(), date(2030, 1, 1), True),
    case("H-not_allowed-day_before_default", NOT_ALLOWED, NotAdopted(), date(2027, 6, 30), False),
    case("H-not_allowed-on_default", NOT_ALLOWED, NotAdopted(), date(2027, 7, 1), True),
    case("H-not_allowed-day_after_default", NOT_ALLOWED, NotAdopted(), date(2027, 7, 2), True),
    case("H-not_allowed-far_after", NOT_ALLOWED, NotAdopted(), date(2030, 1, 1), True),
    # I: adopted, early adoption allowed. Effective date is the adoption date,
    # clamped to issuance and capped at default_start.
    case("I-between-day_before_adoption", ALLOWED, AdoptedOn(date(2027, 5, 1)), date(2027, 4, 30), False),
    case("I-between-on_adoption", ALLOWED, AdoptedOn(date(2027, 5, 1)), date(2027, 5, 1), True),
    case("I-between-day_after_adoption", ALLOWED, AdoptedOn(date(2027, 5, 1)), date(2027, 5, 2), True),
    case("I-after_default-day_before_default", ALLOWED, AdoptedOn(date(2027, 9, 1)), date(2027, 6, 30), False),
    case("I-after_default-on_default", ALLOWED, AdoptedOn(date(2027, 9, 1)), date(2027, 7, 1), True),
    case("I-after_default-on_adoption", ALLOWED, AdoptedOn(date(2027, 9, 1)), date(2027, 9, 1), True),
    case("I-pre_issuance-on_adoption_date", ALLOWED, AdoptedOn(date(2026, 10, 15)), date(2026, 10, 15), False),
    case("I-pre_issuance-day_before_issuance", ALLOWED, AdoptedOn(date(2026, 10, 15)), date(2026, 11, 26), False),
    case("I-pre_issuance-on_issuance", ALLOWED, AdoptedOn(date(2026, 10, 15)), date(2026, 11, 27), True),
    # J (boolean part): early adoption not allowed, adoption on or after default.
    case("J-on_default-day_before", NOT_ALLOWED, AdoptedOn(START), date(2027, 6, 30), False),
    case("J-on_default-on_default", NOT_ALLOWED, AdoptedOn(START), date(2027, 7, 1), True),
    case("J-after_default-day_before_default", NOT_ALLOWED, AdoptedOn(date(2027, 9, 1)), date(2027, 6, 30), False),
    case("J-after_default-on_default", NOT_ALLOWED, AdoptedOn(date(2027, 9, 1)), date(2027, 7, 1), True),
    # K: unknown status where the answer is still certain.
    case("K-allowed-on_default", ALLOWED, AdoptionUnknown(), date(2027, 7, 1), True),
    case("K-allowed-day_after_default", ALLOWED, AdoptionUnknown(), date(2027, 7, 2), True),
    case("K-allowed-far_after", ALLOWED, AdoptionUnknown(), date(2030, 1, 1), True),
    case("K-not_allowed-day_before_default", NOT_ALLOWED, AdoptionUnknown(), date(2027, 6, 30), False),
    case("K-not_allowed-on_default", NOT_ALLOWED, AdoptionUnknown(), date(2027, 7, 1), True),
    # L: retroactive instrument. "In force" means legally in force, so a date
    # before issuance but on/after default_start answers True.
    case("L-not_adopted-day_before_default", RETRO_ALLOWED, NotAdopted(), date(2026, 9, 30), False),
    case("L-not_adopted-on_default", RETRO_ALLOWED, NotAdopted(), date(2026, 10, 1), True),
    case("L-not_adopted-before_issuance_after_default", RETRO_ALLOWED, NotAdopted(), date(2026, 10, 15), True),
    case("L-early_adopter-day_before_default", RETRO_ALLOWED, AdoptedOn(date(2026, 9, 1)), date(2026, 9, 30), False),
    case("L-early_adopter-on_default", RETRO_ALLOWED, AdoptedOn(date(2026, 9, 1)), date(2026, 10, 1), True),
    case("L-late_adopter-day_before_default", RETRO_ALLOWED, AdoptedOn(date(2026, 12, 1)), date(2026, 9, 30), False),
    case("L-late_adopter-on_default", RETRO_ALLOWED, AdoptedOn(date(2026, 12, 1)), date(2026, 10, 1), True),
    case("L-unknown-not_allowed-day_before", RETRO_NOT_ALLOWED, AdoptionUnknown(), date(2026, 9, 30), False),
    case("L-unknown-not_allowed-on_default", RETRO_NOT_ALLOWED, AdoptionUnknown(), date(2026, 10, 1), True),
    case("L-unknown-allowed-on_default", RETRO_ALLOWED, AdoptionUnknown(), date(2026, 10, 1), True),
]


@pytest.mark.parametrize("terms, adoption, as_of, expected", ANSWER_CASES)
def test_is_in_force_answer(terms, adoption, as_of, expected):
    # "is", not "==": the result must be a real bool.
    assert is_in_force(terms, adoption, as_of) is expected


# --- Group J: contradictory data is never hidden behind a boolean -----------

@pytest.mark.parametrize(
    "as_of",
    [date(2027, 4, 1), date(2027, 5, 1), date(2027, 6, 30), date(2027, 7, 1), date(2030, 1, 1)],
    ids=["well_before", "on_adoption", "day_before_default", "on_default", "far_after"],
)
def test_invalid_adoption_raises_whatever_the_as_of_date(as_of):
    with pytest.raises(InvalidAdoptionDate) as excinfo:
        is_in_force(NOT_ALLOWED, AdoptedOn(date(2027, 5, 1)), as_of)
    assert excinfo.value.adoption_date == date(2027, 5, 1)
    assert excinfo.value.default_start == START


def test_invalid_adoption_raises_for_a_retroactive_instrument_too():
    with pytest.raises(InvalidAdoptionDate):
        is_in_force(RETRO_NOT_ALLOWED, AdoptedOn(date(2026, 9, 1)), date(2030, 1, 1))


# --- Group K: unknown status before the default start needs an answer --------

# D12 (2026-12-29): the undetermined window is min(issued_on, default_start) <=
# as_of < default_start. Earlier dates are certainly False; see
# test_is_in_force_unknown_lower_bound.py for the full coverage.

@pytest.mark.parametrize(
    "terms, as_of",
    [
        (ALLOWED, date(2027, 6, 30)),
        (ALLOWED, date(2027, 1, 1)),
        (ALLOWED, date(2026, 11, 27)),
    ],
    ids=["day_before_default", "months_before_default", "on_issuance"],
)
def test_unknown_status_inside_the_undetermined_window_requires_a_status(terms, as_of):
    with pytest.raises(AdoptionStatusRequired) as excinfo:
        is_in_force(terms, AdoptionUnknown(), as_of)
    assert excinfo.value.terms is terms


@pytest.mark.parametrize(
    "terms, as_of",
    [
        (ALLOWED, date(2026, 1, 1)),
        (ALLOWED, date(2026, 11, 26)),
        (RETRO_ALLOWED, date(2026, 9, 30)),
    ],
    ids=["before_issuance", "day_before_issuance", "retroactive_day_before_default"],
)
def test_unknown_status_before_the_earliest_possible_start_is_false(terms, as_of):
    assert is_in_force(terms, AdoptionUnknown(), as_of) is False


# --- Group M: wrong kinds of input ------------------------------------------

@pytest.mark.parametrize(
    "bad_as_of",
    [None, "2027-07-01", 20270701, datetime(2027, 7, 1, 9, 30)],
    ids=["none", "string", "int", "datetime"],
)
def test_rejects_an_as_of_that_is_not_a_plain_date(bad_as_of):
    with pytest.raises(TypeError, match="as_of"):
        is_in_force(ALLOWED, NotAdopted(), bad_as_of)


def test_accepts_a_subclass_of_date_for_as_of():
    class MyDate(date):
        pass

    assert is_in_force(ALLOWED, NotAdopted(), MyDate(2027, 7, 1)) is True


@pytest.mark.parametrize("bad_terms", [None, "terms"], ids=["none", "string"])
def test_rejects_terms_that_are_not_instrument_terms(bad_terms):
    with pytest.raises(TypeError):
        is_in_force(bad_terms, NotAdopted(), date(2027, 7, 1))


@pytest.mark.parametrize("bad_adoption", [None, NotAdopted], ids=["none", "class_not_instance"])
def test_rejects_an_adoption_that_is_not_an_adoption_state(bad_adoption):
    with pytest.raises(TypeError):
        is_in_force(ALLOWED, bad_adoption, date(2027, 7, 1))


# --- Group N: consistency rules across many dates ----------------------------

def _every_ten_days(first, last):
    day = first
    while day <= last:
        yield day
        day += timedelta(days=10)


SWEEP = list(_every_ten_days(date(2026, 8, 1), date(2027, 12, 31)))

# Combinations whose effective_date is defined, so is_in_force must agree with it.
DEFINED_COMBOS = [
    pytest.param(ALLOWED, NotAdopted(), id="allowed-not_adopted"),
    pytest.param(NOT_ALLOWED, NotAdopted(), id="not_allowed-not_adopted"),
    pytest.param(ALLOWED, AdoptedOn(date(2027, 5, 1)), id="allowed-between"),
    pytest.param(ALLOWED, AdoptedOn(date(2026, 10, 15)), id="allowed-pre_issuance"),
    pytest.param(ALLOWED, AdoptedOn(date(2027, 9, 1)), id="allowed-after_default"),
    pytest.param(NOT_ALLOWED, AdoptedOn(date(2027, 9, 1)), id="not_allowed-after_default"),
    pytest.param(NOT_ALLOWED, AdoptionUnknown(), id="not_allowed-unknown"),
    pytest.param(RETRO_ALLOWED, NotAdopted(), id="retro-not_adopted"),
    pytest.param(RETRO_ALLOWED, AdoptedOn(date(2026, 9, 1)), id="retro-early_adopter"),
    pytest.param(RETRO_NOT_ALLOWED, AdoptionUnknown(), id="retro-not_allowed-unknown"),
]


@pytest.mark.parametrize("terms, adoption", DEFINED_COMBOS)
def test_matches_effective_date_on_every_swept_day(terms, adoption):
    start = effective_date(terms, adoption)
    for day in SWEEP:
        assert is_in_force(terms, adoption, day) is (day >= start), day


@pytest.mark.parametrize("terms, adoption", DEFINED_COMBOS)
def test_once_in_force_it_stays_in_force(terms, adoption):
    was_in_force = False
    for day in SWEEP:
        now_in_force = is_in_force(terms, adoption, day)
        assert not (was_in_force and not now_in_force), day
        was_in_force = now_in_force


@pytest.mark.parametrize("terms", [ALLOWED, RETRO_ALLOWED], ids=["normal", "retroactive"])
def test_unknown_with_early_adoption_has_three_regions(terms):
    earliest = min(terms.issued_on, terms.default_start)
    for day in SWEEP:
        if day < earliest:
            assert is_in_force(terms, AdoptionUnknown(), day) is False, day
        elif day < terms.default_start:
            with pytest.raises(AdoptionStatusRequired):
                is_in_force(terms, AdoptionUnknown(), day)
        else:
            assert is_in_force(terms, AdoptionUnknown(), day) is True, day


def test_invalid_adoption_raises_on_every_swept_day():
    for day in SWEEP:
        with pytest.raises(InvalidAdoptionDate):
            is_in_force(NOT_ALLOWED, AdoptedOn(date(2027, 5, 1)), day)
