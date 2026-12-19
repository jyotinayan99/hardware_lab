# HardwareLab — RFID item dispenser

HardwareLab is a college engineering prototype for a Raspberry Pi dispenser.
A user scans an RFID card and enters quantities for three item types on a
matrix keypad. The prototype checks stock in SQLite, sends a request over
MQTT and calls motor drivers. A separate handler flow lets an operator set
stock counts.

**Current status** — This repository contains the archived prototype.
There is no supported application, simulator or test suite to run yet.
Physical dispensing has not been verified.

**Start reading at [main.py](legacy/original/dispenser/main.py)**,
the dispenser's main entry point. It reads cards, checks stock and handles
requests. The [MQTT motor subscriber](legacy/original/dispenser/mqtt_motor_subscriber.py)
runs as a separate process that listens for motor commands on `tt/#`.

## Getting started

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

## Code guide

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

## Planned architecture

The domain will define authorization, stock limits and dispensing outcomes.
Application services will coordinate each request through interfaces for
card input, quantity selection, motors, inventory and messaging. Simulated
devices will be the default. Raspberry Pi hardware will require explicit
selection.

One case the design must handle is a motor that moves before a database
write fails. The application needs to record an uncertain outcome so an
operator can reconcile stock before anyone retries the request.
