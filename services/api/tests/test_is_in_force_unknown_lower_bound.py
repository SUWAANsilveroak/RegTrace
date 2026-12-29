from datetime import date, datetime, timedelta

import pytest

from regtrace.temporal import (
    AdoptedOn,
    AdoptionStatusRequired,
    AdoptionUnknown,
    InstrumentTerms,
    NotAdopted,
    effective_date,
    is_in_force,
)

# D12: when adoption is unknown and early adoption is allowed, the instrument
# cannot have become effective before L = min(issued_on, default_start), because
# effective_date >= min(default_start, issued_on) for every adoption state.
#   as_of <  L              -> False (certain)
#   L <= as_of < default    -> AdoptionStatusRequired (still undetermined)
#   as_of >= default_start  -> True (certain)

ISSUED = date(2026, 11, 27)
START = date(2027, 7, 1)
NORMAL = InstrumentTerms(ISSUED, START, True)  # L = issued_on

# Retroactive: default_start before issued_on, so L = default_start and the
# "undetermined" window is empty.
RETRO_START = date(2026, 10, 1)
RETRO = InstrumentTerms(ISSUED, RETRO_START, True)

# Issued and starting on the same day: L == default_start, empty window.
SAME_DAY = InstrumentTerms(date(2027, 1, 15), date(2027, 1, 15), True)


def lower_bound(terms):
    return min(terms.issued_on, terms.default_start)


def case(case_id, terms, as_of, expected):
    return pytest.param(terms, as_of, expected, id=case_id)


# expected: True / False, or None meaning AdoptionStatusRequired.
CASES = [
    # normal instrument: L = 2026-11-27, default = 2027-07-01
    case("normal-years_before", NORMAL, date(2020, 1, 1), False),
    case("normal-before_issuance", NORMAL, date(2026, 1, 1), False),
    case("normal-day_before_issuance", NORMAL, date(2026, 11, 26), False),
    case("normal-on_issuance", NORMAL, date(2026, 11, 27), None),
    case("normal-day_after_issuance", NORMAL, date(2026, 11, 28), None),
    case("normal-months_before_default", NORMAL, date(2027, 1, 1), None),
    case("normal-day_before_default", NORMAL, date(2027, 6, 30), None),
    case("normal-on_default", NORMAL, date(2027, 7, 1), True),
    case("normal-day_after_default", NORMAL, date(2027, 7, 2), True),
    case("normal-far_after", NORMAL, date(2035, 1, 1), True),
    # retroactive: L = default_start = 2026-10-01, no undetermined window
    case("retro-years_before", RETRO, date(2020, 1, 1), False),
    case("retro-day_before_default", RETRO, date(2026, 9, 30), False),
    case("retro-on_default", RETRO, date(2026, 10, 1), True),
    case("retro-between_default_and_issuance", RETRO, date(2026, 10, 15), True),
    case("retro-on_issuance", RETRO, date(2026, 11, 27), True),
    case("retro-after_issuance", RETRO, date(2027, 1, 1), True),
    # same-day: L == default_start
    case("same_day-day_before", SAME_DAY, date(2027, 1, 14), False),
    case("same_day-on_day", SAME_DAY, date(2027, 1, 15), True),
    case("same_day-day_after", SAME_DAY, date(2027, 1, 16), True),
]


@pytest.mark.parametrize("terms, as_of, expected", CASES)
def test_unknown_adoption_with_early_adoption_allowed(terms, as_of, expected):
    if expected is None:
        with pytest.raises(AdoptionStatusRequired) as excinfo:
            is_in_force(terms, AdoptionUnknown(), as_of)
        assert excinfo.value.terms is terms
    else:
        # "is": the result must be a real bool.
        assert is_in_force(terms, AdoptionUnknown(), as_of) is expected


# --- Unchanged behaviour: early adoption NOT allowed -------------------------

NOT_ALLOWED = InstrumentTerms(ISSUED, START, False)


@pytest.mark.parametrize(
    "as_of, expected",
    [
        (date(2020, 1, 1), False),
        (date(2026, 11, 27), False),
        (date(2027, 6, 30), False),
        (date(2027, 7, 1), True),
        (date(2027, 7, 2), True),
    ],
    ids=["years_before", "on_issuance", "day_before_default", "on_default", "day_after"],
)
def test_unknown_with_early_adoption_not_allowed_is_unchanged(as_of, expected):
    assert is_in_force(NOT_ALLOWED, AdoptionUnknown(), as_of) is expected


# --- Other adoption states are unaffected by the new rule --------------------

@pytest.mark.parametrize(
    "adoption, as_of, expected",
    [
        (NotAdopted(), date(2020, 1, 1), False),
        (NotAdopted(), date(2027, 6, 30), False),
        (NotAdopted(), date(2027, 7, 1), True),
        (AdoptedOn(date(2027, 5, 1)), date(2027, 4, 30), False),
        (AdoptedOn(date(2027, 5, 1)), date(2027, 5, 1), True),
        (AdoptedOn(date(2026, 10, 15)), date(2026, 11, 26), False),
        (AdoptedOn(date(2026, 10, 15)), date(2026, 11, 27), True),
    ],
    ids=[
        "not_adopted-years_before",
        "not_adopted-day_before_default",
        "not_adopted-on_default",
        "adopted-day_before",
        "adopted-on_adoption",
        "pre_issuance_adoption-day_before_issuance",
        "pre_issuance_adoption-on_issuance",
    ],
)
def test_other_adoption_states_are_unchanged(adoption, as_of, expected):
    assert is_in_force(NORMAL, adoption, as_of) is expected


# --- Input validation still happens first ------------------------------------

@pytest.mark.parametrize(
    "bad_as_of",
    [None, "2020-01-01", 20200101, datetime(2020, 1, 1, 9, 0)],
    ids=["none", "string", "int", "datetime"],
)
def test_bad_as_of_is_still_rejected_in_the_new_false_region(bad_as_of):
    with pytest.raises(TypeError, match="as_of"):
        is_in_force(NORMAL, AdoptionUnknown(), bad_as_of)


def test_a_date_subclass_is_accepted_in_the_new_false_region():
    class MyDate(date):
        pass

    assert is_in_force(NORMAL, AdoptionUnknown(), MyDate(2020, 1, 1)) is False


@pytest.mark.parametrize("bad_terms", [None, "terms"], ids=["none", "string"])
def test_bad_terms_are_still_rejected(bad_terms):
    with pytest.raises(TypeError):
        is_in_force(bad_terms, AdoptionUnknown(), date(2020, 1, 1))


# --- Properties --------------------------------------------------------------

def _every_five_days(first, last):
    day = first
    while day <= last:
        yield day
        day += timedelta(days=5)


SWEEP = list(_every_five_days(date(2026, 6, 1), date(2027, 9, 30)))
ALL_TERMS = [
    pytest.param(NORMAL, id="normal"),
    pytest.param(RETRO, id="retro"),
    pytest.param(SAME_DAY, id="same_day"),
]


@pytest.mark.parametrize("terms", ALL_TERMS)
def test_three_regions_on_every_swept_day(terms):
    low, start = lower_bound(terms), terms.default_start
    for day in SWEEP:
        if day < low:
            assert is_in_force(terms, AdoptionUnknown(), day) is False, day
        elif day < start:
            with pytest.raises(AdoptionStatusRequired):
                is_in_force(terms, AdoptionUnknown(), day)
        else:
            assert is_in_force(terms, AdoptionUnknown(), day) is True, day


@pytest.mark.parametrize("terms", ALL_TERMS)
def test_false_is_certain_for_every_possible_adoption(terms):
    # Why the rule is safe: before L, no adoption state of any date can put the
    # instrument in force. Every known state must therefore also say False.
    low = lower_bound(terms)
    adoptions = [NotAdopted()] + [
        AdoptedOn(day) for day in _every_five_days(date(2026, 1, 1), date(2027, 12, 31))
    ]
    for day in SWEEP:
        if day >= low:
            continue
        for adoption in adoptions:
            assert is_in_force(terms, adoption, day) is False, (day, adoption)


@pytest.mark.parametrize("terms", ALL_TERMS)
def test_lower_bound_never_exceeds_any_effective_date(terms):
    low = lower_bound(terms)
    for adoption in [NotAdopted()] + [
        AdoptedOn(day) for day in _every_five_days(date(2026, 1, 1), date(2027, 12, 31))
    ]:
        assert effective_date(terms, adoption) >= low, adoption


@pytest.mark.parametrize("terms", ALL_TERMS)
def test_once_true_stays_true_and_false_never_follows_an_error(terms):
    seen_true = False
    seen_error = False
    for day in SWEEP:
        try:
            answer = is_in_force(terms, AdoptionUnknown(), day)
        except AdoptionStatusRequired:
            assert not seen_true, day
            seen_error = True
            continue
        if answer:
            seen_true = True
        else:
            assert not seen_error and not seen_true, day
