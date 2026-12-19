from dataclasses import dataclass

from hardwarelab.domain.inventory import Inventory, Stock
from hardwarelab.domain.models import DomainError, UserIdentity


@dataclass(frozen=True)
class ReplaceAvailable:
    item_id: str
    count: int


@dataclass(frozen=True)
class Replenish:
    item_id: str
    count: int


@dataclass(frozen=True)
class Reconcile:
    request_id: str
    item_id: str
    recovered: int
    consumed: int


StockChange = ReplaceAvailable | Replenish | Reconcile


class InventoryService:
    def __init__(self, inventory: Inventory):
        self._inventory = inventory

    def apply(self, user: UserIdentity, change: StockChange) -> Stock:
        if isinstance(change, ReplaceAvailable):
            self._inventory.replace_available(user, change.item_id, change.count)
        elif isinstance(change, Replenish):
            self._inventory.replenish(user, change.item_id, change.count)
        elif isinstance(change, Reconcile):
            self._inventory.reconcile(
                user,
                change.request_id,
                change.item_id,
                recovered=change.recovered,
                consumed=change.consumed,
            )
        else:
            raise DomainError("Expected an inventory change")
        return self._inventory.stock(change.item_id)
