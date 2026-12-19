"""Compose one session from a trusted local configuration."""

import sqlite3
from collections.abc import Callable
from contextlib import closing, contextmanager
from importlib import import_module
from pathlib import Path
from typing import Protocol

from .application.authentication import AuthenticationService
from .application.dispensing import DispensingService
from .application.inventory import StockChange
from .application.session import Selection, SessionService
from .domain.dispensing import DispenseLine
from .domain.models import UserIdentity
from .hardware import CardReader, DeliveryDriver, validate_mode
from .simulation import Simulation
from .storage import SQLiteStore


class Backend(CardReader, DeliveryDriver, Protocol):
    def lookup(self, credential: str) -> UserIdentity | None: ...
    def select(self) -> Selection | None: ...
    def choose_change(self) -> StockChange | None: ...

    publish: Callable[[dict], None] | None


def run_session(backend: Backend, store: SQLiteStore):
    session = SessionService(
        AuthenticationService(backend.lookup),
        DispensingService(store, backend.deliver),
        store,
    )
    return session.run_once(backend.read_credential, backend.select, backend.choose_change)


@contextmanager
def open_runtime(
    *, backend="simulation", adapter=None, manually_validated=False, database=None, simulation=None
):
    validate_mode(backend, manually_validated)
    if backend == "simulation":
        options = {} if simulation is None else simulation
        if not isinstance(options, dict) or options.keys() - {"stock", "quantities", "outcome"}:
            raise ValueError("Simulation accepts stock, quantities and outcome")
        stock = options.get("stock", {"a": 6, "b": 3})
        quantities = options.get("quantities", {"a": 2})
        if not isinstance(stock, dict) or not isinstance(quantities, dict):
            raise ValueError("Stock and quantities must be tables of item counts")
        lines = tuple(DispenseLine(item, count) for item, count in quantities.items())
        demo = Simulation(Selection("demo-1", lines), outcome=options.get("outcome", "success"))
        with closing(sqlite3.connect(":memory:")) as db:
            yield demo, SQLiteStore(db, stock)
        return

    if not adapter or not database:
        raise ValueError("Site mode requires an adapter module and an existing database")
    uri = Path(database).resolve().as_uri() + "?mode=rw"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        store = SQLiteStore(db)
        if store.has_active_requests():
            raise RuntimeError("Interrupted reservation requires offline recovery")
        with import_module(adapter).open_backend() as devices:
            yield devices, store
