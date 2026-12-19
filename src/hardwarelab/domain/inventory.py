from collections.abc import Mapping
from dataclasses import dataclass

from .dispensing import DispenseRequest, DispenseResult, LineOutcome
from .models import DomainError, UserIdentity, UserRole, quantity, require_role, require_text


class InsufficientStock(DomainError):
    pass


class InvalidState(DomainError):
    pass


@dataclass(frozen=True)
class Stock:
    available: int
    reserved: int
    uncertain: int

    def __post_init__(self):
        for count in (self.available, self.reserved, self.uncertain):
            quantity(count)


class Inventory:
    def __init__(self, initial: Mapping[str, int]):
        self._available = dict(initial)
        for item, count in self._available.items():
            require_text(item, "Item ID")
            quantity(count)
        self._active: dict[str, DispenseRequest] = {}
        self._closed: set[str] = set()
        self._pending: dict[tuple[str, str], int] = {}

    def stock(self, item: str) -> Stock:
        require_text(item, "Item ID")
        if item not in self._available:
            raise DomainError(f"Unknown item {item}")
        reserved = sum(
            line.requested
            for request in self._active.values()
            for line in request.lines
            if line.item_id == item
        )
        uncertain = sum(n for (_, key), n in self._pending.items() if key == item)
        return Stock(self._available[item], reserved, uncertain)

    def replace_available(self, user: UserIdentity, item: str, count: int) -> None:
        require_role(user, UserRole.OPERATOR)
        self.stock(item)
        self._available[item] = quantity(count)

    def replenish(self, user: UserIdentity, item: str, count: int) -> None:
        require_role(user, UserRole.OPERATOR)
        self._available[item] = self.stock(item).available + quantity(count, 1)

    def reserve(self, request: DispenseRequest) -> None:
        if not isinstance(request, DispenseRequest):
            raise DomainError("Expected a dispensing request")
        key = request.request_id
        if key in self._active or key in self._closed:
            raise InvalidState("Request ID already used")
        for line in request.lines:
            if self.stock(line.item_id).available < line.requested:
                raise InsufficientStock(line.item_id)
        for line in request.lines:
            self._available[line.item_id] -= line.requested
        self._active[key] = request

    def release(self, request_id: str) -> None:
        """Only when all units are confirmed undispensed."""
        require_text(request_id, "Request ID")
        if request_id not in self._active:
            raise InvalidState("No active reservation")
        request = self._active[request_id]
        self.finalise(
            DispenseResult(
                request, tuple(LineOutcome(line, 0, line.requested, 0) for line in request.lines)
            )
        )

    def finalise(self, result: DispenseResult) -> None:
        if not isinstance(result, DispenseResult):
            raise DomainError("Expected a dispensing result")
        key = result.request.request_id
        if self._active.get(key) != result.request:
            raise InvalidState("No matching active reservation")
        for outcome in result.outcomes:
            item = outcome.line.item_id
            self._available[item] += outcome.undispensed
            if outcome.uncertain:
                self._pending[key, item] = outcome.uncertain
        del self._active[key]
        self._closed.add(key)

    def reconcile(
        self, user: UserIdentity, request_id: str, item: str, *, recovered: int, consumed: int
    ) -> None:
        require_role(user, UserRole.OPERATOR)
        require_text(request_id, "Request ID")
        require_text(item, "Item ID")
        key = request_id, item
        if key not in self._pending:
            raise InvalidState("No unresolved quantity for this request and item")
        if quantity(recovered) + quantity(consumed) != self._pending[key]:
            raise DomainError("Account for all uncertain units")
        self._available[item] += recovered
        del self._pending[key]
