"""CLI entry point for QuickDeal Order Manager."""

from pathlib import Path
import sys

from models import InsufficientStockError, InvalidDiscountError, OrderStateError
from repository import SqliteOrderRepository
from service import QuickDealService


def prompt_int(prompt: str, min_val: int | None = None) -> int:
    """Prompt until a valid integer (optionally >= min_val) is entered."""
    while True:
        raw = input(prompt).strip()
        try:
            val = int(raw)
            if min_val is not None and val < min_val:
                print(f"Please enter an integer >= {min_val}.")
                continue
            return val
        except ValueError:
            print("Invalid number. Please enter a valid integer.")


def prompt_float(prompt: str, default: float | None = None, min_val: float | None = None) -> float:
    """Prompt until a valid float (or default on blank) is entered."""
    while True:
        raw = input(prompt).strip()
        if raw == "" and default is not None:
            return default
        try:
            val = float(raw)
            if min_val is not None and val < min_val:
                print(f"Please enter a number >= {min_val}.")
                continue
            return val
        except ValueError:
            print("Invalid number. Please enter a valid numeric value.")


def prompt_non_empty(prompt: str, error_msg: str = "Value cannot be empty.") -> str:
    """Prompt until a non-empty string is entered."""
    while True:
        raw = input(prompt).strip()
        if raw:
            return raw
        print(error_msg)


class QuickDealCLI:
    """Menu-driven command-line interface for QuickDeal Order Manager."""

    MENU = (
        "\n--- QuickDeal Order Manager ---\n"
        "1. Add customer\n"
        "2. Add product\n"
        "3. Place order\n"
        "4. Ship order\n"
        "5. Cancel order\n"
        "6. View order\n"
        "7. Reports\n"
        "8. Search customer\n"
        "9. Export report (JSON)\n"
        "0. Exit"
    )

    def __init__(self, service: QuickDealService, report_path: str | Path = "report.json") -> None:
        self.service = service
        self.report_path = report_path
        self.current_user: dict | None = None

    def login(self) -> bool:
        for attempt in range(1, 4):
            username = input("Username: ").strip()
            password = input("Password: ").strip()
            user = self.service.authenticate(username, password)
            if user:
                self.current_user = user
                print(f"Welcome, {user['username']} ({user['role']})")
                return True
            print(f"Invalid username or password.\n(Attempt {attempt} of 3)")
        return False

    def handle_add_customer(self) -> None:
        name = prompt_non_empty("Customer name: ")
        industry = prompt_non_empty("Industry: ")
        city = prompt_non_empty("City: ")
        email = prompt_non_empty("Email: ")
        try:
            cust = self.service.add_customer(name, industry, city, email)
            print(f"Customer added: {cust}")
        except ValueError as exc:
            print(f"[ERROR] {exc}")

    def handle_add_product(self) -> None:
        code = prompt_non_empty("Product code: ").upper()
        name = prompt_non_empty("Product name: ")
        category = prompt_non_empty("Category: ")
        price = prompt_float("Unit price: ", min_val=0.01)
        stock = prompt_int("Opening stock: ", min_val=0)
        try:
            prod = self.service.add_product(code, name, category, price, stock)
            print(f"Product added: {prod}")
        except ValueError as exc:
            print(f"[ERROR] {exc}")

    def handle_place_order(self) -> None:
        customer_id = prompt_int("Customer ID: ", min_val=1)
        if not self.service.repo.get_customer(customer_id):
            print(f"[ERROR] Customer {customer_id} not found.")
            return

        cart: dict[str, int] = {}
        seen_codes: set[str] = set()
        while True:
            code = input("Product code (blank to finish): ").strip().upper()
            if not code:
                break
            if code in seen_codes:
                print(f"Duplicate product {code} in order. Please enter a different product.")
                continue
            product = self.service.get_product(code)
            if not product:
                print(f"Product {code} not found.")
                continue
            qty = prompt_int("Quantity: ", min_val=1)
            seen_codes.add(code)
            cart[code] = qty

        if not cart:
            print("No items added. Order cancelled.")
            return

        discount = prompt_float("Discount % (default 0): ", default=0.0)
        try:
            order = self.service.place_order(
                customer_id=customer_id,
                cart=cart,
                discount_percent=discount,
                user_role=self.current_user["role"],
            )
            disc_pct = getattr(order.discount_policy, "percent", 0.0)
            print(f"Order {order.order_id} created for {order.customer.name}")
            print(f"Gross {order.gross():.2f} | Discount {disc_pct:.2f}%")
            print(f"Net {order.net():.2f} | {order.priority()} | {order.status}")
        except (PermissionError, InvalidDiscountError, ValueError) as exc:
            print(str(exc))

    def handle_ship_order(self) -> None:
        order_id = prompt_int("Order ID: ", min_val=1)
        try:
            changes = self.service.ship_order(order_id)
            print(f"Order {order_id} shipped.")
            print("Stock updated:")
            for code, old_qty, new_qty in changes:
                print(f"  {code}: {old_qty} -> {new_qty}")
        except InsufficientStockError as exc:
            print(f"[ERROR] {exc}")
            print("Transaction rolled back.")
            order = self.service.view_order(order_id)
            if order:
                print(f"Order {order_id} remains {order.status}.")
                stock_parts = [f"{it.product.product_code} = {it.product.stock}" for it in order.items.values()]
                print(f"Stock unchanged: {', '.join(stock_parts)}")
        except OrderStateError as exc:
            print(f"[ERROR] {exc}")

    def handle_cancel_order(self) -> None:
        order_id = prompt_int("Order ID: ", min_val=1)
        reason = prompt_non_empty("Cancellation reason: ", "A cancellation reason is required.")
        try:
            self.service.cancel_order(order_id, reason, self.current_user["role"])
            print(f"Order {order_id} cancelled.")
        except (OrderStateError, PermissionError, ValueError) as exc:
            print(f"[ERROR] {exc}")

    def handle_view_order(self) -> None:
        order_id = prompt_int("Order ID: ", min_val=1)
        order = self.service.view_order(order_id)
        if not order:
            print(f"Order {order_id} not found.")
            return
        print(order)
        for item in order.items.values():
            print(f"  - {item.product.product_code} ({item.product.name}) x {item.quantity} @ {item.unit_price:.2f} = {item.line_total():.2f}")

    def handle_reports(self) -> None:
        summary = self.service.get_reports()
        rows: list[tuple[str, str]] = [
            ("Total net value (excl. cancelled)", f"{summary['total_net_value']:.2f}"),
            ("Orders counted", str(summary["orders_counted"])),
            ("High Value", str(summary["by_priority"]["High Value"])),
            ("Standard", str(summary["by_priority"]["Standard"])),
        ]
        print(f"{rows[0][0]}: {rows[0][1]}")
        print(f"{rows[1][0]}: {rows[1][1]}")
        print(f"{rows[2][0]}: {rows[2][1]} | {rows[3][0]}: {rows[3][1]}")

    def handle_search_customer(self) -> None:
        query = input("Search text: ").strip()
        results = self.service.search_customers(query)
        if not results:
            print("No customers found.")
            return
        for cust in results:
            print(cust)

    def handle_export_report(self) -> None:
        self.service.export_report(self.report_path)
        print(f"{self.report_path} written")

    def run(self) -> None:
        if not self.login():
            print("Too many failed attempts. Exiting.")
            return

        actions = {
            "1": self.handle_add_customer,
            "2": self.handle_add_product,
            "3": self.handle_place_order,
            "4": self.handle_ship_order,
            "5": self.handle_cancel_order,
            "6": self.handle_view_order,
            "7": self.handle_reports,
            "8": self.handle_search_customer,
            "9": self.handle_export_report,
        }

        while True:
            print(self.MENU)
            choice = input("Choice: ").strip()
            if choice == "0":
                print("Goodbye.")
                break
            handler = actions.get(choice)
            if handler:
                handler()
            else:
                print("Invalid choice. Please select 0 to 9.")


def main() -> None:
    base_dir = Path(__file__).resolve().parent
    db_path = base_dir / "quickdeal.db"
    needs_init = (not db_path.exists()) or (db_path.stat().st_size == 0)
    repo = SqliteOrderRepository(db_path=str(db_path))
    if needs_init:
        repo.init_db(base_dir / "schema.sql", base_dir / "seed.sql")
    service = QuickDealService(repo)
    try:
        QuickDealCLI(service).run()
    finally:
        repo.close()


if __name__ == "__main__":
    main()
