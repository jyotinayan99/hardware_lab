from dataclasses import dataclass
from enum import Enum, auto

from .models import DomainError, UserIdentity, UserRole, quantity, require_role, require_text


@dataclass(frozen=True)
class DispenseLine:
    item_id: str
    requested: int

    def __post_init__(self):
        require_text(self.item_id, "Item ID")
        quantity(self.requested, 1)


@dataclass(frozen=True)
class DispenseRequest:
    request_id: str
    user: UserIdentity
    lines: tuple[DispenseLine, ...]

    def __post_init__(self):
        require_text(self.request_id, "Request ID")
        require_role(self.user, UserRole.CUSTOMER)
        try:
            lines = tuple(self.lines)
        except TypeError as exc:
            raise DomainError("Expected an iterable of dispensing lines") from exc
        if not lines or not all(isinstance(line, DispenseLine) for line in lines):
            raise DomainError("Expected one or more dispensing lines")
        if len({line.item_id for line in lines}) != len(lines):
            raise DomainError("Duplicate item in request")
        object.__setattr__(self, "lines", lines)


@dataclass(frozen=True)
class LineOutcome:
    line: DispenseLine
    dispensed: int
    undispensed: int
    uncertain: int
    reason: str | None = None

    def __post_init__(self):
        if not isinstance(self.line, DispenseLine):
            raise DomainError("Expected a dispensing line")
        if self.reason is not None:
            require_text(self.reason, "Failure reason")
        total = sum(map(quantity, (self.dispensed, self.undispensed, self.uncertain)))
        if total != self.line.requested:
            raise DomainError("Outcome must account for every requested unit")


class Status(Enum):
    SUCCESS = auto()
    FAILURE = auto()
    PARTIAL = auto()
    RECONCILIATION_REQUIRED = auto()


@dataclass(frozen=True)
class DispenseResult:
    request: DispenseRequest
    outcomes: tuple[LineOutcome, ...]

    def __post_init__(self):
        if not isinstance(self.request, DispenseRequest):
            raise DomainError("Expected a dispensing request")
        try:
            outcomes = tuple(self.outcomes)
        except TypeError as exc:
            raise DomainError("Expected an iterable of line outcomes") from exc
        if not all(isinstance(o, LineOutcome) for o in outcomes):
            raise DomainError("Expected line outcomes")
        if len(outcomes) != len(self.request.lines) or {o.line for o in outcomes} != set(
            self.request.lines
        ):
            raise DomainError("Each requested line needs exactly one matching outcome")
        object.__setattr__(self, "outcomes", outcomes)

    @property
    def status(self) -> Status:
        if any(o.uncertain for o in self.outcomes):
            return Status.RECONCILIATION_REQUIRED
        if not any(o.dispensed for o in self.outcomes):
            return Status.FAILURE
        if any(o.undispensed for o in self.outcomes):
            return Status.PARTIAL
        return Status.SUCCESS
