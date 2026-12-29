import copy
import dataclasses
import pickle
from datetime import date

import pytest

from regtrace.clauses import ClauseVersion, InconsistentClauseHistory, Instrument
from regtrace.temporal import InstrumentTerms

# All instrument ids, dates and texts here are illustrative test data, not
# regulatory facts.
ORIG = Instrument("ORIG", InstrumentTerms(date(2025, 1, 1), date(2025, 4, 1), False))
I311 = Instrument("RBI/2026-27/311", InstrumentTerms(date(2026, 11, 27), date(2027, 7, 1), True))


# --- Valid construction -------------------------------------------------------

def test_an_open_version_has_no_withdrawing_instrument():
    version = ClauseVersion("MD/68", "text", ORIG)
    assert version.clause_id == "MD/68"
    assert version.text == "text"
    assert version.introduced_by is ORIG
    assert version.withdrawn_by is None


def test_a_withdrawn_version_keeps_both_instruments():
    version = ClauseVersion("MD/68", "text", ORIG, I311)
    assert version.introduced_by is ORIG
    assert version.withdrawn_by is I311


def test_withdrawn_by_can_be_given_by_keyword():
    assert ClauseVersion("MD/68", "text", ORIG, withdrawn_by=I311).withdrawn_by is I311


def test_a_withdrawer_issued_on_the_same_day_is_accepted():
    same_day = Instrument("SAME", InstrumentTerms(ORIG.terms.issued_on, date(2026, 1, 1), True))
    assert ClauseVersion("MD/68", "text", ORIG, same_day).withdrawn_by is same_day


def test_the_withdrawer_may_start_before_the_introducer_for_a_bank():
    # Whether it does depends on the bank, so construction must not forbid it.
    early_start = Instrument("EARLY", InstrumentTerms(date(2025, 2, 1), date(2025, 3, 1), False))
    assert ClauseVersion("MD/68", "text", ORIG, early_start).withdrawn_by is early_start


# --- Invalid clause_id and text ----------------------------------------------

@pytest.mark.parametrize("bad", [None, 68, b"MD/68"], ids=["none", "int", "bytes"])
def test_rejects_a_clause_id_that_is_not_a_string(bad):
    with pytest.raises(TypeError, match="clause_id"):
        ClauseVersion(bad, "text", ORIG)


@pytest.mark.parametrize("bad", ["", "  ", "\n"], ids=["empty", "spaces", "newline"])
def test_rejects_an_empty_clause_id(bad):
    with pytest.raises(ValueError, match="clause_id"):
        ClauseVersion(bad, "text", ORIG)


@pytest.mark.parametrize("bad", [None, 68, b"text"], ids=["none", "int", "bytes"])
def test_rejects_text_that_is_not_a_string(bad):
    with pytest.raises(TypeError, match="text"):
        ClauseVersion("MD/68", bad, ORIG)


@pytest.mark.parametrize("bad", ["", "  ", "\n\t"], ids=["empty", "spaces", "whitespace"])
def test_rejects_empty_text(bad):
    with pytest.raises(ValueError, match="text"):
        ClauseVersion("MD/68", bad, ORIG)


# --- Invalid instruments ------------------------------------------------------

@pytest.mark.parametrize(
    "bad",
    [None, "ORIG", ORIG.terms],
    ids=["none", "string", "instrument_terms"],
)
def test_rejects_an_introducer_that_is_not_an_instrument(bad):
    with pytest.raises(TypeError, match="introduced_by"):
        ClauseVersion("MD/68", "text", bad)


@pytest.mark.parametrize("bad", ["I311", I311.terms, 0], ids=["string", "instrument_terms", "zero"])
def test_rejects_a_withdrawer_that_is_neither_an_instrument_nor_none(bad):
    with pytest.raises(TypeError, match="withdrawn_by"):
        ClauseVersion("MD/68", "text", ORIG, bad)


# --- Contradictory instruments ------------------------------------------------

def test_rejects_a_version_withdrawn_by_the_instrument_that_introduced_it():
    with pytest.raises(InconsistentClauseHistory) as excinfo:
        ClauseVersion("MD/68", "text", I311, I311)
    assert excinfo.value.clause_id == "MD/68"
    assert excinfo.value.reason


def test_the_same_instrument_id_with_different_terms_is_still_the_same_instrument():
    other_terms = Instrument(ORIG.instrument_id, I311.terms)
    with pytest.raises(InconsistentClauseHistory):
        ClauseVersion("MD/68", "text", ORIG, other_terms)


def test_rejects_a_withdrawer_issued_before_the_introducer():
    older = Instrument("OLDER", InstrumentTerms(date(2024, 12, 31), date(2025, 6, 1), True))
    with pytest.raises(InconsistentClauseHistory) as excinfo:
        ClauseVersion("MD/68", "text", ORIG, older)
    assert excinfo.value.clause_id == "MD/68"


# --- Immutability, equality ---------------------------------------------------

def test_is_immutable():
    version = ClauseVersion("MD/68", "text", ORIG)
    for name, value in [("clause_id", "x"), ("text", "x"), ("introduced_by", I311), ("withdrawn_by", I311)]:
        with pytest.raises(dataclasses.FrozenInstanceError):
            setattr(version, name, value)


def test_equal_versions_are_equal_and_hash_the_same():
    a = ClauseVersion("MD/68", "text", ORIG, I311)
    b = ClauseVersion("MD/68", "text", ORIG, I311)
    assert a == b
    assert hash(a) == hash(b)
    assert len({a, b}) == 1


@pytest.mark.parametrize(
    "other",
    [
        ClauseVersion("MD/69", "text", ORIG, I311),
        ClauseVersion("MD/68", "other text", ORIG, I311),
        ClauseVersion("MD/68", "text", ORIG),
    ],
    ids=["clause_id", "text", "withdrawn_by"],
)
def test_versions_that_differ_in_any_field_are_not_equal(other):
    assert ClauseVersion("MD/68", "text", ORIG, I311) != other


# --- InconsistentClauseHistory ------------------------------------------------

def test_inconsistent_clause_history_is_a_value_error_with_structured_fields():
    error = InconsistentClauseHistory("MD/68", "two versions apply")
    assert isinstance(error, ValueError)
    assert error.clause_id == "MD/68"
    assert error.reason == "two versions apply"


def test_inconsistent_clause_history_message_names_the_clause_and_the_reason():
    message = str(InconsistentClauseHistory("MD/68", "two versions apply"))
    assert "MD/68" in message
    assert "two versions apply" in message


def test_inconsistent_clause_history_survives_pickle_and_copy():
    error = InconsistentClauseHistory("MD/68", "two versions apply")
    for clone in (pickle.loads(pickle.dumps(error)), copy.copy(error), copy.deepcopy(error)):
        assert type(clone) is InconsistentClauseHistory
        assert clone.clause_id == "MD/68"
        assert clone.reason == "two versions apply"
        assert str(clone) == str(error)
