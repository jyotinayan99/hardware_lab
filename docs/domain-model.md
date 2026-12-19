# Dispenser domain

The [baseline audit](original-implementation.md) covers ad2c3f8. The
[archive](../legacy/original/README.md) at 70c682a includes renamed and
adapted sources. Card recognition, a handler branch, keypad selections,
stock checks and count writes motivate the model. Neither command completion
nor the historical database update proves delivery.

## Phase 2 decisions

| Type | Responsibility |
| --- | --- |
| ItemType | Give a stable item ID a display name independent of physical location. |
| UserIdentity, UserRole | Carry an already recognised user ID and one role. |
| DispenseLine, DispenseRequest | Bind distinct positive selections to a customer and operation ID. |
| LineOutcome | Partition a requested line by physical evidence, with an optional reason. |
| DispenseResult, Status | Validate full coverage and derive a terminal category. |
| Inventory | Own available counts, active requests, closed IDs and unresolved units. |
| Stock | Expose an immutable snapshot for one item. |

IDs are nonblank, case-sensitive strings compared exactly. Item and user IDs
identify entities across changes. Frozen records compare all fields, including
names, roles and tuple order. Inventory instances compare by object identity.
The initial count map defines known item IDs, including zero-stock items.
Request construction checks syntax. Reservation checks membership. There is
no three-item or keypad digit limit. Omit unwanted items and reject duplicates.

Only customers may request dispensing. Operators may replace available counts,
add positive replenishments and reconcile. Operators cannot dispense.
The authentication service relies on a trusted lookup and keeps raw credentials
outside the domain. Reservation settlement is an internal operation tied to
the original customer request. Only trusted callers may report evidence.

## Stock and outcomes

Counts are nonnegative integers excluding booleans. Each unit occupies at
most one bucket. Available units can be promised, reserved units belong to
active requests, and uncertain units might already have left the device.
Their sum is an accounting balance, not a verified physical count.

1. Reserve checks every line before moving available units into one active
   request. IDs cannot be reused within an inventory, even after closure.
   This duplicate-request protection lasts only for the lifetime of the
   in-memory inventory and does not survive process restarts.
2. Call `release()` only after confirming that no units were dispensed.
   Once physical actuation begins, missing or ambiguous evidence requires
   an uncertain outcome for each affected unit. Never release stock
   automatically on a timeout or error. Use `finalise()` once against the
   exact request to report outcomes in any order, once per line.
   Requested = confirmed dispensed + confirmed undispensed + uncertain.
   Dispensed units leave the balance, undispensed units return to available,
   and uncertain units stay blocked by request and item. Never retry automatically.
3. Any uncertainty requires reconciliation. Otherwise all delivered means
   success, none delivered means failure, and a mixture means partial success.
   Status describes the original evidence and stays unchanged after reconciliation.
4. An operator accounts for the entire pending line once. Recovered units
   return to available and consumed units leave the balance. For example,
   from six available, reserve four and report one delivered, one returned
   and two uncertain. Three are available. Recovering one and confirming
   the other consumed leaves four available.
5. Replacement sets only the free count. Replenishment adds new free units.
   Exclude reserved and unresolved units from both inputs to avoid counting twice.

The SQLite journal serializes writes, enforces durable unique IDs and
records reservations before actuation. Settlement stores all lines atomically.
Use offline recovery after interruption as described in the application guide.
Treat missing delivery evidence as uncertainty. In-memory state alone cannot
prevent replay across restarts or guarantee exactly-once physical delivery.

Item names, mapping (especially item three), proof of delivery, schema,
isissued semantics, credential mapping and whether handler counts were
absolute or incremental remain open.

## Tests from the repository root in PowerShell

    $env:PYTHONPATH = 'src'
    python -B -m unittest discover -s tests/unit/domain
