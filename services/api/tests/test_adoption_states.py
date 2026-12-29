from dataclasses import FrozenInstanceError
from datetime import date, datetime

import pytest

from regtrace.temporal import AdoptedOn, AdoptionUnknown, NotAdopted


@pytest.mark.parametrize(
    "bad_value",
    [datetime(2027, 5, 1, 9, 30), "2027-05-01", 20270501, None],
    ids=["datetime", "string", "int", "none"],
)
def test_adopted_on_rejects_anything_but_a_plain_date(bad_value):
    with pytest.raises(TypeError):
        AdoptedOn(bad_value)


def test_adopted_on_keeps_a_plain_date():
    assert AdoptedOn(date(2027, 5, 1)).implemented_on == date(2027, 5, 1)


def test_adopted_on_accepts_a_subclass_of_date():
    # Decision: valid subclasses of date are accepted; only datetime is rejected.
    class MyDate(date):
        pass

    assert AdoptedOn(MyDate(2027, 5, 1)).implemented_on == date(2027, 5, 1)


def test_adopted_on_is_immutable():
    adoption = AdoptedOn(date(2027, 5, 1))
    with pytest.raises(FrozenInstanceError):
        adoption.implemented_on = date(2028, 1, 1)


def test_same_state_with_same_data_is_equal():
    assert NotAdopted() == NotAdopted()
    assert AdoptionUnknown() == AdoptionUnknown()
    assert AdoptedOn(date(2027, 5, 1)) == AdoptedOn(date(2027, 5, 1))


def test_adopted_on_with_different_dates_is_not_equal():
    assert AdoptedOn(date(2027, 5, 1)) != AdoptedOn(date(2027, 5, 2))


def test_different_states_are_never_equal():
    states = [NotAdopted(), AdoptedOn(date(2027, 5, 1)), AdoptionUnknown()]
    for i, left in enumerate(states):
        for right in states[i + 1:]:
            assert left != right
