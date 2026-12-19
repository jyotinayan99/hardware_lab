import unittest

from hardwarelab.domain.models import (
    DomainError,
    InvalidQuantity,
    ItemType,
    Unauthorised,
    UserIdentity,
    UserRole,
)
from hardwarelab.domain.dispensing import (
    DispenseLine,
    DispenseRequest,
    DispenseResult,
    LineOutcome,
    Status,
)
from hardwarelab.domain.inventory import Inventory, InvalidState, InsufficientStock, Stock


customer = UserIdentity("c", UserRole.CUSTOMER)
operator = UserIdentity("o", UserRole.OPERATOR)
a = DispenseLine("a", 4)
b = DispenseLine("b", 1)
request = DispenseRequest("r", customer, (a, b))
bad_counts = (-1, True, False, 1.2, "1", None)


class DomainTests(unittest.TestCase):
    def setUp(self):
        self.inv = Inventory({"a": 6, "b": 1})

    def test_items(self):
        self.assertEqual(len({ItemType(str(i), "Part") for i in range(10)}), 10)
        for invalid in ("", " ", None, 1):
            self.assertRaises(DomainError, ItemType, invalid, "Part")
            self.assertRaises(DomainError, ItemType, "id", invalid)
            self.assertRaises(DomainError, DispenseLine, invalid, 1)

    def test_permissions(self):
        self.assertRaises(DomainError, UserIdentity, " ", UserRole.CUSTOMER)
        self.assertRaises(Unauthorised, UserIdentity, "user", "operator")
        for user in (operator, None):
            self.assertRaises(Unauthorised, DispenseRequest, "x", user, (a,))
        for user in (customer, None):
            self.assertRaises(Unauthorised, self.inv.replenish, user, "a", 2)
            self.assertRaises(Unauthorised, self.inv.replace_available, user, "a", 2)
            self.assertRaises(
                Unauthorised, self.inv.reconcile, user, "r", "a", recovered=1, consumed=0
            )

    def test_invalid_counts(self):
        for n in bad_counts:
            self.assertRaises(InvalidQuantity, Inventory, {"a": n})
            self.assertRaises(InvalidQuantity, DispenseLine, "a", n)
            self.assertRaises(InvalidQuantity, self.inv.replace_available, operator, "a", n)
            self.assertRaises(InvalidQuantity, self.inv.replenish, operator, "a", n)
            self.assertRaises(InvalidQuantity, LineOutcome, b, n, 0, 0)
        self.assertEqual(self.inv.stock("a"), Stock(6, 0, 0))
        self.assertRaises(InvalidQuantity, DispenseLine, "a", 0)

    def test_requests(self):
        lines = [DispenseLine("a", 20)]
        single = DispenseRequest("single", customer, lines)
        lines.clear()
        self.assertEqual(single.lines[0].requested, 20)
        for invalid in ((), (a, a), (a, DispenseLine("a", 1))):
            self.assertRaises(DomainError, DispenseRequest, "x", customer, invalid)
        self.assertRaises(DomainError, DispenseRequest, "", customer, (a,))

    def test_malformed_collections(self):
        for invalid in (None, 1, (None,), "invalid"):
            with self.subTest(value=invalid):
                with self.assertRaisesRegex(DomainError, "dispensing lines"):
                    DispenseRequest("x", customer, invalid)
                with self.assertRaisesRegex(DomainError, "line outcomes"):
                    DispenseResult(request, invalid)

    def test_outcome_matching(self):
        success = LineOutcome(a, 4, 0, 0)
        for invalid in (
            (),
            (success,),
            (success, success),
            (success, LineOutcome(DispenseLine("b", 2), 2, 0, 0)),
            (success, LineOutcome(DispenseLine("c", 1), 1, 0, 0)),
        ):
            self.assertRaises(DomainError, DispenseResult, request, invalid)
        for counts in ((5, 0, 0), (2, 1, 0), (4, -1, 1), (3, 0, True)):
            self.assertRaises(DomainError, LineOutcome, a, *counts)

    def test_status(self):
        for x, y, expected in (
            ((4, 0, 0), (1, 0, 0), Status.SUCCESS),
            ((0, 4, 0), (0, 1, 0), Status.FAILURE),
            ((4, 0, 0), (0, 1, 0), Status.PARTIAL),
            ((2, 2, 0), (1, 0, 0), Status.PARTIAL),
            ((4, 0, 0), (0, 0, 1), Status.RECONCILIATION_REQUIRED),
        ):
            outcomes = [LineOutcome(b, *y), LineOutcome(a, *x)]
            result = DispenseResult(request, outcomes)
            outcomes.clear()
            self.assertIs(result.status, expected)

    def test_atomic_reservation(self):
        for line, error in (
            (DispenseLine("b", 2), InsufficientStock),
            (DispenseLine("missing", 1), DomainError),
        ):
            invalid = DispenseRequest("r", customer, (a, line))
            self.assertRaises(error, self.inv.reserve, invalid)
            self.assertEqual(self.inv.stock("a"), Stock(6, 0, 0))
        self.inv.reserve(request)
        self.assertEqual(self.inv.stock("a"), Stock(2, 4, 0))
        self.assertRaises(InvalidState, self.inv.reserve, request)
        self.assertRaises(
            InsufficientStock, self.inv.reserve, DispenseRequest("other", customer, (a,))
        )

    def test_release_validates_request_id(self):
        self.inv.reserve(request)
        for invalid in (None, " ", 1, []):
            with self.subTest(value=invalid):
                with self.assertRaisesRegex(DomainError, "Request ID must be nonblank text"):
                    self.inv.release(invalid)
        self.assertEqual(self.inv.stock("a"), Stock(2, 4, 0))

    def test_reconcile_validates_ids(self):
        for invalid in (None, " ", 1, []):
            with self.subTest(value=invalid):
                with self.assertRaisesRegex(DomainError, "Request ID must be nonblank text"):
                    self.inv.reconcile(operator, invalid, "a", recovered=1, consumed=0)
                with self.assertRaisesRegex(DomainError, "Item ID must be nonblank text"):
                    self.inv.reconcile(operator, "r", invalid, recovered=1, consumed=0)

    def test_release_once(self):
        self.inv.reserve(request)
        self.inv.release("r")
        self.assertRaises(InvalidState, self.inv.release, "r")
        self.assertRaises(InvalidState, self.inv.reserve, request)
        self.assertEqual(self.inv.stock("a"), Stock(6, 0, 0))
        self.assertEqual(self.inv.stock("b"), Stock(1, 0, 0))

    def test_wrong_reservation(self):
        self.inv.reserve(request)
        other = DispenseRequest("r", customer, (a,))
        result = DispenseResult(other, (LineOutcome(a, 4, 0, 0),))
        self.assertRaises(InvalidState, self.inv.finalise, result)
        self.assertEqual(self.inv.stock("a"), Stock(2, 4, 0))

    def test_settlement(self):
        self.inv.reserve(request)
        result = DispenseResult(request, (LineOutcome(a, 1, 1, 2), LineOutcome(b, 1, 0, 0)))
        self.inv.finalise(result)
        self.assertRaises(InvalidState, self.inv.finalise, result)
        self.assertRaises(InvalidState, self.inv.release, "r")
        self.assertEqual(self.inv.stock("b"), Stock(0, 0, 0))
        self.assertEqual(self.inv.stock("a"), Stock(3, 0, 2))
        self.assertRaises(
            DomainError, self.inv.reconcile, operator, "r", "a", recovered=2, consumed=1
        )
        self.inv.reconcile(operator, "r", "a", recovered=1, consumed=1)
        self.assertRaises(
            InvalidState, self.inv.reconcile, operator, "r", "a", recovered=1, consumed=1
        )
        self.assertEqual(self.inv.stock("a"), Stock(4, 0, 0))

    def test_adjustments(self):
        self.inv.reserve(request)
        self.inv.replace_available(operator, "a", 0)
        self.inv.replenish(operator, "a", 3)
        self.assertEqual(self.inv.stock("a"), Stock(3, 4, 0))
