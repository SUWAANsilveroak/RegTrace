import copy
import pickle
from datetime import date

import pytest

from regtrace.temporal import (
    AdoptionStatusRequired,
    InstrumentTerms,
    InvalidAdoptionDate,
)

TERMS = InstrumentTerms(date(2026, 11, 27), date(2027, 7, 1), True)


def make_invalid():
    return InvalidAdoptionDate(
        date(2027, 5, 1),
        date(2027, 7, 1),
        "Early adoption is not permitted for this instrument",
    )


# --- InvalidAdoptionDate -------------------------------------------------

def test_invalid_adoption_date_is_a_value_error():
    assert isinstance(make_invalid(), ValueError)


def test_invalid_adoption_date_carries_structured_fields():
    error = make_invalid()
    assert error.adoption_date == date(2027, 5, 1)
    assert error.default_start == date(2027, 7, 1)
    assert error.reason == "Early adoption is not permitted for this instrument"


def test_invalid_adoption_date_message_states_reason_and_both_dates():
    message = str(make_invalid())
    assert "Early adoption is not permitted for this instrument" in message
    assert "2027-05-01" in message
    assert "2027-07-01" in message


@pytest.mark.parametrize(
    "clone_it",
    [lambda error: pickle.loads(pickle.dumps(error)), copy.copy],
    ids=["pickle", "copy"],
)
def test_invalid_adoption_date_survives_pickle_and_copy(clone_it):
    clone = clone_it(make_invalid())
    assert clone.adoption_date == date(2027, 5, 1)
    assert clone.default_start == date(2027, 7, 1)
    assert str(clone) == str(make_invalid())


# --- AdoptionStatusRequired ----------------------------------------------

def test_adoption_status_required_is_not_a_value_error():
    error = AdoptionStatusRequired(TERMS)
    assert isinstance(error, Exception)
    assert not isinstance(error, ValueError)


def test_adoption_status_required_carries_the_terms():
    assert AdoptionStatusRequired(TERMS).terms is TERMS


def test_adoption_status_required_message_mentions_the_dates():
    message = str(AdoptionStatusRequired(TERMS))
    assert "2026-11-27" in message
    assert "2027-07-01" in message


def test_adoption_status_required_survives_pickle():
    clone = pickle.loads(pickle.dumps(AdoptionStatusRequired(TERMS)))
    assert clone.terms == TERMS


def test_value_error_handler_does_not_swallow_missing_status():
    with pytest.raises(AdoptionStatusRequired):
        try:
            raise AdoptionStatusRequired(TERMS)
        except ValueError:
            pytest.fail("a ValueError handler must not catch AdoptionStatusRequired")
