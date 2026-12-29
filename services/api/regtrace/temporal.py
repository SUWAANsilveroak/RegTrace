from dataclasses import dataclass
from datetime import date, datetime


def _require_plain_date(value: object, name: str) -> None:
    # datetime is a subclass of date, so it must be rejected explicitly.
    if not isinstance(value, date) or isinstance(value, datetime):
        raise TypeError(f"{name} must be a plain date, got {type(value).__name__}")


@dataclass(frozen=True, slots=True)
class InstrumentTerms:
    issued_on: date
    default_start: date
    early_adoption_allowed: bool

    def __post_init__(self):
        _require_plain_date(self.issued_on, "InstrumentTerms.issued_on")
        _require_plain_date(self.default_start, "InstrumentTerms.default_start")
        # isinstance(x, bool) is strict: 0, 1, "False" and None are all rejected.
        # A truthy "False" would silently allow early adoption.
        if not isinstance(self.early_adoption_allowed, bool):
            raise TypeError(
                "InstrumentTerms.early_adoption_allowed must be a bool, "
                f"got {type(self.early_adoption_allowed).__name__}"
            )


@dataclass(frozen=True, slots=True)
class NotAdopted:
    """Confirmed: the bank has not adopted early."""


@dataclass(frozen=True, slots=True)
class AdoptedOn:
    """The bank's implementation date (not a board-approval date)."""

    implemented_on: date

    def __post_init__(self):
        _require_plain_date(self.implemented_on, "AdoptedOn.implemented_on")


@dataclass(frozen=True, slots=True)
class AdoptionUnknown:
    """We do not know. Never guess; callers must ask."""


type AdoptionStatus = NotAdopted | AdoptedOn | AdoptionUnknown


class AdoptionStatusRequired(Exception):
    """Every input is valid, but the bank's adoption status is unknown and
    early adoption is allowed, so the effective date cannot be determined."""

    def __init__(self, terms: InstrumentTerms):
        # Pass the real arguments to Exception so copy/pickle can rebuild it.
        super().__init__(terms)
        self.terms = terms

    def __str__(self) -> str:
        return (
            "Adoption status is required: early adoption is allowed "
            f"(issued {self.terms.issued_on}, default start "
            f"{self.terms.default_start}) and the bank's status is unknown."
        )


class InvalidAdoptionDate(ValueError):
    """The adoption date contradicts the instrument's rules.

    Callers should rely on the exception type and its attributes, not on
    matching the message text.
    """

    def __init__(self, adoption_date: date, default_start: date, reason: str):
        super().__init__(adoption_date, default_start, reason)
        self.adoption_date = adoption_date
        self.default_start = default_start
        self.reason = reason

    def __str__(self) -> str:
        return (
            f"{self.reason}. Adoption date: {self.adoption_date}, "
            f"default start: {self.default_start}."
        )


def effective_date(terms: InstrumentTerms, adoption: AdoptionStatus) -> date:
    if not isinstance(terms, InstrumentTerms):
        raise TypeError(
            f"terms must be an InstrumentTerms, got {type(terms).__name__}"
        )
    match adoption:
        case NotAdopted():
            return terms.default_start
        case AdoptionUnknown():
            if terms.early_adoption_allowed:
                raise AdoptionStatusRequired(terms)
            return terms.default_start
        case AdoptedOn(implemented_on=adopted):
            if terms.early_adoption_allowed:
                # Business assumption, not a regulatory fact: an adoption date
                # before issued_on cannot take effect before the instrument exists.
                return min(terms.default_start, max(terms.issued_on, adopted))
            if adopted < terms.default_start:
                raise InvalidAdoptionDate(
                    adopted,
                    terms.default_start,
                    "Early adoption is not permitted for this instrument",
                )
            return terms.default_start
        case _:
            raise TypeError(
                "adoption must be NotAdopted, AdoptedOn or AdoptionUnknown, "
                f"got {type(adoption).__name__}"
            )


def is_in_force(terms: InstrumentTerms, adoption: AdoptionStatus, as_of: date) -> bool:
    """Does the instrument legally apply to this bank on `as_of`?

    This is the legal-effect date only; it says nothing about whether the bank
    knew of the instrument at that time. Contradictory adoption data always
    raises InvalidAdoptionDate, whatever `as_of` is.

    When adoption is unknown and early adoption is allowed, the answer is
    certain outside one window: False before min(issued_on, default_start),
    True from default_start. In between, AdoptionStatusRequired is raised.
    """
    _require_plain_date(as_of, "as_of")
    try:
        return as_of >= effective_date(terms, adoption)
    except AdoptionStatusRequired:
        # The start date is unknown, but it can never be later than
        # default_start, so from default_start onward the answer is certain.
        if as_of >= terms.default_start:
            return True
        # It can never be earlier than min(issued_on, default_start) either:
        # effective_date is min(default_start, max(issued_on, adoption)) and
        # max(issued_on, adoption) >= issued_on.
        if as_of < min(terms.issued_on, terms.default_start):
            return False
        raise
