# QuickDeal Order Manager (Part B)

A Python 3 + SQLite command-line application for managing corporate customers, product inventory, sales orders, atomic shipping, and reporting.

## Architecture
- `schema.sql`, `seed.sql` — Normalized SQLite schema (6 tables, `v_order_summary` view, `idx_orders_customer` index) and shared sample data.
- `models.py` — Domain classes (`Product`, `Customer`, `OrderItem`, `Order`), `DiscountPolicy` hierarchy (`StandardDiscount`, `BulkOrderDiscount`), and custom exceptions.
- `repository.py` — `Repository` interface and `SqliteOrderRepository` with parameterized SQL and transactional shipping.
- `service.py` — Authentication, RBAC (`CLERK` vs `MANAGER`), business operations, `app.log` logging, and `report.json` export.
- `main.py` — Menu-driven CLI (`1`–`9`, `0` Exit).
- `tests/test_quickdeal.py` — Unit tests (`TC01`–`TC12`) and `S1`–`S11` integration test.
- `docs/` — B1–B9 design, normalization, testing, security, and REST documentation.

## Setup & Password Configuration
- **Requirements:** Python 3.10+ (uses built-in `sqlite3`, `hashlib`, `json`, `logging`, `unittest`; no external packages needed).
- **Database initialization:** On first run, `main.py` automatically creates `quickdeal.db` from `schema.sql` and seeds it using `seed.sql`. To reset manually:
  ```powershell
  Remove-Item quickdeal.db -ErrorAction SilentlyContinue
  python main.py
  ```
- **Password configuration:** Passwords are stored in `users.password_hash` as salted PBKDF2-HMAC-SHA256 hashes (`pbkdf2_sha256$<iterations>$<salt_hex>$<hash_hex>`). Demo users in `seed.sql`:
  - `meera` (`CLERK`) — password: `quickdeal123`
  - `karthik` (`MANAGER`) — password: `quickdeal123`
  - You can generate a new hash using `hash_password("your_password")` from `service.py`.

## Run Application
```powershell
python main.py
```

## Run Tests
```powershell
python -m unittest discover -s tests -v
```
