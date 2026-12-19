from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

from hardwarelab.domain.dispensing import DispenseLine, DispenseRequest, DispenseResult
from hardwarelab.domain.inventory import Stock
from hardwarelab.domain.models import DomainError, UserIdentity, UserRole

from .authentication import AuthenticationService
from .dispensing import DispensingService
from .inventory import StockChange


class StockAdjustments(Protocol):
    def apply(self, user: UserIdentity, change: StockChange) -> Stock: ...


@dataclass(frozen=True)
class Selection:
    request_id: str
    lines: tuple[DispenseLine, ...]


class SessionService:
    def __init__(
        self,
        authentication: AuthenticationService,
        dispensing: DispensingService,
        inventory: StockAdjustments,
    ):
        self._authentication = authentication
        self._dispensing = dispensing
        self._inventory = inventory

    def run_once(
        self,
        read_credential: Callable[[], str | None],
        select: Callable[[], Selection | None],
        choose_change: Callable[[], StockChange | None],
    ) -> DispenseResult | Stock | None:
        """Authenticate for one action. Returning None from a prompt cancels it."""
        credential = read_credential()
        if credential is None:
            return None
        user = self._authentication.authenticate(credential)
        if user.role is UserRole.CUSTOMER:
            selection = select()
            if selection is None:
                return None
            if not isinstance(selection, Selection):
                raise DomainError("Expected a customer selection")
            request = DispenseRequest(selection.request_id, user, selection.lines)
            return self._dispensing.dispense(request)

        change = choose_change()
        if change is None:
            return None
        return self._inventory.apply(user, change)
