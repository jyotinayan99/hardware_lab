"""Hardware selection is explicit. Importing this module is hardware-free."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

from .domain.dispensing import DispenseLine, LineOutcome


class CardReader(Protocol):
    def read_credential(self) -> str | None: ...


class DeliveryDriver(Protocol):
    def deliver(self, request_id: str, line: DispenseLine) -> LineOutcome | None: ...


@dataclass(frozen=True)
class Devices:
    read_credential: Callable[[], str | None]
    deliver: Callable[[str, DispenseLine], LineOutcome | None]


def raspberry_pi(reader: CardReader, dispenser: DeliveryDriver) -> Devices:
    """Bind manually validated, site-provided Pi drivers to session callbacks."""
    return Devices(reader.read_credential, dispenser.deliver)


def validate_mode(mode: str, manually_validated: bool) -> None:
    if mode == "simulation":
        return
    if mode not in ("raspberry-pi", "external"):
        raise ValueError("Unknown backend")
    if manually_validated is not True:
        raise ValueError("Site drivers require confirmed manual validation")


def select_devices(
    simulation: Devices,
    *,
    mode: str = "simulation",
    open_pi: Callable[[], Devices] | None = None,
    manually_validated: bool = False,
) -> Devices:
    validate_mode(mode, manually_validated)
    if mode == "simulation":
        return simulation
    if mode == "raspberry-pi" and open_pi is not None:
        return open_pi()
    raise ValueError("Pi mode requires a driver factory and confirmed manual validation")
