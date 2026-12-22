"""Business operations, RBAC, logging, and JSON export for QuickDeal Order Manager."""

from datetime import date
import hashlib
import hmac
import json
import logging
import os
from pathlib import Path
import sqlite3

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


def setup_logger(log_path: str | Path = "app.log") -> logging.Logger:
    """Configure application file logger with INFO, WARN, and ERROR format."""
    logging.addLevelName(logging.WARNING, "WARN")
    logger = logging.getLogger("quickdeal")
    logger.setLevel(logging.INFO)
    if not logger.handlers:
        handler = logging.FileHandler(log_path, encoding="utf-8")
        formatter = logging.Formatter(
            "%(asctime)s | %(levelname)-5s | %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
        handler.setFormatter(formatter)
        logger.addHandler(handler)
    return logger


def hash_password(password: str, iterations: int = 100_000) -> str:
    """Hash a password with a random 16-byte salt using PBKDF2-HMAC-SHA256."""
    salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return f"pbkdf2_sha256${iterations}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify a plaintext password against a stored PBKDF2 hash."""
    try:
        scheme, iter_str, salt_hex, hash_hex = stored_hash.split("$")
        if scheme != "pbkdf2_sha256":
            return False
        iterations = int(iter_str)
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(hash_hex)
        candidate = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
        return hmac.compare_digest(candidate, expected)
    except Exception:
        return False


class QuickDealService:
    """Application service coordinating models, repository, RBAC, and logging."""

    def __init__(self, repo: SqliteOrderRepository, log_path: str | Path = "app.log") -> None:
        self.repo = repo
        self.logger = setup_logger(log_path)

    # --- Authentication ---
    def authenticate(self, username: str, password: str) -> dict | None:
        user = self.repo.get_user_by_username(username.strip())
        if user and verify_password(password, user["password_hash"]):
            self.logger.info("User %s (%s) logged in", user["username"], user["role"])
            return user
        self.logger.warning("Failed login attempt for username '%s'", username.strip())
        return None

    # --- Customers ---
    def add_customer(self, name: str, industry: str, city: str, email: str) -> Customer:
        customer = Customer(name=name, industry=industry, city=city, email=email)
        try:
            self.repo.add_customer(customer)
            self.logger.info("Customer %s (%s) added", customer.customer_id, customer.name)
            return customer
        except sqlite3.IntegrityError as exc:
            self.logger.error("Add customer failed: %s", exc)
            raise ValueError("A customer with this email already exists. No row is added.") from exc

    def delete_customer(self, customer_id: int) -> int:
        try:
            count = self.repo.delete_customer(customer_id)
            if count == 0:
                raise ValueError(f"Customer {customer_id} not found.")
            self.logger.info("Customer %s deleted", customer_id)
            return count
        except sqlite3.IntegrityError as exc:
            self.logger.error("Delete customer %s failed: %s", customer_id, exc)
            raise ValueError("Customer has orders and cannot be deleted.") from exc

    def search_customers(self, query_text: str) -> list[Customer]:
        return self.repo.search_customers(query_text)

    # --- Products ---
    def add_product(
        self, product_code: str, name: str, category: str, unit_price: float, stock: int
    ) -> Product:
        product = Product(
            product_code=product_code,
            name=name,
            category=category,
            unit_price=unit_price,
            stock=stock,
        )
        try:
            self.repo.add_product(product)
            self.logger.info("Product %s (%s) added", product.product_code, product.name)
            return product
        except sqlite3.IntegrityError as exc:
            self.logger.error("Add product failed: %s", exc)
            raise ValueError(f"Product code {product.product_code} already exists.") from exc

    def get_product(self, product_code: str) -> Product | None:
        return self.repo.get_product_by_code(product_code)

    # --- Orders ---
    def place_order(
        self,
        customer_id: int,
        cart: dict[str, int],
        discount_percent: float,
        user_role: str,
        order_date: str | None = None,
        use_bulk_policy: bool = False,
    ) -> Order:
        customer = self.repo.get_customer(customer_id)
        if not customer:
            raise ValueError(f"Customer {customer_id} not found.")
        if not cart:
            raise ValueError("Order must contain at least one item.")

        policy = BulkOrderDiscount(discount_percent) if use_bulk_policy else StandardDiscount(discount_percent)

        if discount_percent > 10 and user_role != "MANAGER":
            self.logger.warning("Discount %.2f%% denied for role %s", discount_percent, user_role)
            raise PermissionError("[DENIED] Discounts above 10% need a MANAGER login. Order not created.")

        order = Order(
            customer=customer,
            discount_policy=policy,
            order_date=order_date or date.today().isoformat(),
            status="Submitted",
        )
        for code, qty in cart.items():
            product = self.repo.get_product_by_code(code)
            if not product:
                raise ValueError(f"Product {code} not found.")
            order.add_item(product, qty)

        self.repo.add(order)
        self.logger.info(
            "Order %s created for customer %s, net %.2f",
            order.order_id,
            customer_id,
            order.net(),
        )
        return order

    def ship_order(self, order_id: int) -> list[tuple[str, int, int]]:
        try:
            changes = self.repo.ship_order_tx(order_id)
            self.logger.info("Order %s shipped", order_id)
            return changes
        except InsufficientStockError as exc:
            self.logger.error("Ship order %s failed: %s", order_id, exc)
            self.logger.info("Transaction rolled back for order %s", order_id)
            raise
        except OrderStateError as exc:
            self.logger.error("Ship order %s failed: %s", order_id, exc)
            raise

    def cancel_order(self, order_id: int, reason: str, user_role: str) -> Order:
        order = self.repo.get(order_id)
        if not order:
            raise OrderStateError(f"Order {order_id} not found.")
        if order.status == "Shipped":
            raise OrderStateError(f"Order {order_id} is already Shipped and cannot be cancelled.")
        if order.status == "Cancelled":
            raise OrderStateError(f"Order {order_id} is already Cancelled.")
        if order.status == "Approved" and user_role != "MANAGER":
            self.logger.warning("Cancel Approved order %s denied for role %s", order_id, user_role)
            raise PermissionError("[DENIED] Only MANAGER can cancel an Approved order.")

        clean_reason = reason.strip()
        if not clean_reason:
            raise ValueError("A cancellation reason is required.")

        order.status = "Cancelled"
        order.cancel_reason = clean_reason
        self.repo.update(order)
        self.logger.info("Order %s cancelled: %s", order_id, clean_reason)
        return order

    def view_order(self, order_id: int) -> Order | None:
        return self.repo.get(order_id)

    # --- Reports & Export ---
    def get_reports(self) -> dict:
        return self.repo.get_report_summary()

    def export_report(
        self, output_path: str | Path = "report.json", generated_on: str | None = None
    ) -> dict:
        summary = self.repo.get_report_summary()
        payload = {
            "generated_on": generated_on or date.today().isoformat(),
            "orders_counted": summary["orders_counted"],
            "total_net_value": summary["total_net_value"],
            "by_priority": summary["by_priority"],
            "top_customers": summary["top_customers"],
        }
        Path(output_path).write_text(json.dumps(payload, indent=2), encoding="utf-8")
        self.logger.info("Exported report to %s", output_path)
        return payload
