"""SQLite journal for one dispenser. Each write replays under a writer lock."""

import json
import sqlite3
from collections.abc import Mapping
from contextlib import contextmanager
from dataclasses import asdict

from .application.dispensing import interrupted_result
from .application.inventory import (
    InventoryService,
    Reconcile,
    Replenish,
    ReplaceAvailable,
    StockChange,
)
from .domain.dispensing import DispenseLine, DispenseRequest, DispenseResult, LineOutcome
from .domain.inventory import Inventory, Stock
from .domain.models import DomainError, UserIdentity, UserRole


_CHANGES = {cls.__name__: cls for cls in (Reconcile, Replenish, ReplaceAvailable)}


def _identity(data):
    return UserIdentity(data["user_id"], UserRole[data["role"]])


def _request(data):
    lines = tuple(DispenseLine(**line) for line in data["lines"])
    return DispenseRequest(data["request_id"], _identity(data["user"]), lines)


def _outcome(data):
    return LineOutcome(**{**data, "line": DispenseLine(**data["line"])})


class SQLiteStore:
    def __init__(self, db: sqlite3.Connection, initial: Mapping[str, int] | None = None):
        self.db = db
        with self._transaction():
            db.execute("""CREATE TABLE IF NOT EXISTS inventory_journal (
                seq INTEGER PRIMARY KEY, kind TEXT NOT NULL, data TEXT NOT NULL,
                request_id TEXT UNIQUE, published INTEGER NOT NULL DEFAULT 0
            )""")
            if not db.execute("SELECT 1 FROM inventory_journal LIMIT 1").fetchone():
                if initial is None:
                    raise ValueError("A new inventory needs initial counts")
                Inventory(initial)
                self._append("initial", dict(initial))

    @contextmanager
    def _transaction(self):
        if self.db.in_transaction:
            raise RuntimeError("SQLiteStore requires a dedicated idle connection")
        self.db.execute("BEGIN IMMEDIATE")
        try:
            yield
            self.db.execute("COMMIT")
        except BaseException:
            if self.db.in_transaction:
                self.db.execute("ROLLBACK")
            raise

    def _append(self, kind, data, request_id=None):
        self.db.execute(
            "INSERT INTO inventory_journal(kind, data, request_id) VALUES (?, ?, ?)",
            (kind, json.dumps(data), request_id),
        )

    def _load(self):
        rows = self.db.execute("SELECT kind, data FROM inventory_journal ORDER BY seq")
        kind, data = next(rows)
        if kind != "initial":
            raise ValueError("Missing initial inventory")
        inventory = Inventory(json.loads(data))
        active = {}
        for kind, payload in rows:
            data = json.loads(payload)
            if kind == "reserve":
                request = _request(data)
                inventory.reserve(request)
                active[request.request_id] = request
            elif kind == "result":
                request = active.pop(data["request_id"])
                outcomes = tuple(_outcome(item) for item in data["outcomes"])
                inventory.finalise(DispenseResult(request, outcomes))
            else:
                change = _CHANGES[kind](**data["change"])
                InventoryService(inventory).apply(_identity(data["user"]), change)
        return inventory, active

    def has_active_requests(self) -> bool:
        _, active = self._load()
        return bool(active)

    def stock(self, item: str) -> Stock:
        inventory, _ = self._load()
        return inventory.stock(item)

    def reserve(self, request: DispenseRequest) -> None:
        with self._transaction():
            inventory, _ = self._load()
            inventory.reserve(request)
            data = asdict(request)
            data["user"]["role"] = request.user.role.name
            self._append("reserve", data, request.request_id)

    def finalise(self, result: DispenseResult) -> None:
        with self._transaction():
            inventory, _ = self._load()
            inventory.finalise(result)
            self._record_result(result)

    def _record_result(self, result):
        self._append(
            "result",
            {
                "request_id": result.request.request_id,
                "status": result.status.name,
                "outcomes": [asdict(item) for item in result.outcomes],
            },
        )

    def recover_interrupted(self) -> list[DispenseResult]:
        """Offline only, after all previous workers have stopped."""
        with self._transaction():
            inventory, active = self._load()
            results = []
            for request in active.values():
                result = interrupted_result(request)
                inventory.finalise(result)
                self._record_result(result)
                results.append(result)
            return results

    def apply(self, user: UserIdentity, change: StockChange) -> Stock:
        if type(change) not in _CHANGES.values():
            raise DomainError("Expected a supported inventory change")
        with self._transaction():
            inventory, _ = self._load()
            stock = InventoryService(inventory).apply(user, change)
            self._append(
                type(change).__name__,
                {
                    "user": {"user_id": user.user_id, "role": user.role.name},
                    "change": asdict(change),
                },
            )
            return stock

    def publish_pending(self, publish) -> int:
        """A publisher returns normally only after acknowledgement."""
        if self.db.in_transaction:
            raise RuntimeError("Publish only committed results")
        rows = self.db.execute(
            "SELECT seq, data FROM inventory_journal "
            "WHERE kind = 'result' AND published = 0 ORDER BY seq"
        ).fetchall()
        for seq, payload in rows:
            data = json.loads(payload)
            for outcome in data["outcomes"]:
                outcome.pop("reason", None)
            publish(data)
            with self._transaction():
                self.db.execute("UPDATE inventory_journal SET published = 1 WHERE seq = ?", (seq,))
        return len(rows)
