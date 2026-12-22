# Requirements, Architecture & SDLC (B1)

## 1. Requirements

**Scope:** QuickDeal Order Manager is a Python 3 + SQLite CLI application for QuickDeal Electronics to manage corporate customers, product inventory, sales orders, shipping, cancellations, and sales reporting.

**Users:**
- **CLERK (`meera`):** Add customers/products, place orders (discount up to 10%), ship/cancel non-approved orders, view orders, search customers, run/export reports.
- **MANAGER (`karthik`):** All Clerk capabilities plus approving/placing discounts > 10% (up to 30%) and cancelling `Approved` orders.

**Functional Requirements:**
1. Authenticate users with salted password hashes and enforce a 3-attempt login limit.
2. Enforce role-based access control (RBAC) for discounts > 10% and cancelling `Approved` orders.
3. Maintain normalized records for categories, customers, products, orders, order items, and users.
4. Prevent duplicate product codes within a single order and enforce positive quantities.
5. Calculate order gross, net (after discount), and priority (`High Value` if net >= 100,000, else `Standard`).
6. Ship orders atomically: reduce stock for all items or roll back completely if any item lacks stock.
7. Require a non-empty reason to cancel an order and block cancellation of `Shipped` orders.
8. Search customers safely, display summary reports (excluding `Cancelled` orders), and export `report.json`.

**Non-Functional Requirements:**
- **Reliability:** Atomic transactions for shipping; foreign key and check constraints prevent corrupt data.
- **Security:** Parameterized SQL prevents SQL injection; PBKDF2-HMAC-SHA256 salted password hashing; RBAC enforcement.
- **Performance:** Indexed foreign keys (`idx_orders_customer`) and `v_order_summary` view keep reporting queries fast.

## 2. ER Diagram

```mermaid
erDiagram
    categories ||--o{ products : contains
    customers ||--o{ orders : places
    orders ||--o{ order_items : has
    products ||--o{ order_items : appears_in
    users {
        int user_id PK
        string username UK
        string password_hash
        string role
    }
```

## 3. Three-Tier Architecture

```mermaid
flowchart TD
    P["Presentation Tier: main.py (CLI Menu)"] --> B["Business Logic Tier: service.py & models.py"]
    B --> D["Data Access Tier: repository.py (SqliteOrderRepository)"]
    D --> DB[("Database Tier: SQLite (quickdeal.db)")]
```

## 4. SDLC Table

| Phase | Artefact Produced |
| :--- | :--- |
| Requirements | Functional & non-functional specification, user roles (`CLERK`, `MANAGER`) |
| Analysis | ER diagram, 1NF–3NF normalization, business rules R1–R8 |
| Design | `schema.sql`, three-tier architecture, OOP class hierarchy (`models.py`) |
| Development | `repository.py`, `service.py`, `main.py`, `seed.sql` |
| Testing | `tests/test_quickdeal.py` (12 unit tests + S1–S11 integration test) |
| Deployment | `README.md`, `.gitignore`, local Git repository (`main` & `feature/discount-policy`) |
| Maintenance | `app.log` audit trail, modular repository interface for future DB/API swap |

## 5. Technology Note

Python 3 was chosen for its readability, built-in `sqlite3`/`hashlib`/`unittest` standard library, and rapid CLI development.
Python is an interpreted language (compiled to bytecode at runtime by CPython), whereas languages like C++ or Rust compile directly to native machine code ahead of time.
In this application, the **frontend** is the terminal CLI (`main.py`), while the **backend** consists of the service/domain layers (`service.py`, `models.py`), repository (`repository.py`), and SQLite database.
