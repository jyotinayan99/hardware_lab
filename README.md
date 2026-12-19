# HardwareLab — RFID item dispenser

HardwareLab is a college engineering prototype for a Raspberry Pi dispenser.
A user scans an RFID card and enters quantities for three item types on a
matrix keypad. The prototype checks stock in SQLite, sends a request over
MQTT and calls motor drivers. A separate handler flow lets an operator set
stock counts.

The maintained Python package runs a simulated dispenser by default. One
TOML setting selects the backend for the same application services.
See the [proposed v0.1.0 notes](docs/release-notes.md) for verification and limits.

## Run a simulated session

From the repository root in PowerShell with Python 3.12 or 3.13 installed,
run the standard-library simulator.

```powershell
$env:PYTHONPATH = 'src'
python -m hardwarelab
python -m hardwarelab --config examples/dispenser.toml
```

The example requests two units of a and one of b. The JSON result shows
SUCCESS with four and two available respectively. Each simulation starts
with fresh in-memory SQLite stock. Set `outcome = "timeout"` to see two
uncertain units of a and all three units of b still available.

## Switch backends

Edit [dispenser.toml](examples/dispenser.toml). After configuring a site
adapter once, change only `backend` to switch between the simulator and that site.

| Backend | Inputs and delivery | Inventory |
| --- | --- | --- |
| `simulation` | Built-in scripted session | Isolated in memory |
| `raspberry-pi` | Site-provided Pi adapter | Existing SQLite file |
| `external` | Another installed adapter using the same interface | Existing SQLite file |

Site modes require explicit manual validation and a trusted adapter.
Physical operation remains unverified. See the [backend contract](docs/application-services.md#runtime-configuration).

## Install and verify

In a virtual environment, run these commands from the repository root.

```powershell
python -m pip install ".[dev]"
hardwarelab --config examples/dispenser.toml
python -m pytest -q
ruff check src tests
ruff format --check src tests
```

The [domain guide](docs/domain-model.md) explains reservations, delivery
evidence and operator reconciliation. The [application guide](docs/application-services.md)
describes session inputs, delivery failures and current limits.

## Inspect the archived prototype

The prototype's [main.py](legacy/original/dispenser/main.py) reads cards,
checks stock and handles requests. The
[MQTT motor subscriber](legacy/original/dispenser/mqtt_motor_subscriber.py)
runs as a separate process that listens for motor commands on `tt/#`.

With Git and Python 3 installed, run these commands to inspect the archive
without importing hardware drivers or connecting to a broker.

```sh
git clone https://github.com/jyotinayan99/HardwareLab.git
cd HardwareLab
python -c "from pathlib import Path; print(*sorted(Path('legacy/original').rglob('*.py')), sep=chr(10))"
```

Use `python3` if that is how your system exposes Python 3. The command
lists 12 Python files and requires no third-party packages.

### Why the dispenser cannot run yet

The original database schema, seed data and motor modules are missing.
The motor subscriber still references undefined functions.
Avoid running or importing the archived scripts. Some configure GPIO or
connect to MQTT at startup. Treat embedded broker credentials as exposed
and rotate them if still active.

## Archive code guide

| Component | Where to start |
| --- | --- |
| Card reading, quantity selection and stock updates | [main.py](legacy/original/dispenser/main.py) |
| Operator stock entry | [Stock entry](legacy/original/dispenser/stock_entry.py) |
| Remote motor commands | [mqtt_motor_subscriber.py](legacy/original/dispenser/mqtt_motor_subscriber.py) |
| RFID drivers and helpers | [Archived vendor code](legacy/original/vendor/mfrc522/) |

The [archive map](legacy/original/README.md) tracks renamed files. The [source audit](docs/original-implementation.md) records the original
Git revision, known defects and third-party attribution. The archive retains
the [historical license file](legacy/original/dispenser/LICENSE) and
individual source notices.

## Architecture

The domain defines authorization, stock limits and dispensing outcomes.
Application services use callbacks for credential lookup, user prompts
and delivery evidence. Device selection defaults to the built-in simulation.
Raspberry Pi mode requires explicit selection and manual validation.

Release a reservation only after confirming that no units were dispensed.
Once actuation begins, missing or ambiguous delivery evidence means the
affected units must remain unavailable as uncertain until reconciliation.
In-memory duplicate protection ends at restart. SQLite retains request IDs
across restarts when the same database is reopened.
