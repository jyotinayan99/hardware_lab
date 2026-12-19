# HardwareLab v0.1.0 — proposed release

The maintained package supports one authenticated dispenser session per
invocation. Run the built-in simulation with `python -m hardwarelab`.
See the [setup guide](../README.md) and [backend contract](application-services.md).

## Included

- Customer requests, atomic reservation, evidence-based outcomes and
  operator stock adjustments with reconciliation.
- TOML selection of simulation, Raspberry Pi or external adapters.
- SQLite inventory journal, offline recovery and optional MQTT result delivery.
- Python packaging and a GitHub Actions workflow for Python 3.12 and 3.13.

## Verification and limits

Local checks cover the CLI, simulated outcomes, operator reconciliation,
duplicate protection, restart recovery, SQLite failures and mocked MQTT
receipts. Site drivers, physical dispensing and live broker delivery require
separate verification. Production credential mapping, item mapping and
actuator limits depend on the installation.

Run one worker per dispenser. Journal replay cost grows with history.
Each simulation resets stock on exit. Site deployments need a dedicated
SQLite database. The journal uses a new schema. Historical data migration
and the meaning of legacy handler counts remain open.

## Attribution

The [prototype archive](../legacy/original/README.md) retains historical
notices and the [original license](../legacy/original/dispenser/LICENSE).
The wheel includes only the maintained hardwarelab package. Consult the
[source audit](original-implementation.md) for third-party provenance and
unresolved redistribution questions.
