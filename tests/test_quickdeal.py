"""Unit and integration tests for QuickDeal Order Manager (B7)."""

import io
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from main import QuickDealCLI
from models import (
    BulkOrderDiscount,
    Customer,
    InsufficientStockError,
    InvalidDiscountError,
    Order,
    OrderStateError,
    Product,
    StandardDiscount,
)
from repository import SqliteOrderRepository
from service import QuickDealService


class TestQuickDeal(unittest.TestCase):
    """Unit and integration test suite using an in-memory SQLite database."""

    def setUp(self) -> None:
        self.conn = sqlite3.connect(":memory:")
        self.repo = SqliteOrderRepository(conn=self.conn)
        self.repo.init_db("schema.sql", "seed.sql")
        self.tmpdir = tempfile.TemporaryDirectory()
        self.log_path = Path(self.tmpdir.name) / "test_app.log"
        self.report_path = Path(self.tmpdir.name) / "test_report.json"
        self.service = QuickDealService(self.repo, log_path=self.log_path)

    def tearDown(self) -> None:
        for handler in list(self.service.logger.handlers):
            handler.close()
            self.service.logger.removeHandler(handler)
        self.conn.close()
        self.tmpdir.cleanup()

    def test_tc01_standard_discount(self) -> None:
        self.assertEqual(StandardDiscount(5).net_amount(134000), 127300.00)

    def test_tc02_bulk_discount_applies(self) -> None:
        self.assertEqual(BulkOrderDiscount().net_amount(50000, 20), 49000.00)

    def test_tc03_bulk_discount_does_not_apply(self) -> None:
        self.assertEqual(BulkOrderDiscount().net_amount(50000, 19), 50000.00)

    def test_tc04_invalid_discount(self) -> None:
        with self.assertRaises(InvalidDiscountError):
            StandardDiscount(35)

    def test_tc05_reduce_stock(self) -> None:
        kb = Product("P003", "Mechanical Keyboard", "Accessories", 3500, 120)
        self.assertEqual(kb.reduce_stock(10), 110)
        self.assertEqual(kb.stock, 110)

    def test_tc06_insufficient_stock(self) -> None:
        laptop = Product("P001", "Laptop Pro 14", "Computers", 65000, 40)
        with self.assertRaises(InsufficientStockError):
            laptop.reduce_stock(50)
        self.assertEqual(laptop.stock, 40)

    def test_tc07_duplicate_item_in_order(self) -> None:
        apex = Customer("Apex Solutions", "IT Services", "Chennai", "accounts@apex.example", customer_id=1)
        mouse = Product("P002", "Wireless Mouse", "Accessories", 800, 200, product_id=2)
        order = Order(apex, StandardDiscount(0))
        order.add_item(mouse, 2)
        with self.assertRaises(ValueError) as ctx:
            order.add_item(mouse, 1)
        self.assertIn("Duplicate product P002 in order", str(ctx.exception))

    def test_tc08_rollback_on_failed_shipping(self) -> None:
        order = self.service.place_order(1, {"P003": 3, "P001": 50}, 0, "CLERK")
        with self.assertRaises(InsufficientStockError):
            self.service.ship_order(order.order_id)
        self.assertEqual(self.repo.get_product_by_code("P003").stock, 120)
        self.assertEqual(self.repo.get_product_by_code("P001").stock, 40)
        self.assertEqual(self.repo.get(order.order_id).status, "Submitted")

    def test_tc09_foreign_key_protects_customer(self) -> None:
        with self.assertRaises(ValueError) as ctx:
            self.service.delete_customer(1)
        self.assertIn("cannot be deleted", str(ctx.exception))
        self.assertIsNotNone(self.repo.get_customer(1))

    def test_tc10_priority_label(self) -> None:
        apex = Customer("Apex Solutions", "IT Services", "Chennai", "accounts@apex.example", customer_id=1)
        p_low = Product("P901", "Low Item", "Accessories", 99999.99, 10)
        p_high = Product("P902", "High Item", "Computers", 100000.00, 10)

        o_low = Order(apex, StandardDiscount(0))
        o_low.add_item(p_low, 1)
        self.assertEqual(o_low.priority(), "Standard")

        o_high = Order(apex, StandardDiscount(0))
        o_high.add_item(p_high, 1)
        self.assertEqual(o_high.priority(), "High Value")

    def test_tc11_sql_injection_safe_search(self) -> None:
        results = self.service.search_customers("' OR '1'='1")
        self.assertEqual(results, [])

    def test_tc12_rbac_and_shipped_state_guard(self) -> None:
        with self.assertRaises(PermissionError):
            self.service.place_order(1, {"P001": 1}, 20, "CLERK")
        order = self.service.place_order(1, {"P001": 1}, 20, "MANAGER")
        self.assertEqual(order.net(), 52000.00)
        with self.assertRaises(OrderStateError):
            self.service.ship_order(1001)

    def test_integration_s1_to_s11(self) -> None:
        inputs = [
            # S1: invalid login
            "meera", "wrong123",
            # S2: valid login
            "meera", "quickdeal123",
            # S3: Reports
            "7",
            # S4: Place order 1007
            "3", "2", "P003", "3", "P002", "4", "", "5",
            # S5: Place order with 20% discount as CLERK (denied)
            "3", "1", "P001", "1", "", "20",
            # S6: Search customer 'nov'
            "8", "nov",
            # S7: Ship order 1002
            "4", "1002",
            # S8: Place order 1008
            "3", "1", "P003", "3", "P001", "50", "", "0",
            # S9: Ship order 1008 (fails and rolls back)
            "4", "1008",
            # S10: Cancel order 1007 (blank reason then valid reason)
            "5", "1007", "", "Customer changed requirements",
            # S11: Export report
            "9",
            # Exit
            "0",
        ]
        cli = QuickDealCLI(self.service, report_path=self.report_path)
        buf = io.StringIO()
        with patch("builtins.input", side_effect=inputs), patch("sys.stdout", new=buf):
            cli.run()

        output = buf.getvalue()
        self.assertIn("Attempt 1 of 3", output)
        self.assertIn("Welcome, meera (CLERK)", output)
        self.assertIn("403550.00", output)
        self.assertIn("Order 1007 created for BrightEdge Retail", output)
        self.assertIn("[DENIED] Discounts above 10% need a MANAGER login", output)
        self.assertIn("3 | Nova Healthcare | Healthcare | Coimbatore", output)
        self.assertIn("Order 1002 shipped.", output)
        self.assertIn("Order 1008 created for Apex Solutions", output)
        self.assertIn("Transaction rolled back.", output)
        self.assertIn("A cancellation reason is required.", output)
        self.assertIn("Order 1007 cancelled.", output)

        # Verify final stock & order statuses
        self.assertEqual(self.repo.get_product_by_code("P003").stock, 110)
        self.assertEqual(self.repo.get_product_by_code("P002").stock, 190)
        self.assertEqual(self.repo.get_product_by_code("P001").stock, 40)
        self.assertEqual(self.repo.get(1002).status, "Shipped")
        self.assertEqual(self.repo.get(1007).status, "Cancelled")
        self.assertEqual(self.repo.get(1008).status, "Submitted")

        # Verify report.json
        report = json.loads(self.report_path.read_text(encoding="utf-8"))
        self.assertEqual(report["orders_counted"], 6)
        self.assertEqual(report["total_net_value"], 3664050.00)
        self.assertEqual(report["by_priority"], {"High Value": 3, "Standard": 3})
        self.assertEqual(report["top_customers"][0], {"customer": "Apex Solutions", "net_value": 3387800.00})


if __name__ == "__main__":
    unittest.main()
