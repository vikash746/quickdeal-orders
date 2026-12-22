"""Repository interface and SQLite implementation for QuickDeal Order Manager."""

from abc import ABC, abstractmethod
from pathlib import Path
import sqlite3

from models import (
    Customer,
    InsufficientStockError,
    Order,
    OrderStateError,
    Product,
    StandardDiscount,
)


class Repository(ABC):
    """Abstract repository interface for orders."""

    @abstractmethod
    def add(self, order: Order) -> int:
        """Persist a new order and return its generated ID."""

    @abstractmethod
    def get(self, order_id: int) -> Order | None:
        """Fetch an order by ID, or None if not found."""

    @abstractmethod
    def update(self, order: Order) -> None:
        """Update an existing order."""

    @abstractmethod
    def delete(self, order_id: int) -> int:
        """Delete an order by ID and return affected row count."""


class SqliteOrderRepository(Repository):
    """SQLite-backed repository using parameterized queries and explicit transactions."""

    def __init__(self, conn: sqlite3.Connection | None = None, db_path: str = "quickdeal.db") -> None:
        if conn is not None:
            self.conn = conn
            self._owns_conn = False
        else:
            self.conn = sqlite3.connect(db_path)
            self._owns_conn = True
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")

    def close(self) -> None:
        if self._owns_conn:
            self.conn.close()

    def init_db(self, schema_path: str | Path = "schema.sql", seed_path: str | Path | None = "seed.sql") -> None:
        schema_sql = Path(schema_path).read_text(encoding="utf-8")
        self.conn.executescript(schema_sql)
        if seed_path is not None:
            seed_sql = Path(seed_path).read_text(encoding="utf-8")
            self.conn.executescript(seed_sql)
        self.conn.execute("PRAGMA foreign_keys = ON")

    # --- Users / Auth ---
    def get_user_by_username(self, username: str) -> dict | None:
        row = self.conn.execute(
            "SELECT user_id, username, password_hash, role FROM users WHERE username = ?",
            (username,),
        ).fetchone()
        return dict(row) if row else None

    # --- Customers ---
    def add_customer(self, customer: Customer) -> int:
        with self.conn:
            cur = self.conn.execute(
                "INSERT INTO customers (name, industry, city, email) VALUES (?, ?, ?, ?)",
                (customer.name, customer.industry, customer.city, customer.email),
            )
            customer.customer_id = cur.lastrowid
            return cur.lastrowid

    def get_customer(self, customer_id: int) -> Customer | None:
        row = self.conn.execute(
            "SELECT customer_id, name, industry, city, email FROM customers WHERE customer_id = ?",
            (customer_id,),
        ).fetchone()
        if not row:
            return None
        return Customer(
            customer_id=row["customer_id"],
            name=row["name"],
            industry=row["industry"] or "",
            city=row["city"] or "",
            email=row["email"],
        )

    def search_customers(self, query_text: str) -> list[Customer]:
        pattern = f"%{query_text}%"
        rows = self.conn.execute(
            """
            SELECT customer_id, name, industry, city, email
            FROM customers
            WHERE name LIKE ? OR industry LIKE ? OR city LIKE ?
            ORDER BY customer_id
            """,
            (pattern, pattern, pattern),
        ).fetchall()
        return [
            Customer(
                customer_id=r["customer_id"],
                name=r["name"],
                industry=r["industry"] or "",
                city=r["city"] or "",
                email=r["email"],
            )
            for r in rows
        ]

    def delete_customer(self, customer_id: int) -> int:
        with self.conn:
            cur = self.conn.execute("DELETE FROM customers WHERE customer_id = ?", (customer_id,))
            return cur.rowcount

    # --- Products ---
    def get_or_create_category(self, category_name: str) -> int:
        row = self.conn.execute(
            "SELECT category_id FROM categories WHERE category_name = ?",
            (category_name,),
        ).fetchone()
        if row:
            return row["category_id"]
        with self.conn:
            cur = self.conn.execute(
                "INSERT INTO categories (category_name) VALUES (?)",
                (category_name,),
            )
            return cur.lastrowid

    def add_product(self, product: Product) -> int:
        cat_id = product.category_id or self.get_or_create_category(product.category)
        with self.conn:
            cur = self.conn.execute(
                """
                INSERT INTO products (product_code, name, category_id, unit_price, stock_qty)
                VALUES (?, ?, ?, ?, ?)
                """,
                (product.product_code, product.name, cat_id, product.unit_price, product.stock),
            )
            product.product_id = cur.lastrowid
            product.category_id = cat_id
            return cur.lastrowid

    def get_product_by_code(self, product_code: str) -> Product | None:
        row = self.conn.execute(
            """
            SELECT p.product_id, p.product_code, p.name, c.category_name, p.category_id, p.unit_price, p.stock_qty
            FROM products p
            JOIN categories c ON c.category_id = p.category_id
            WHERE p.product_code = ?
            """,
            (product_code.strip().upper(),),
        ).fetchone()
        if not row:
            return None
        return Product(
            product_id=row["product_id"],
            product_code=row["product_code"],
            name=row["name"],
            category=row["category_name"],
            category_id=row["category_id"],
            unit_price=row["unit_price"],
            stock=row["stock_qty"],
        )

    def list_products(self) -> list[Product]:
        rows = self.conn.execute(
            """
            SELECT p.product_id, p.product_code, p.name, c.category_name, p.category_id, p.unit_price, p.stock_qty
            FROM products p
            JOIN categories c ON c.category_id = p.category_id
            ORDER BY p.product_code
            """
        ).fetchall()
        return [
            Product(
                product_id=r["product_id"],
                product_code=r["product_code"],
                name=r["name"],
                category=r["category_name"],
                category_id=r["category_id"],
                unit_price=r["unit_price"],
                stock=r["stock_qty"],
            )
            for r in rows
        ]

    # --- Orders (Repository interface) ---
    def add(self, order: Order) -> int:
        discount_pct = getattr(order.discount_policy, "percent", 0.0)
        with self.conn:
            cur = self.conn.execute(
                """
                INSERT INTO orders (customer_id, order_date, status, discount_percent, cancel_reason)
                VALUES (?, ?, ?, ?, ?)
                """,
                (order.customer.customer_id, order.order_date, order.status, discount_pct, order.cancel_reason),
            )
            order_id = cur.lastrowid
            order.order_id = order_id
            for item in order.items.values():
                self.conn.execute(
                    """
                    INSERT INTO order_items (order_id, product_id, quantity, unit_price)
                    VALUES (?, ?, ?, ?)
                    """,
                    (order_id, item.product.product_id, item.quantity, item.unit_price),
                )
            return order_id

    def get(self, order_id: int) -> Order | None:
        row = self.conn.execute(
            """
            SELECT order_id, customer_id, order_date, status, discount_percent, cancel_reason
            FROM orders WHERE order_id = ?
            """,
            (order_id,),
        ).fetchone()
        if not row:
            return None

        customer = self.get_customer(row["customer_id"])
        order = Order(
            order_id=row["order_id"],
            customer=customer,
            discount_policy=StandardDiscount(row["discount_percent"]),
            order_date=row["order_date"],
            status=row["status"],
            cancel_reason=row["cancel_reason"],
        )

        item_rows = self.conn.execute(
            """
            SELECT oi.quantity, oi.unit_price, p.product_id, p.product_code, p.name, c.category_name, p.category_id, p.stock_qty
            FROM order_items oi
            JOIN products p ON p.product_id = oi.product_id
            JOIN categories c ON c.category_id = p.category_id
            WHERE oi.order_id = ?
            ORDER BY oi.item_id
            """,
            (order_id,),
        ).fetchall()
        for ir in item_rows:
            prod = Product(
                product_id=ir["product_id"],
                product_code=ir["product_code"],
                name=ir["name"],
                category=ir["category_name"],
                category_id=ir["category_id"],
                unit_price=ir["unit_price"],
                stock=ir["stock_qty"],
            )
            order.add_item(prod, ir["quantity"])
        return order

    def update(self, order: Order) -> None:
        discount_pct = getattr(order.discount_policy, "percent", 0.0)
        with self.conn:
            self.conn.execute(
                """
                UPDATE orders
                SET status = ?, discount_percent = ?, cancel_reason = ?
                WHERE order_id = ?
                """,
                (order.status, discount_pct, order.cancel_reason, order.order_id),
            )

    def delete(self, order_id: int) -> int:
        with self.conn:
            self.conn.execute("DELETE FROM order_items WHERE order_id = ?", (order_id,))
            cur = self.conn.execute("DELETE FROM orders WHERE order_id = ?", (order_id,))
            return cur.rowcount

    # --- Transactional Shipping (R6) ---
    def ship_order_tx(self, order_id: int) -> list[tuple[str, int, int]]:
        """Atomically reduce stock for all items and mark order Shipped.
        Returns list of (product_code, old_stock, new_stock) tuples.
        Rolls back all stock updates if any item fails.
        """
        cur = self.conn.cursor()
        try:
            cur.execute("BEGIN")
            order_row = cur.execute(
                "SELECT status FROM orders WHERE order_id = ?",
                (order_id,),
            ).fetchone()
            if not order_row:
                raise OrderStateError(f"Order {order_id} not found.")
            status = order_row["status"]
            if status == "Shipped":
                raise OrderStateError(f"Order {order_id} is already Shipped.")
            if status == "Cancelled":
                raise OrderStateError(f"Order {order_id} is Cancelled and cannot be shipped.")

            items = cur.execute(
                """
                SELECT oi.product_id, oi.quantity, p.product_code, p.name, p.stock_qty
                FROM order_items oi
                JOIN products p ON p.product_id = oi.product_id
                WHERE oi.order_id = ?
                ORDER BY oi.item_id
                """,
                (order_id,),
            ).fetchall()

            if not items:
                raise OrderStateError(f"Order {order_id} has no items.")

            changes: list[tuple[str, int, int]] = []
            for item in items:
                available = item["stock_qty"]
                requested = item["quantity"]
                if requested > available:
                    raise InsufficientStockError(
                        f"Insufficient stock for {item['name']}. Available: {available}, Requested: {requested}"
                    )
                new_stock = available - requested
                cur.execute(
                    "UPDATE products SET stock_qty = ? WHERE product_id = ?",
                    (new_stock, item["product_id"]),
                )
                changes.append((item["product_code"], available, new_stock))

            cur.execute("UPDATE orders SET status = ? WHERE order_id = ?", ("Shipped", order_id))
            self.conn.commit()
            return changes
        except Exception:
            self.conn.rollback()
            raise

    # --- Reporting ---
    def get_report_summary(self) -> dict:
        row = self.conn.execute(
            """
            SELECT
                COUNT(*) AS orders_counted,
                ROUND(COALESCE(SUM(net_amount), 0), 2) AS total_net_value,
                SUM(CASE WHEN priority = 'High Value' THEN 1 ELSE 0 END) AS high_value_count,
                SUM(CASE WHEN priority = 'Standard' THEN 1 ELSE 0 END) AS standard_count
            FROM v_order_summary
            WHERE status != ?
            """,
            ("Cancelled",),
        ).fetchone()

        top_rows = self.conn.execute(
            """
            SELECT customer_name AS customer, ROUND(SUM(net_amount), 2) AS net_value
            FROM v_order_summary
            WHERE status != ?
            GROUP BY customer_name
            ORDER BY net_value DESC
            LIMIT 3
            """,
            ("Cancelled",),
        ).fetchall()

        return {
            "orders_counted": row["orders_counted"],
            "total_net_value": float(row["total_net_value"]),
            "by_priority": {
                "High Value": row["high_value_count"] or 0,
                "Standard": row["standard_count"] or 0,
            },
            "top_customers": [
                {"customer": r["customer"], "net_value": float(r["net_value"])}
                for r in top_rows
            ],
        }
