import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from hardwarelab.application.dispensing import DispensingService
from hardwarelab.application.inventory import Reconcile, Replenish, ReplaceAvailable
from hardwarelab.domain.dispensing import DispenseLine, DispenseRequest, LineOutcome, Status
from hardwarelab.domain.inventory import InvalidState, Stock
from hardwarelab.domain.models import Unauthorised, UserIdentity, UserRole
from hardwarelab.messaging import MqttPublisher
from hardwarelab.storage import SQLiteStore


customer = UserIdentity("customer", UserRole.CUSTOMER)
operator = UserIdentity("operator", UserRole.OPERATOR)
line = DispenseLine("a'?", 2)
request = DispenseRequest("r'); DROP TABLE inventory_journal; --", customer, (line,))


class StorageTests(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.path = Path(directory) / "inventory.db"
        self.db = self.connect()
        self.store = SQLiteStore(self.db, {line.item_id: 3})

    def connect(self):
        db = sqlite3.connect(self.path)
        self.addCleanup(db.close)
        return db

    def test_committed_before_call_and_durable_after_restart(self):
        observer = SQLiteStore(self.connect())
        seen = []

        def deliver(key, item):
            seen.append(observer.stock(item.item_id))
            return LineOutcome(item, 1, 0, 1)

        service = DispensingService(self.store, deliver)
        service.dispense(request)
        self.assertEqual(seen, [Stock(1, 2, 0)])
        self.db.close()
        reopened = SQLiteStore(self.connect())
        self.assertEqual(reopened.stock(line.item_id), Stock(1, 0, 1))
        with self.assertRaises(InvalidState):
            reopened.reserve(request)
        reopened.apply(operator, Reconcile(request.request_id, line.item_id, 1, 0))
        self.assertEqual(observer.stock(line.item_id), Stock(2, 0, 0))

    def test_failed_settlement_and_offline_recovery(self):
        self.db.execute("""CREATE TRIGGER fail BEFORE INSERT ON inventory_journal
            WHEN NEW.kind = 'result' BEGIN SELECT RAISE(ABORT, 'failed'); END""")
        deliver = Mock(return_value=LineOutcome(line, 2, 0, 0))
        with self.assertRaises(sqlite3.IntegrityError):
            DispensingService(self.store, deliver).dispense(request)
        self.assertFalse(self.db.in_transaction)
        self.assertEqual(self.store.stock(line.item_id), Stock(1, 2, 0))
        self.db.execute("DROP TRIGGER fail")
        reopened = SQLiteStore(self.connect())
        (result,) = reopened.recover_interrupted()
        self.assertIs(result.status, Status.RECONCILIATION_REQUIRED)
        self.assertEqual(reopened.stock(line.item_id), Stock(1, 0, 2))
        self.assertEqual(reopened.recover_interrupted(), [])
        with self.assertRaises(InvalidState):
            DispensingService(reopened, deliver).dispense(request)
        deliver.assert_called_once()

    def test_operator_updates_and_rollback(self):
        self.store.apply(operator, ReplaceAvailable(line.item_id, 4))
        self.store.apply(operator, Replenish(line.item_id, 3))
        with self.assertRaises(Unauthorised):
            self.store.apply(customer, ReplaceAvailable(line.item_id, 0))
        self.assertEqual(SQLiteStore(self.connect()).stock(line.item_id), Stock(7, 0, 0))

    def test_mqtt_failure_retries_only_the_committed_event(self):
        deliver = Mock(return_value=LineOutcome(line, 0, 0, 2, "private reason"))
        DispensingService(self.store, deliver).dispense(request)
        client = Mock()
        receipt = client.publish.return_value
        receipt.rc = 0
        receipt.is_published.side_effect = [False, True]
        publish = MqttPublisher(client)
        with self.assertRaises(TimeoutError):
            self.store.publish_pending(publish)
        self.assertEqual(SQLiteStore(self.connect()).publish_pending(publish), 1)
        self.assertEqual(self.store.publish_pending(publish), 0)
        payload = client.publish.call_args.args[1]
        self.assertEqual(json.loads(payload)["status"], "RECONCILIATION_REQUIRED")
        self.assertNotIn("private reason", payload)
        self.assertNotIn("customer", payload)
        deliver.assert_called_once()
