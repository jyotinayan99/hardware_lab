import argparse
import json
import sys
import tomllib
from dataclasses import asdict
from pathlib import Path
from sqlite3 import Error as SQLiteError

from .domain.dispensing import DispenseResult
from .runtime import open_runtime, run_session


def main():
    parser = argparse.ArgumentParser(description="Run one HardwareLab session")
    parser.add_argument("--config", type=Path, help="Trusted TOML configuration")
    args = parser.parse_args()
    try:
        config = tomllib.loads(args.config.read_text(encoding="utf-8")) if args.config else {}
        with open_runtime(**config) as (devices, store):
            result = run_session(devices, store)
            if isinstance(result, DispenseResult):
                report = {
                    "status": result.status.name,
                    "request_id": result.request.request_id,
                    "stock": {
                        line.item_id: asdict(store.stock(line.item_id))
                        for line in result.request.lines
                    },
                }
            elif result is None:
                report = {"status": "CANCELLED"}
            else:
                report = {"status": "UPDATED", "stock": asdict(result)}
            print(json.dumps(report), flush=True)
            if devices.publish is not None:
                try:
                    store.publish_pending(devices.publish)
                except Exception:
                    print("Event pending. Retry publication separately.", file=sys.stderr)
    except (ValueError, TypeError, ImportError, OSError, RuntimeError, SQLiteError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
