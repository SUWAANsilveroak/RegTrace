from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date

from regtrace.temporal import (
    AdoptionStatus,
    AdoptionStatusRequired,
    AdoptionUnknown,
    InstrumentTerms,
    _require_plain_date,
    effective_date,
    is_in_force,
)

# A clause version is one immutable text of one clause. It starts when the
# instrument that introduced it takes effect for a bank and ends when the
# instrument that withdrew it does, so validity is derived per bank from the
# instruments' own terms and that bank's adoption status. Intervals are
# [start, end); no end means still in force.


def _require_text(value: object, name: str) -> None:
    if not isinstance(value, str):
        raise TypeError(f"{name} must be a string, got {type(value).__name__}")
    if not value.strip():
        raise ValueError(f"{name} must not be empty")


def _require_adoptions(adoptions: object) -> None:
    if not isinstance(adoptions, Mapping):
        raise TypeError(
            "adoptions must be a mapping of instrument_id to adoption status, "
            f"got {type(adoptions).__name__}"
        )


class InconsistentClauseHistory(ValueError):
    """The recorded instruments or versions of a clause contradict each other.

    Callers should rely on the exception type and its attributes, not on
    matching the message text.
    """

    def __init__(self, clause_id: str, reason: str):
        super().__init__(clause_id, reason)
        self.clause_id = clause_id
        self.reason = reason

    def __str__(self) -> str:
        return f"Inconsistent history for clause {self.clause_id}: {self.reason}"


@dataclass(frozen=True, slots=True)
class Instrument:
    """An RBI instrument: an identifier and the dates that govern its effect."""

    instrument_id: str
    terms: InstrumentTerms

    def __post_init__(self):
        _require_text(self.instrument_id, "Instrument.instrument_id")
        if not isinstance(self.terms, InstrumentTerms):
            raise TypeError(
                "Instrument.terms must be an InstrumentTerms, "
                f"got {type(self.terms).__name__}"
            )


@dataclass(frozen=True, slots=True)
class ClauseVersion:
    """One text of one clause, from the instrument that introduced it to the
    instrument that withdrew it (None while it is still the current text).

    The text is supplied by the caller; nothing here composes or edits it.
    """

    clause_id: str
    text: str
    introduced_by: Instrument
    withdrawn_by: Instrument | None = None

    def __post_init__(self):
        _require_text(self.clause_id, "ClauseVersion.clause_id")
        _require_text(self.text, "ClauseVersion.text")
        if not isinstance(self.introduced_by, Instrument):
            raise TypeError(
                "ClauseVersion.introduced_by must be an Instrument, "
                f"got {type(self.introduced_by).__name__}"
            )
        if self.withdrawn_by is None:
            return
        if not isinstance(self.withdrawn_by, Instrument):
            raise TypeError(
                "ClauseVersion.withdrawn_by must be an Instrument or None, "
                f"got {type(self.withdrawn_by).__name__}"
            )
        if self.withdrawn_by.instrument_id == self.introduced_by.instrument_id:
            raise InconsistentClauseHistory(
                self.clause_id,
                "a version cannot be withdrawn by the instrument that introduced it "
                f"({self.introduced_by.instrument_id})",
            )
        # Causality, not a regulatory rule: an instrument cannot amend one that
        # was issued after it.
        if self.withdrawn_by.terms.issued_on < self.introduced_by.terms.issued_on:
            raise InconsistentClauseHistory(
                self.clause_id,
                f"withdrawn by {self.withdrawn_by.instrument_id} (issued "
                f"{self.withdrawn_by.terms.issued_on}) before it was introduced by "
                f"{self.introduced_by.instrument_id} (issued "
                f"{self.introduced_by.terms.issued_on})",
            )


@dataclass(frozen=True, slots=True)
class ValidityInterval:
    """When a version applies to one bank: [start, end), end None if open.

    An interval whose end is on or before its start is empty: for that bank the
    version never applies.
    """

    start: date
    end: date | None

    def __post_init__(self):
        _require_plain_date(self.start, "ValidityInterval.start")
        if self.end is not None:
            _require_plain_date(self.end, "ValidityInterval.end")

    @property
    def is_empty(self) -> bool:
        return self.end is not None and self.end <= self.start

    def contains(self, day: date) -> bool:
        _require_plain_date(day, "day")
        return self.start <= day and (self.end is None or day < self.end)


def _status(adoptions: Mapping[str, AdoptionStatus], instrument: Instrument) -> AdoptionStatus:
    # Missing information is "we do not know", never a guess.
    return adoptions.get(instrument.instrument_id, AdoptionUnknown())


def validity(version: ClauseVersion, adoptions: Mapping[str, AdoptionStatus]) -> ValidityInterval:
    """The interval during which `version` applies to a bank.

    Raises AdoptionStatusRequired when an instrument's start date cannot be
    determined, and InvalidAdoptionDate for contradictory adoption data.
    """
    if not isinstance(version, ClauseVersion):
        raise TypeError(f"version must be a ClauseVersion, got {type(version).__name__}")
    _require_adoptions(adoptions)
    start = effective_date(version.introduced_by.terms, _status(adoptions, version.introduced_by))
    end = None
    if version.withdrawn_by is not None:
        end = effective_date(version.withdrawn_by.terms, _status(adoptions, version.withdrawn_by))
    return ValidityInterval(start, end)


def _validated_history(versions: object) -> tuple[ClauseVersion, ...]:
    if isinstance(versions, (str, bytes, Mapping)) or not isinstance(versions, Iterable):
        raise TypeError(
            f"versions must be a collection of ClauseVersion, got {type(versions).__name__}"
        )
    items = list(versions)
    if not items:
        raise ValueError("versions must not be empty")
    for item in items:
        if not isinstance(item, ClauseVersion):
            raise TypeError(f"versions must contain only ClauseVersion, got {type(item).__name__}")
    clause_ids = {item.clause_id for item in items}
    if len(clause_ids) != 1:
        raise ValueError(
            f"all versions must have the same clause_id, got {sorted(clause_ids)}"
        )
    clause_id = items[0].clause_id
    if len(set(items)) != len(items):
        raise InconsistentClauseHistory(clause_id, "the same version is listed more than once")
    if sum(item.withdrawn_by is None for item in items) > 1:
        raise InconsistentClauseHistory(clause_id, "more than one version has no end")
    seen: dict[str, Instrument] = {}
    for item in items:
        for instrument in (item.introduced_by, item.withdrawn_by):
            if instrument is None:
                continue
            if seen.setdefault(instrument.instrument_id, instrument) != instrument:
                raise InconsistentClauseHistory(
                    clause_id,
                    f"instrument {instrument.instrument_id} is recorded with different terms",
                )
    # A fixed order makes the answer, and any error raised, independent of the
    # order the caller listed the versions in.
    return tuple(
        sorted(
            items,
            key=lambda v: (
                v.introduced_by.instrument_id,
                v.withdrawn_by.instrument_id if v.withdrawn_by else "",
                v.text,
            ),
        )
    )


def applicable_version(
    versions: Iterable[ClauseVersion],
    as_of: date,
    adoptions: Mapping[str, AdoptionStatus],
) -> ClauseVersion | None:
    """The version of a clause that applies to a bank on `as_of`, or None.

    `versions` is every known version of ONE clause; `adoptions` maps an
    instrument_id to the bank's AdoptionStatus (a missing entry means unknown).
    A version applies when its introducing instrument is in force and its
    withdrawing instrument, if any, is not.

    Raises AdoptionStatusRequired when the answer depends on an unknown status,
    InvalidAdoptionDate for contradictory adoption data, and
    InconsistentClauseHistory when two versions apply at once.
    """
    _require_plain_date(as_of, "as_of")
    _require_adoptions(adoptions)
    history = _validated_history(versions)

    # Every instrument is evaluated, so contradictory data is never hidden.
    # An instrument's state is True, False, or the AdoptionStatusRequired that
    # says it cannot be determined.
    instruments = {}
    for version in history:
        for instrument in (version.introduced_by, version.withdrawn_by):
            if instrument is not None:
                instruments[instrument.instrument_id] = instrument
    state = {}
    for instrument_id in sorted(instruments):
        instrument = instruments[instrument_id]
        try:
            state[instrument_id] = is_in_force(
                instrument.terms, _status(adoptions, instrument), as_of
            )
        except AdoptionStatusRequired as unknown:
            state[instrument_id] = unknown

    applying = []
    undetermined = None
    for version in history:
        introduced = state[version.introduced_by.instrument_id]
        withdrawn = False if version.withdrawn_by is None else state[version.withdrawn_by.instrument_id]
        # Three-valued logic: a version is certainly out if it has certainly
        # not started or has certainly ended, whatever the other status is.
        if introduced is False or withdrawn is True:
            continue
        if introduced is True and withdrawn is False:
            applying.append(version)
        elif undetermined is None:
            undetermined = introduced if isinstance(introduced, AdoptionStatusRequired) else withdrawn

    if len(applying) > 1:
        raise InconsistentClauseHistory(
            history[0].clause_id,
            f"multiple versions apply on {as_of.isoformat()}: "
            + ", ".join(v.introduced_by.instrument_id for v in applying),
        )
    if undetermined is not None:
        raise undetermined
    return applying[0] if applying else None
