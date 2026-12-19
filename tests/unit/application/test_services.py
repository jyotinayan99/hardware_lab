import unittest
from unittest.mock import Mock, call

from hardwarelab.application.authentication import AuthenticationService
from hardwarelab.application.dispensing import DispensingService
from hardwarelab.application.inventory import (
    InventoryService,
    Reconcile,
    Replenish,
    ReplaceAvailable,
)
from hardwarelab.application.session import Selection, SessionService
from hardwarelab.domain.dispensing import DispenseLine, DispenseRequest, LineOutcome, Status
from hardwarelab.domain.inventory import InsufficientStock, InvalidState, Inventory, Stock
from hardwarelab.domain.models import DomainError, Unauthorised, UserIdentity, UserRole


customer = UserIdentity("c", UserRole.CUSTOMER)
operator = UserIdentity("o", UserRole.OPERATOR)
a = DispenseLine("a", 3)
b = DispenseLine("b", 1)
c = DispenseLine("c", 1)


class ServiceTests(unittest.TestCase):
    def setUp(self):
        self.inventory = Inventory({"a": 5, "b": 1, "c": 1})
        self.lookup = Mock(side_effect={"one": customer, "two": operator}.get)
        self.deliver = Mock()
        self.stock = InventoryService(self.inventory)
        self.session = SessionService(
            AuthenticationService(self.lookup),
            DispensingService(self.inventory, self.deliver),
            self.stock,
        )
        self.select = Mock(return_value=Selection("r", (a, b)))
        self.change = Mock(return_value=Replenish("b", 2))

    def run_session(self, credential="one"):
        return self.session.run_once(lambda: credential, self.select, self.change)

    def test_unknown_and_blank_credentials(self):
        for credential in ("", " ", "unknown", "Handler"):
            with self.assertRaises(Unauthorised):
                self.run_session(credential)
        self.select.assert_not_called()
        self.change.assert_not_called()
        self.deliver.assert_not_called()

    def test_cancel_at_each_prompt(self):
        self.assertIsNone(self.run_session(None))
        self.lookup.assert_not_called()
        self.select.return_value = self.change.return_value = None
        self.assertIsNone(self.run_session())
        self.assertIsNone(self.run_session("two"))
        self.deliver.assert_not_called()
        self.assertEqual(self.inventory.stock("a"), Stock(5, 0, 0))

    def test_customer_identity_reservation_and_replay(self):
        snapshots = []

        def deliver(request_id, line):
            snapshots.append(self.inventory.stock("b"))
            return LineOutcome(line, line.requested, 0, 0)

        self.deliver.side_effect = deliver
        result = self.run_session()
        self.assertEqual(result.request, DispenseRequest("r", customer, (a, b)))
        self.assertEqual(snapshots, [Stock(0, 1, 0)] * 2)
        self.assertIs(result.status, Status.SUCCESS)
        self.assertEqual(self.inventory.stock("a"), Stock(2, 0, 0))
        with self.assertRaises(InvalidState):
            self.run_session()
        self.assertEqual(self.deliver.call_args_list, [call("r", a), call("r", b)])
        self.change.assert_not_called()

    def test_rejected_requests_never_attempt_delivery(self):
        self.select.return_value = Selection("r", (a, DispenseLine("b", 2)))
        with self.assertRaises(InsufficientStock):
            self.run_session()
        self.select.return_value = Selection("r", (a, a))
        with self.assertRaises(DomainError):
            self.run_session()
        self.deliver.assert_not_called()
        self.assertEqual(self.inventory.stock("a"), Stock(5, 0, 0))

    def test_confirmed_partial_delivery(self):
        self.deliver.side_effect = [LineOutcome(a, 2, 1, 0), LineOutcome(b, 0, 1, 0)]
        self.assertIs(self.run_session().status, Status.PARTIAL)
        self.assertEqual(self.inventory.stock("a"), Stock(3, 0, 0))
        self.assertEqual(self.inventory.stock("b"), Stock(1, 0, 0))

    def test_timeout_preserves_prior_delivery_and_skips_remaining_lines(self):
        self.select.return_value = Selection("r", (a, b, c))
        self.deliver.side_effect = [LineOutcome(a, 3, 0, 0), TimeoutError()]
        result = self.run_session()
        self.assertIs(result.status, Status.RECONCILIATION_REQUIRED)
        self.assertEqual(self.deliver.call_args_list, [call("r", a), call("r", b)])
        self.assertEqual(self.inventory.stock("a"), Stock(2, 0, 0))
        self.assertEqual(self.inventory.stock("b"), Stock(0, 0, 1))
        self.assertEqual(self.inventory.stock("c"), Stock(1, 0, 0))
        self.change.return_value = Reconcile("r", "b", recovered=1, consumed=0)
        self.assertEqual(self.run_session("two"), Stock(1, 0, 0))
        with self.assertRaises(InvalidState):
            self.run_session("two")

    def test_missing_or_mismatched_evidence(self):
        for index, evidence in enumerate((None, True, LineOutcome(a, 3, 0, 0))):
            with self.subTest(evidence=evidence):
                self.select.return_value = Selection(str(index), (b, a))
                self.deliver.return_value = evidence
                self.assertIs(self.run_session().status, Status.RECONCILIATION_REQUIRED)
                self.assertEqual(self.inventory.stock("b"), Stock(0, 0, 1))
                self.stock.apply(operator, Reconcile(str(index), "b", 1, 0))
        self.assertEqual(self.deliver.call_count, 3)

    def test_partial_uncertainty_keeps_confirmed_counts(self):
        self.deliver.return_value = LineOutcome(a, 1, 1, 1)
        self.assertIs(self.run_session().status, Status.RECONCILIATION_REQUIRED)
        self.deliver.assert_called_once_with("r", a)
        self.assertEqual(self.inventory.stock("a"), Stock(3, 0, 1))

    def test_operator_changes_and_fresh_authentication(self):
        self.assertEqual(self.run_session("two"), Stock(3, 0, 0))
        self.change.return_value = ReplaceAvailable("b", 6)
        self.assertEqual(self.run_session("two"), Stock(6, 0, 0))
        with self.assertRaises(Unauthorised):
            self.run_session("unknown")
        self.change.assert_called_with()
        self.assertEqual(self.change.call_count, 2)
        self.select.assert_not_called()
        self.deliver.assert_not_called()

    def test_customer_cannot_change_stock(self):
        for change in (Replenish("a", 1), ReplaceAvailable("a", 0), Reconcile("r", "a", 1, 0)):
            with self.assertRaises(Unauthorised):
                self.stock.apply(customer, change)
        self.assertEqual(self.inventory.stock("a"), Stock(5, 0, 0))
