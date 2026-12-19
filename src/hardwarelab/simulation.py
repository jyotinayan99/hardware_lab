"""Deterministic session inputs and delivery evidence for the local simulator."""

from dataclasses import dataclass, field

from .application.inventory import StockChange
from .application.session import Selection
from .domain.dispensing import DispenseLine, LineOutcome
from .domain.models import UserIdentity, UserRole


@dataclass
class Simulation:
    selection: Selection | None
    credential: str | None = "customer"
    change: StockChange | None = None
    outcome: str = "success"
    events: list[dict] = field(default_factory=list, init=False)

    def __post_init__(self):
        if self.outcome not in ("success", "failure", "partial", "timeout"):
            raise ValueError("Expected success, failure, partial or timeout")

    def read_credential(self):
        return self.credential

    def lookup(self, credential):
        identities = {
            "customer": UserIdentity("demo-customer", UserRole.CUSTOMER),
            "operator": UserIdentity("demo-operator", UserRole.OPERATOR),
        }
        return identities.get(credential)

    def select(self):
        return self.selection

    def choose_change(self):
        return self.change

    def deliver(self, request_id: str, line: DispenseLine) -> LineOutcome:
        if self.outcome == "timeout":
            raise TimeoutError("Simulated loss of delivery evidence")
        delivered = line.requested
        if self.outcome == "failure":
            delivered = 0
        elif self.outcome == "partial":
            delivered -= 1
        return LineOutcome(line, delivered, line.requested - delivered, 0)

    def publish(self, event: dict) -> None:
        self.events.append(event)
