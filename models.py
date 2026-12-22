"""Domain models, discount policies, and custom exceptions for QuickDeal Order Manager."""

from abc import ABC, abstractmethod


class InsufficientStockError(Exception):
    """Raised when a product does not have enough stock to fulfil an order."""


class InvalidDiscountError(Exception):
    """Raised when a discount percentage is outside the allowed 0 to 30 range."""


class OrderStateError(Exception):
    """Raised when an order state transition is invalid."""


class DiscountPolicy(ABC):
    """Abstract base class for order discount calculation."""

    @abstractmethod
    def net_amount(self, gross: float, total_qty: int) -> float:
        """Return net amount after applying discount."""


class StandardDiscount(DiscountPolicy):
    """Applies a flat percentage discount between 0 and 30%."""

    def __init__(self, percent: float = 0.0) -> None:
        if percent < 0 or percent > 30:
            raise InvalidDiscountError("Discount must be between 0 and 30 percent.")
        self.percent = float(percent)

    def net_amount(self, gross: float, total_qty: int = 0) -> float:
        return round(gross * (1 - self.percent / 100.0), 2)


class BulkOrderDiscount(StandardDiscount):
    """Applies standard discount plus an extra discount when total quantity >= min_qty."""

    def __init__(self, percent: float = 0.0, min_qty: int = 20, extra: float = 2.0) -> None:
        super().__init__(percent)
        self.min_qty = min_qty
        self.extra = float(extra)

    def net_amount(self, gross: float, total_qty: int = 0) -> float:
        effective = self.percent + (self.extra if total_qty >= self.min_qty else 0.0)
        if effective > 30:
            effective = 30.0
        return round(gross * (1 - effective / 100.0), 2)


class Product:
    """Represents a catalog product with encapsulated stock management."""

    def __init__(
        self,
        product_code: str,
        name: str,
        category: str,
        unit_price: float,
        stock: int = 0,
        product_id: int | None = None,
        category_id: int | None = None,
    ) -> None:
        if unit_price <= 0:
            raise ValueError("Unit price must be greater than zero.")
        if stock < 0:
            raise ValueError("Stock cannot be negative.")
        self.product_id = product_id
        self.category_id = category_id
        self.product_code = product_code.strip().upper()
        self.name = name.strip()
        self.category = category.strip()
        self.unit_price = float(unit_price)
        self._stock = int(stock)

    @property
    def stock(self) -> int:
        return self._stock

    def reduce_stock(self, qty: int) -> int:
        if qty <= 0:
            raise ValueError("Quantity must be greater than zero.")
        if qty > self._stock:
            raise InsufficientStockError(
                f"Insufficient stock for {self.name}. Available: {self._stock}, Requested: {qty}"
            )
        self._stock -= qty
        return self._stock

    def __str__(self) -> str:
        return f"{self.product_code} | {self.name} ({self.category}) | {self.unit_price:.2f} | Stock: {self._stock}"


class Customer:
    """Represents a corporate customer."""

    def __init__(
        self,
        name: str,
        industry: str,
        city: str,
        email: str,
        customer_id: int | None = None,
    ) -> None:
        if not name or not name.strip():
            raise ValueError("Customer name is required.")
        if "@" not in email:
            raise ValueError("Invalid email address: must contain '@'.")
        self.customer_id = customer_id
        self.name = name.strip()
        self.industry = industry.strip()
        self.city = city.strip()
        self.email = email.strip()

    def __str__(self) -> str:
        cid = self.customer_id if self.customer_id is not None else "-"
        return f"{cid} | {self.name} | {self.industry} | {self.city}"


class OrderItem:
    """Represents a single line item in an order."""

    def __init__(self, product: Product, quantity: int, unit_price: float | None = None) -> None:
        if quantity <= 0:
            raise ValueError("Quantity must be greater than zero.")
        self.product = product
        self.quantity = int(quantity)
        self.unit_price = float(unit_price if unit_price is not None else product.unit_price)

    def line_total(self) -> float:
        return round(self.quantity * self.unit_price, 2)


class Order:
    """Represents a customer sales order composed of OrderItems and a DiscountPolicy."""

    VALID_STATUSES = ("Draft", "Submitted", "Approved", "Shipped", "Cancelled")

    def __init__(
        self,
        customer: Customer,
        discount_policy: DiscountPolicy | None = None,
        order_id: int | None = None,
        order_date: str = "",
        status: str = "Draft",
        cancel_reason: str | None = None,
    ) -> None:
        if status not in self.VALID_STATUSES:
            raise OrderStateError(f"Invalid status: {status}")
        self.order_id = order_id
        self.customer = customer
        self.discount_policy = discount_policy or StandardDiscount(0)
        self.order_date = order_date
        self.status = status
        self.cancel_reason = cancel_reason
        self.items: dict[str, OrderItem] = {}

    def add_item(self, product: Product, qty: int = 1) -> None:
        if product.product_code in self.items:
            raise ValueError(f"Duplicate product {product.product_code} in order")
        self.items[product.product_code] = OrderItem(product, qty)

    def total_quantity(self) -> int:
        return sum(item.quantity for item in self.items.values())

    def gross(self) -> float:
        return round(sum(item.line_total() for item in self.items.values()), 2)

    def net(self) -> float:
        return self.discount_policy.net_amount(self.gross(), self.total_quantity())

    def priority(self) -> str:
        return "High Value" if self.net() >= 100000 else "Standard"

    def __str__(self) -> str:
        oid = self.order_id if self.order_id is not None else "NEW"
        return (
            f"Order {oid} ({self.customer.name}) | {self.status} | "
            f"Gross {self.gross():.2f} | Net {self.net():.2f} | {self.priority()}"
        )
