import json
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing, nullcontext
from pathlib import Path
from unittest.mock import patch

from hardwarelab.application.inventory import Reconcile
from hardwarelab.domain.dispensing import DispenseRequest, Status
from hardwarelab.domain.inventory import Stock
from hardwarelab.runtime import open_runtime, run_session
from hardwarelab.storage import SQLiteStore


class RuntimeTests(unittest.TestCase):
    def test_timeout_reconciliation_and_event(self):
        options = {"outcome": "timeout", "quantities": {"a": 2, "b": 1}}
        with open_runtime(simulation=options) as (demo, store):
            result = run_session(demo, store)
            self.assertIs(result.status, Status.RECONCILIATION_REQUIRED)
            self.assertEqual(store.stock("b"), Stock(3, 0, 0))
            store.publish_pending(demo.publish)
            self.assertEqual(demo.events[0]["status"], result.status.name)
            demo.credential = "operator"
            demo.change = Reconcile("demo-1", "a", 1, 1)
            self.assertEqual(run_session(demo, store), Stock(5, 0, 0))

    def test_outcomes(self):
        with self.assertRaises(ValueError), open_runtime(simulation={"outocme": "timeout"}):
            self.fail("Unexpected simulation settings")
        for scenario, status in (("failure", Status.FAILURE), ("partial", Status.PARTIAL)):
            with open_runtime(simulation={"outcome": scenario}) as (demo, store):
                self.assertIs(run_session(demo, store).status, status)

    @patch("hardwarelab.runtime.import_module")
    def test_default_and_invalid_settings_never_import_site_drivers(self, load):
        with open_runtime(adapter="site_driver", manually_validated=True) as (demo, store):
            self.assertIs(run_session(demo, store).status, Status.SUCCESS)
        for mode in ("raspberry-pi", "external", "typo"):
            with self.assertRaises(ValueError), open_runtime(backend=mode, adapter="site_driver"):
                self.fail("Unexpected backend")
        load.assert_not_called()

    @patch("hardwarelab.runtime.import_module")
    def test_site_factory_and_recovery_gate(self, load):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        path = Path(directory) / "site.db"
        demo, _ = self.enterContext(open_runtime())
        load.return_value.open_backend.return_value = nullcontext(demo)
        with closing(sqlite3.connect(path)) as db:
            SQLiteStore(db, {"a": 10})
        settings = dict(
            backend="external", adapter="site_driver", database=path, manually_validated=True
        )
        with open_runtime(**settings) as (devices, store):
            run_session(devices, store)
            self.assertEqual(store.stock("a"), Stock(8, 0, 0))
            store.reserve(
                DispenseRequest("interrupted", demo.lookup("customer"), demo.select().lines)
            )
        settings["backend"] = "raspberry-pi"
        with self.assertRaisesRegex(RuntimeError, "offline recovery"), open_runtime(**settings):
            self.fail("Unexpected backend")
        load.assert_called_once_with("site_driver")

    def test_cli_example(self):
        config = Path(__file__).resolve().parents[2] / "examples" / "dispenser.toml"
        process = subprocess.run(
            [sys.executable, "-B", "-m", "hardwarelab", "--config", str(config)],
            check=True,
            capture_output=True,
            text=True,
        )
        report = json.loads(process.stdout)
        self.assertEqual(report["status"], "SUCCESS")
        self.assertEqual(report["stock"]["b"]["available"], 2)
