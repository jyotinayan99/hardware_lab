# Application services and integration

Use [SessionService.run_once](../src/hardwarelab/application/session.py) for
one interaction. Supply the same domain Inventory instance to DispensingService
and InventoryService. Run one interaction at a time. These synchronous services
have no device imports, background workers or default delivery implementation.

## One session

1. Read a credential. AuthenticationService rejects blank input and resolves
   the exact credential through a trusted lookup. The lookup supplies a
   UserIdentity or returns None for an unknown credential. Real credential
   mapping remains open. Never infer an operator role from card text.
2. Prompt only for the authenticated role. A customer supplies a Selection
   with a stable request ID and dispensing lines. The session binds the
   authenticated identity to the request. An operator chooses ReplaceAvailable,
   Replenish or Reconcile. The domain enforces permissions and quantities.
3. Return a DispenseResult for the customer or a Stock snapshot for the
   operator. Returning None from a prompt cancels before reservation or
   adjustment. Authentication and validation errors propagate to the caller.
   Each new interaction authenticates again.

## Delivery evidence

DispensingService reserves the entire request before calling delivery once
per attempted line, in order. The trusted callback receives the request ID
and line. It must act only on that line and correlate evidence with that
specific attempt. Return a matching LineOutcome, including explicit counts
for any uncertain units. Command completion alone cannot confirm delivery.

A confirmed shortfall returns only confirmed undispensed units to availability
and allows the next line. An exception, missing result or mismatched line
makes the entire attempted line uncertain. Any uncertainty stops further
calls. Previously confirmed counts stand. Later lines are known to be
unattempted and their reservations return to availability. The service
finalises once and never retries automatically. An operator must reconcile
uncertain quantities by request and item.

The callbacks in [tests](../tests/unit/application/test_services.py) are
test doubles. The service assumes trusted callers and sequential access.
The in-memory configuration loses inventory state on restart.

## Runtime configuration

The CLI uses [open_runtime](../src/hardwarelab/runtime.py) for one session.
The default simulator reads the optional `[simulation]` table in
[the example](../examples/dispenser.toml). Choose `success`, `failure`,
`partial` (one confirmed shortfall per attempted line) or `timeout`.
The demo authenticates a customer, records result events in memory and
discards the database on exit. Python callers can set the simulation's
credential to `operator` and supply a stock change for a subsequent session.

For a site deployment, configure these top-level fields before any table.

```toml
backend = "raspberry-pi"
adapter = "my_dispenser"
database = "inventory.db"
manually_validated = false
```

The adapter name is an importable Python module. Treat the configuration
as trusted code. Use `external` for another transport. Both site modes
load the designated module after validation and a database readiness check.
Use an absolute database path or resolve it from the working directory.
Provision the database once through SQLiteStore with verified starting
counts. Use one worker per dispenser. An interrupted reservation blocks
startup until offline recovery.

Implement `open_backend()` as a context manager in the adapter module,
yielding an object satisfying the structural `Backend` protocol. Open
drivers on entry and close them on exit. The application calls these members.

| Member | Responsibility |
| --- | --- |
| `read_credential()` | Read a credential or return None to cancel. |
| `lookup(credential)` | Resolve a trusted UserIdentity or return None. |
| `select()` | Return a Selection with a stable unique request ID or cancel. |
| `choose_change()` | Return a stock change or cancel. |
| `deliver(request_id, line)` | Return correlated LineOutcome evidence or None. |
| `publish` | Provide an acknowledging callable or set to None to leave events queued. |

Set `manually_validated = true` only after the site validates the equipment.
Changing back to `simulation` bypasses site imports and the site database.

## Device selection for embedded callers

`select_devices(simulation)` uses caller-supplied callbacks by default.
For a Pi deployment, the site must first validate wiring, item mapping,
actuator limits, stopping behaviour and delivery evidence manually. Physical
operation is unverified. Only then select `mode="raspberry-pi"` with
`manually_validated=True` and an `open_pi` factory. Construct drivers inside
that factory and return `raspberry_pi(reader, dispenser)`. The reader exposes
`read_credential()` and the dispenser exposes `deliver(request_id, line)`.
The site owns driver cleanup. The binding supplies no pin or motor defaults.

## SQLite sessions

Use a dedicated SQLite connection per worker with the standard Python
transaction settings. The caller owns the connection. This example assumes
the caller supplies devices, credential lookup and both session prompts.

```python
import sqlite3
from contextlib import closing
from hardwarelab.application.authentication import AuthenticationService
from hardwarelab.application.dispensing import DispensingService
from hardwarelab.application.session import SessionService
from hardwarelab.storage import SQLiteStore

with closing(sqlite3.connect("inventory.db")) as db:
    store = SQLiteStore(db, initial={"a": 6})
    session = SessionService(AuthenticationService(lookup),
                             DispensingService(store, devices.deliver), store)
    result = session.run_once(devices.read_credential, select, choose_change)
```

Initial counts seed a new journal once. Use a separate file from historical
data. Each write uses BEGIN IMMEDIATE and replays the ordered journal through
the domain before appending a change. Replay cost grows with history.
SQLite serializes writes. Run one session at a time per dispenser.
Reservations commit before delivery. Settlement records all outcomes in
one transaction. Operator changes and reconciliation also survive restart.

After an interruption or settlement error, stop the original worker and
ensure all delivery activity has ceased. Before admitting new sessions,
call `store.recover_interrupted()` exclusively. It returns the recovered
results and treats every unit of each unsettled request as uncertain because
line evidence commits only at settlement. Inspect stock and reconcile each
pending line through an operator session. Never retry physical delivery.

## Optional MQTT results

Pass an externally configured, connected client with a running network loop
to `hardwarelab.messaging.MqttPublisher`. Supply broker credentials and TLS
configuration outside the repository. Call `store.publish_pending(publisher)`
from a single publisher after settlement. It sends committed results with
QoS 1, omitting identities and reasons. Use opaque request IDs.
The default topic is `hardwarelab/events/dispensed`. Inspect the status for
failure, partial delivery or uncertainty. Failed acknowledgements leave the
event pending. Retry publication separately. Consumers should deduplicate
by dispenser and request ID because a crash can follow acknowledgement.
