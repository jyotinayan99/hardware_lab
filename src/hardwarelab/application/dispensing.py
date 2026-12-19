from collections.abc import Callable
from typing import Protocol

from hardwarelab.domain.dispensing import (
    DispenseLine,
    DispenseRequest,
    DispenseResult,
    LineOutcome,
)


class Reservations(Protocol):
    def reserve(self, request: DispenseRequest) -> None: ...
    def finalise(self, result: DispenseResult) -> None: ...


def interrupted_result(request: DispenseRequest) -> DispenseResult:
    """Call only after the original delivery worker has stopped."""
    return DispenseResult(
        request,
        tuple(
            LineOutcome(line, 0, 0, line.requested, "Interrupted before settlement")
            for line in request.lines
        ),
    )


class DispensingService:
    def __init__(
        self, inventory: Reservations, deliver: Callable[[str, DispenseLine], LineOutcome | None]
    ):
        self._inventory = inventory
        self._deliver = deliver

    def dispense(self, request: DispenseRequest) -> DispenseResult:
        self._inventory.reserve(request)
        outcomes = []
        for line in request.lines:
            outcome = self._attempt(request.request_id, line)
            outcomes.append(outcome)
            if outcome.uncertain:
                break

        for line in request.lines[len(outcomes) :]:
            outcomes.append(LineOutcome(line, 0, line.requested, 0, "Never attempted"))

        result = DispenseResult(request, tuple(outcomes))
        self._inventory.finalise(result)
        return result

    def _attempt(self, request_id: str, line: DispenseLine) -> LineOutcome:
        # Once called, delivery may have started even if the callback raises.
        try:
            evidence = self._deliver(request_id, line)
        except Exception:
            return LineOutcome(line, 0, 0, line.requested, "Delivery call failed")
        if not isinstance(evidence, LineOutcome) or evidence.line != line:
            return LineOutcome(line, 0, 0, line.requested, "Missing or invalid evidence")
        return evidence
