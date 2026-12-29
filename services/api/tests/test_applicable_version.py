import itertools
from datetime import date, datetime, timedelta
from types import MappingProxyType

import pytest

from regtrace.clauses import (
    ClauseVersion,
    InconsistentClauseHistory,
    Instrument,
    applicable_version,
    validity,
)
from regtrace.temporal import (
    AdoptedOn,
    AdoptionStatusRequired,
    AdoptionUnknown,
    InstrumentTerms,
    InvalidAdoptionDate,
    NotAdopted,
)

# All instrument ids, dates and clause texts are illustrative test data, not
# regulatory facts. Validity is per bank and half-open: [start, end).


def instrument(instrument_id, issued, start, early):
    return Instrument(instrument_id, InstrumentTerms(issued, start, early))


# ORIG: already applying; early adoption not allowed, so its status never matters.
ORIG = instrument("ORIG", date(2025, 1, 1), date(2025, 4, 1), False)
# 311: issued 2026-11-27, applies from 2027-07-01, banks may adopt earlier.
I311 = instrument("RBI/2026-27/311", date(2026, 11, 27), date(2027, 7, 1), True)

V68_1 = ClauseVersion("MD/68", "v1", ORIG, I311)  # substituted by 311
V68_2 = ClauseVersion("MD/68", "v2", I311)
HISTORY_68 = [V68_1, V68_2]

LABELS = {"v1": V68_1, "v2": V68_2, None: None}


def check(history, adoptions, as_of, expected):
    if isinstance(expected, type) and issubclass(expected, Exception):
        with pytest.raises(expected):
            applicable_version(history, as_of, adoptions)
    else:
        assert applicable_version(history, as_of, adoptions) is LABELS[expected]


NOT_ADOPTED = {I311.instrument_id: NotAdopted()}
EARLY = {I311.instrument_id: AdoptedOn(date(2027, 3, 15))}
LATE = {I311.instrument_id: AdoptedOn(date(2027, 9, 1))}
PRE_ISSUANCE = {I311.instrument_id: AdoptedOn(date(2026, 10, 15))}
MISSING = {}
EXPLICIT_UNKNOWN = {I311.instrument_id: AdoptionUnknown()}
R = AdoptionStatusRequired

# --- Substitution: one clause, replaced by 311 --------------------------------

SUBSTITUTION_CASES = [
    # Not adopted: v1 from ORIG's start, v2 from 311's default start.
    pytest.param(NOT_ADOPTED, date(2020, 1, 1), None, id="not_adopted-long_before"),
    pytest.param(NOT_ADOPTED, date(2025, 3, 31), None, id="not_adopted-day_before_v1"),
    pytest.param(NOT_ADOPTED, date(2025, 4, 1), "v1", id="not_adopted-on_v1_start"),
    pytest.param(NOT_ADOPTED, date(2027, 6, 30), "v1", id="not_adopted-last_day_of_v1"),
    pytest.param(NOT_ADOPTED, date(2027, 7, 1), "v2", id="not_adopted-end_day_is_the_successors"),
    pytest.param(NOT_ADOPTED, date(2027, 7, 2), "v2", id="not_adopted-day_after"),
    pytest.param(NOT_ADOPTED, date(2035, 1, 1), "v2", id="not_adopted-far_future"),
    # Early adopter: the switch moves to the adoption date.
    pytest.param(EARLY, date(2027, 3, 14), "v1", id="early-day_before_adoption"),
    pytest.param(EARLY, date(2027, 3, 15), "v2", id="early-on_adoption"),
    pytest.param(EARLY, date(2027, 7, 1), "v2", id="early-on_default"),
    # Late adopter: default_start wins.
    pytest.param(LATE, date(2027, 6, 30), "v1", id="late-day_before_default"),
    pytest.param(LATE, date(2027, 7, 1), "v2", id="late-on_default"),
    pytest.param(LATE, date(2027, 9, 1), "v2", id="late-on_adoption"),
    # Adoption before issuance is clamped to issued_on (agreed assumption).
    pytest.param(PRE_ISSUANCE, date(2026, 10, 15), "v1", id="pre_issuance-on_adoption_date"),
    pytest.param(PRE_ISSUANCE, date(2026, 11, 26), "v1", id="pre_issuance-day_before_issuance"),
    pytest.param(PRE_ISSUANCE, date(2026, 11, 27), "v2", id="pre_issuance-on_issuance"),
    # Unknown status: answerable before the possible start (D12) and from default.
    pytest.param(MISSING, date(2025, 3, 31), None, id="unknown-before_v1"),
    pytest.param(MISSING, date(2025, 6, 1), "v1", id="unknown-long_before_311_exists"),
    pytest.param(MISSING, date(2026, 11, 26), "v1", id="unknown-day_before_issuance"),
    pytest.param(MISSING, date(2026, 11, 27), R, id="unknown-on_issuance_needs_status"),
    pytest.param(MISSING, date(2027, 3, 1), R, id="unknown-months_before_default"),
    pytest.param(MISSING, date(2027, 6, 30), R, id="unknown-day_before_default"),
    pytest.param(MISSING, date(2027, 7, 1), "v2", id="unknown-on_default"),
    pytest.param(MISSING, date(2030, 1, 1), "v2", id="unknown-far_after"),
]


@pytest.mark.parametrize("adoptions, as_of, expected", SUBSTITUTION_CASES)
def test_substitution(adoptions, as_of, expected):
    check(HISTORY_68, adoptions, as_of, expected)


@pytest.mark.parametrize("as_of", [
    date(2025, 3, 31), date(2025, 6, 1), date(2026, 11, 26), date(2026, 11, 27),
    date(2027, 3, 1), date(2027, 6, 30), date(2027, 7, 1), date(2030, 1, 1),
])
def test_an_explicit_unknown_equals_a_missing_entry(as_of):
    def outcome(adoptions):
        try:
            return applicable_version(HISTORY_68, as_of, adoptions)
        except AdoptionStatusRequired as exc:
            return ("needs status", exc.terms)

    assert outcome(EXPLICIT_UNKNOWN) == outcome(MISSING)


def test_the_status_required_error_names_the_instrument_that_needs_a_status():
    with pytest.raises(AdoptionStatusRequired) as excinfo:
        applicable_version(HISTORY_68, date(2027, 3, 1), MISSING)
    assert excinfo.value.terms is I311.terms


def test_returns_the_very_object_that_was_passed_in():
    assert applicable_version(HISTORY_68, date(2027, 7, 1), NOT_ADOPTED) is V68_2


# --- Insertion: a clause that only starts existing ----------------------------

INSERTED = ClauseVersion("MD/5(2)", "definition", I311)


@pytest.mark.parametrize(
    "adoptions, as_of, expected",
    [
        (NOT_ADOPTED, date(2027, 6, 30), None),
        (NOT_ADOPTED, date(2027, 7, 1), INSERTED),
        (EARLY, date(2027, 3, 14), None),
        (EARLY, date(2027, 3, 15), INSERTED),
        (MISSING, date(2025, 1, 1), None),
        (MISSING, date(2026, 11, 26), None),
        (MISSING, date(2027, 7, 1), INSERTED),
    ],
    ids=["na-before", "na-on_default", "early-before", "early-on", "unknown-long_before", "unknown-day_before_issuance", "unknown-on_default"],
)
def test_an_inserted_clause_does_not_exist_before_its_instrument(adoptions, as_of, expected):
    assert applicable_version([INSERTED], as_of, adoptions) is expected


def test_an_inserted_clause_with_unknown_status_in_the_window_needs_a_status():
    with pytest.raises(AdoptionStatusRequired):
        applicable_version([INSERTED], date(2027, 3, 1), MISSING)


# --- Omission: a version that ends with no successor -------------------------

X = instrument("X", date(2027, 1, 10), date(2027, 4, 1), False)
OMITTED = ClauseVersion("MD/9", "text", ORIG, X)


@pytest.mark.parametrize(
    "as_of, expected",
    [
        (date(2024, 12, 31), None),
        (date(2025, 3, 31), None),
        (date(2025, 4, 1), OMITTED),
        (date(2027, 3, 31), OMITTED),
        (date(2027, 4, 1), None),
        (date(2040, 1, 1), None),
    ],
    ids=["long_before", "day_before_start", "on_start", "last_day", "on_end_day", "far_after"],
)
def test_an_omitted_clause_stops_applying_on_the_omitting_instruments_start(as_of, expected):
    assert applicable_version([OMITTED], as_of, MISSING) is expected


# --- Gap: omitted, then re-inserted later ------------------------------------

D = instrument("D", date(2028, 1, 1), date(2028, 6, 1), False)
REINSERTED = ClauseVersion("MD/9", "new text", D)


@pytest.mark.parametrize(
    "as_of, expected",
    [
        (date(2027, 3, 31), OMITTED),
        (date(2027, 4, 1), None),
        (date(2027, 12, 31), None),
        (date(2028, 5, 31), None),
        (date(2028, 6, 1), REINSERTED),
        (date(2030, 1, 1), REINSERTED),
    ],
    ids=["before_gap", "gap_first_day", "gap_middle", "gap_last_day", "gap_ends", "after"],
)
def test_a_gap_between_versions_has_no_applicable_version(as_of, expected):
    assert applicable_version([OMITTED, REINSERTED], as_of, MISSING) is expected


# --- Chain: three versions, contiguous ---------------------------------------

B = instrument("B", date(2025, 10, 1), date(2026, 1, 1), False)
C = instrument("C", date(2026, 10, 1), date(2027, 1, 1), False)
CHAIN = [
    ClauseVersion("MD/7", "v1", ORIG, B),
    ClauseVersion("MD/7", "v2", B, C),
    ClauseVersion("MD/7", "v3", C),
]


@pytest.mark.parametrize(
    "as_of, index",
    [
        (date(2025, 3, 31), None),
        (date(2025, 4, 1), 0),
        (date(2025, 12, 31), 0),
        (date(2026, 1, 1), 1),
        (date(2026, 12, 31), 1),
        (date(2027, 1, 1), 2),
        (date(2040, 1, 1), 2),
    ],
    ids=["before", "v1_first", "v1_last", "v2_first", "v2_last", "v3_first", "far"],
)
def test_chain_boundaries(as_of, index):
    expected = None if index is None else CHAIN[index]
    assert applicable_version(CHAIN, as_of, {}) is expected


# Chain whose amendments allow early adoption. Each combination gives the two
# switch dates (v1->v2, v2->v3) worked out by hand.
B2 = instrument("B2", date(2025, 10, 1), date(2026, 1, 1), True)
C2 = instrument("C2", date(2026, 10, 1), date(2027, 1, 1), True)
CHAIN2 = [
    ClauseVersion("MD/7", "v1", ORIG, B2),
    ClauseVersion("MD/7", "v2", B2, C2),
    ClauseVersion("MD/7", "v3", C2),
]
CHAIN2_COMBOS = [
    pytest.param({"B2": NotAdopted(), "C2": NotAdopted()}, date(2026, 1, 1), date(2027, 1, 1), id="neither_early"),
    pytest.param({"B2": AdoptedOn(date(2025, 11, 1)), "C2": NotAdopted()}, date(2025, 11, 1), date(2027, 1, 1), id="first_early"),
    pytest.param({"B2": AdoptedOn(date(2025, 11, 1)), "C2": AdoptedOn(date(2026, 11, 1))}, date(2025, 11, 1), date(2026, 11, 1), id="both_early"),
    pytest.param({"B2": NotAdopted(), "C2": AdoptedOn(date(2026, 12, 15))}, date(2026, 1, 1), date(2026, 12, 15), id="second_early"),
]


def _days(first, last):
    day = first
    while day <= last:
        yield day
        day += timedelta(days=1)


@pytest.mark.parametrize("adoptions, first_switch, second_switch", CHAIN2_COMBOS)
def test_exactly_one_version_applies_every_day_once_the_clause_exists(adoptions, first_switch, second_switch):
    for day in _days(date(2025, 1, 1), date(2027, 3, 1)):
        if day < date(2025, 4, 1):
            expected = None
        elif day < first_switch:
            expected = CHAIN2[0]
        elif day < second_switch:
            expected = CHAIN2[1]
        else:
            expected = CHAIN2[2]
        assert applicable_version(CHAIN2, day, adoptions) is expected, day


@pytest.mark.parametrize("adoptions, first_switch, second_switch", CHAIN2_COMBOS)
def test_the_answer_always_agrees_with_the_derived_interval(adoptions, first_switch, second_switch):
    for day in _days(date(2025, 1, 1), date(2027, 3, 1)):
        result = applicable_version(CHAIN2, day, adoptions)
        for version in CHAIN2:
            assert validity(version, adoptions).contains(day) is (result is version), (day, version.text)


@pytest.mark.parametrize("adoptions, first_switch, second_switch", CHAIN2_COMBOS)
def test_an_unknown_status_never_contradicts_a_known_one(adoptions, first_switch, second_switch):
    # Whenever the answer is given without knowing the bank's status, it must
    # equal the answer for every possible status. Otherwise it was a guess.
    possible = [adoptions] + [
        {"B2": b, "C2": c}
        for b in (NotAdopted(), AdoptedOn(date(2025, 10, 1)), AdoptedOn(date(2025, 12, 1)))
        for c in (NotAdopted(), AdoptedOn(date(2026, 10, 1)), AdoptedOn(date(2026, 12, 1)))
    ]
    for day in _days(date(2025, 1, 1), date(2027, 3, 1)):
        try:
            answer = applicable_version(CHAIN2, day, {})
        except AdoptionStatusRequired:
            continue
        for known in possible:
            assert applicable_version(CHAIN2, day, known) is answer, (day, known)


# --- Retroactive amendment ---------------------------------------------------

RETRO = instrument("RETRO", date(2026, 11, 27), date(2026, 10, 1), True)
RETRO_V1 = ClauseVersion("MD/68", "v1", ORIG, RETRO)
RETRO_V2 = ClauseVersion("MD/68", "v2", RETRO)


@pytest.mark.parametrize(
    "adoptions, as_of, expected",
    [
        ({"RETRO": NotAdopted()}, date(2026, 9, 30), RETRO_V1),
        ({"RETRO": NotAdopted()}, date(2026, 10, 1), RETRO_V2),
        ({"RETRO": NotAdopted()}, date(2026, 10, 15), RETRO_V2),
        ({}, date(2026, 9, 30), RETRO_V1),
        ({}, date(2026, 10, 1), RETRO_V2),
        ({}, date(2026, 11, 26), RETRO_V2),
    ],
    ids=["na-day_before_default", "na-on_default", "na-before_issuance_after_default", "unknown-day_before", "unknown-on_default", "unknown-day_before_issuance"],
)
def test_retroactive_amendment_follows_is_in_force(adoptions, as_of, expected):
    assert applicable_version([RETRO_V1, RETRO_V2], as_of, adoptions) is expected


# --- Unknown status: only raise when the answer really is uncertain ----------

A = instrument("A", date(2026, 1, 1), date(2028, 1, 1), True)
W = instrument("W", date(2026, 11, 1), date(2027, 7, 1), True)
LATE_ORIGIN = ClauseVersion("MD/1", "t", A, W)


def test_a_version_that_cannot_have_started_needs_no_status_for_its_withdrawer():
    # A is known to start 2028-01-01, so the version is certainly not in force
    # on 2027-03-01, whatever W's status is.
    assert applicable_version([LATE_ORIGIN], date(2027, 3, 1), {"A": NotAdopted()}) is None


def test_a_version_that_has_certainly_ended_needs_no_status_for_its_introducer():
    # W is known to be in force on 2027-08-01, so the version has ended
    # whatever A's status is.
    assert applicable_version([LATE_ORIGIN], date(2027, 8, 1), {"W": NotAdopted()}) is None


def test_both_unknown_in_their_windows_needs_a_status():
    with pytest.raises(AdoptionStatusRequired):
        applicable_version([LATE_ORIGIN], date(2027, 3, 1), {})


E_B = instrument("EB", date(2026, 6, 1), date(2027, 1, 1), False)
E_C = instrument("EC", date(2026, 7, 1), date(2027, 6, 1), True)
EARLY_C_HISTORY = [
    ClauseVersion("MD/3", "v1", ORIG, E_B),
    ClauseVersion("MD/3", "v2", E_C),
]


def test_a_certain_version_is_not_returned_while_another_may_already_apply():
    # v1 certainly applies, but the bank may already have adopted EC early, in
    # which case v2 applies too. Guessing would hide that.
    with pytest.raises(AdoptionStatusRequired) as excinfo:
        applicable_version(EARLY_C_HISTORY, date(2026, 12, 1), {"EB": NotAdopted()})
    assert excinfo.value.terms is E_C.terms


# --- Overlap: two versions apply to one bank ---------------------------------

OVERLAP_ADOPTION = {"EB": NotAdopted(), "EC": AdoptedOn(date(2026, 8, 1))}


@pytest.mark.parametrize(
    "as_of, expected_overlap",
    [
        (date(2026, 7, 31), False),
        (date(2026, 8, 1), True),
        (date(2026, 9, 1), True),
        (date(2026, 12, 31), True),
        (date(2027, 1, 1), False),
    ],
    ids=["day_before_overlap", "first_overlap_day", "middle", "last_overlap_day", "overlap_over"],
)
def test_two_applicable_versions_raise_an_inconsistent_history_error(as_of, expected_overlap):
    if expected_overlap:
        with pytest.raises(InconsistentClauseHistory) as excinfo:
            applicable_version(EARLY_C_HISTORY, as_of, OVERLAP_ADOPTION)
        assert excinfo.value.clause_id == "MD/3"
        assert as_of.isoformat() in excinfo.value.reason
    else:
        assert applicable_version(EARLY_C_HISTORY, as_of, OVERLAP_ADOPTION) is not None


def test_the_same_history_does_not_overlap_for_a_bank_that_did_not_adopt_early():
    adoptions = {"EB": NotAdopted(), "EC": NotAdopted()}
    for day in _days(date(2026, 1, 1), date(2027, 12, 31)):
        applicable_version(EARLY_C_HISTORY, day, adoptions)  # must not raise


def test_an_overlap_is_found_whatever_the_order_of_the_versions():
    for ordering in itertools.permutations(EARLY_C_HISTORY):
        with pytest.raises(InconsistentClauseHistory):
            applicable_version(ordering, date(2026, 9, 1), OVERLAP_ADOPTION)


# --- Contradictory adoption data ---------------------------------------------

@pytest.mark.parametrize("as_of", [date(2020, 1, 1), date(2026, 12, 1), date(2030, 1, 1)], ids=["long_before", "inside", "after"])
def test_invalid_adoption_data_raises_whatever_the_date(as_of):
    with pytest.raises(InvalidAdoptionDate):
        applicable_version(EARLY_C_HISTORY, as_of, {"EB": AdoptedOn(date(2026, 12, 1))})


def test_invalid_adoption_data_wins_over_a_missing_status():
    # EC is unknown here and in its window, but the contradiction is reported.
    with pytest.raises(InvalidAdoptionDate):
        applicable_version(EARLY_C_HISTORY, date(2026, 12, 1), {"EB": AdoptedOn(date(2026, 12, 1))})


# --- Invalid histories -------------------------------------------------------

def test_rejects_an_empty_history():
    with pytest.raises(ValueError):
        applicable_version([], date(2027, 7, 1), {})


@pytest.mark.parametrize("bad", [None, "history", 68, b"x", {"v": V68_1}], ids=["none", "string", "int", "bytes", "dict"])
def test_rejects_a_history_that_is_not_a_collection_of_versions(bad):
    with pytest.raises(TypeError, match="versions"):
        applicable_version(bad, date(2027, 7, 1), {})


def test_rejects_a_mapping_even_when_its_keys_are_clause_versions():
    with pytest.raises(TypeError, match="versions"):
        applicable_version({V68_1: "a", V68_2: "b"}, date(2027, 7, 1), {})


@pytest.mark.parametrize("bad_item", [None, "v1", ORIG, ORIG.terms], ids=["none", "string", "instrument", "terms"])
def test_rejects_an_item_that_is_not_a_clause_version(bad_item):
    with pytest.raises(TypeError):
        applicable_version([V68_1, bad_item], date(2027, 7, 1), {})


def test_rejects_versions_of_different_clauses():
    with pytest.raises(ValueError, match="clause_id"):
        applicable_version([V68_1, INSERTED], date(2027, 7, 1), {})


def test_an_empty_history_is_a_caller_error_not_a_data_integrity_error():
    with pytest.raises(ValueError) as excinfo:
        applicable_version([], date(2027, 7, 1), {})
    assert not isinstance(excinfo.value, InconsistentClauseHistory)


def test_a_mixed_clause_history_is_a_caller_error_not_a_data_integrity_error():
    with pytest.raises(ValueError) as excinfo:
        applicable_version([V68_1, INSERTED], date(2027, 7, 1), {})
    assert not isinstance(excinfo.value, InconsistentClauseHistory)


def test_rejects_the_same_version_twice():
    with pytest.raises(InconsistentClauseHistory) as excinfo:
        applicable_version([V68_1, V68_1, V68_2], date(2027, 7, 1), {})
    assert excinfo.value.clause_id == "MD/68"


def test_rejects_two_open_versions():
    open_a = ClauseVersion("MD/68", "a", ORIG)
    open_b = ClauseVersion("MD/68", "b", I311)
    with pytest.raises(InconsistentClauseHistory) as excinfo:
        applicable_version([open_a, open_b], date(2020, 1, 1), {})
    assert excinfo.value.clause_id == "MD/68"


def test_rejects_one_instrument_id_with_two_different_sets_of_terms():
    impostor = Instrument(I311.instrument_id, InstrumentTerms(date(2026, 11, 27), date(2028, 1, 1), True))
    history = [V68_1, ClauseVersion("MD/68", "v2", impostor)]
    with pytest.raises(InconsistentClauseHistory):
        applicable_version(history, date(2027, 7, 1), {})


@pytest.mark.parametrize(
    "container",
    [list, tuple, set, frozenset, lambda items: (item for item in items)],
    ids=["list", "tuple", "set", "frozenset", "generator"],
)
def test_accepts_any_collection_of_versions(container):
    assert applicable_version(container(HISTORY_68), date(2027, 7, 1), NOT_ADOPTED) is V68_2


def test_accepts_any_mapping_for_adoptions():
    assert applicable_version(HISTORY_68, date(2027, 7, 1), MappingProxyType(NOT_ADOPTED)) is V68_2


# --- Invalid scalar inputs ---------------------------------------------------

@pytest.mark.parametrize("bad", [None, "2027-07-01", 20270701, datetime(2027, 7, 1, 9)], ids=["none", "string", "int", "datetime"])
def test_rejects_an_as_of_that_is_not_a_plain_date(bad):
    with pytest.raises(TypeError, match="as_of"):
        applicable_version(HISTORY_68, bad, NOT_ADOPTED)


def test_accepts_a_date_subclass_for_as_of():
    class MyDate(date):
        pass

    assert applicable_version(HISTORY_68, MyDate(2027, 7, 1), NOT_ADOPTED) is V68_2


@pytest.mark.parametrize("bad", [None, [], [("a", NotAdopted())], "adoptions"], ids=["none", "list", "pairs", "string"])
def test_rejects_adoptions_that_are_not_a_mapping(bad):
    with pytest.raises(TypeError, match="adoptions"):
        applicable_version(HISTORY_68, date(2027, 7, 1), bad)


def test_rejects_an_adoption_value_that_is_not_an_adoption_state():
    with pytest.raises(TypeError):
        applicable_version(HISTORY_68, date(2027, 7, 1), {I311.instrument_id: "nope"})


def test_input_validation_happens_even_when_the_answer_would_be_none():
    with pytest.raises(TypeError, match="as_of"):
        applicable_version(HISTORY_68, None, {})


# --- Properties --------------------------------------------------------------

def _outcome(versions, as_of, adoptions):
    try:
        return ("ok", applicable_version(versions, as_of, adoptions))
    except Exception as exc:  # the type and its payload are what must be stable
        return (
        "error",
        type(exc),
        getattr(exc, "terms", None),
        getattr(exc, "clause_id", None),
        getattr(exc, "reason", None),
    )


SAMPLE_DAYS = [date(2025, 3, 31), date(2025, 4, 1), date(2025, 12, 1), date(2026, 1, 1),
               date(2026, 8, 1), date(2026, 12, 1), date(2027, 1, 1), date(2027, 7, 1), date(2030, 1, 1)]
SAMPLE_ADOPTIONS = [{}, {"B2": NotAdopted(), "C2": NotAdopted()}, {"B2": AdoptedOn(date(2025, 11, 1))},
                    {"C2": AdoptedOn(date(2026, 12, 15))}]


@pytest.mark.parametrize("adoptions", SAMPLE_ADOPTIONS, ids=["none_known", "both_not_adopted", "first_early", "second_early"])
def test_the_answer_does_not_depend_on_the_order_of_the_versions(adoptions):
    for day in SAMPLE_DAYS:
        reference = _outcome(CHAIN2, day, adoptions)
        for ordering in itertools.permutations(CHAIN2):
            assert _outcome(ordering, day, adoptions) == reference, (day, [v.text for v in ordering])


X1 = instrument("X1", date(2026, 6, 1), date(2027, 6, 1), True)
Y1 = instrument("Y1", date(2026, 7, 1), date(2027, 6, 1), True)
TWO_UNKNOWN = [ClauseVersion("MD/4", "v1", ORIG, X1), ClauseVersion("MD/4", "v2", Y1)]


def test_which_unknown_instrument_is_reported_does_not_depend_on_the_order():
    # Both X1 and Y1 are undetermined on this day, so the error must name the
    # same one however the versions were listed.
    day = date(2026, 12, 1)
    reference = _outcome(TWO_UNKNOWN, day, {})
    assert reference[0] == "error" and reference[1] is AdoptionStatusRequired
    for ordering in itertools.permutations(TWO_UNKNOWN):
        assert _outcome(ordering, day, {}) == reference


def test_the_overlap_error_is_identical_whatever_the_order():
    reference = _outcome(EARLY_C_HISTORY, date(2026, 9, 1), OVERLAP_ADOPTION)
    assert reference[1] is InconsistentClauseHistory
    for ordering in itertools.permutations(EARLY_C_HISTORY):
        assert _outcome(ordering, date(2026, 9, 1), OVERLAP_ADOPTION) == reference


def test_the_history_and_the_adoptions_are_not_modified():
    adoptions = {"B2": NotAdopted()}
    snapshot = dict(adoptions)
    history = list(CHAIN2)
    for day in SAMPLE_DAYS:
        _outcome(history, day, adoptions)
    assert history == CHAIN2
    assert adoptions == snapshot


def test_at_most_one_version_applies_for_consistent_histories_on_every_day():
    for day in _days(date(2024, 1, 1), date(2028, 12, 31)):
        applicable_version(CHAIN, day, {})
