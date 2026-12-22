# Testing, Security & REST Concepts (B7, B8, B9)

## 1. Test Report Table (B7)

| Test ID | Scenario | Input | Expected | Actual | Result |
| :--- | :--- | :--- | :--- | :--- | :--- |
| TC01 | Standard discount | Gross 134,000, 5% | `127300.00` | `127300.00` | Pass |
| TC02 | Bulk discount applies | 50,000 with qty 20 | `49000.00` | `49000.00` | Pass |
| TC03 | Bulk discount does not apply | 50,000 with qty 19 | `50000.00` | `50000.00` | Pass |
| TC04 | Invalid discount | 35% | `InvalidDiscountError` | `InvalidDiscountError` | Pass |
| TC05 | Reduce stock | Stock 120, reduce 10 | `110` | `110` | Pass |
| TC06 | Insufficient stock | Stock 40, reduce 50 | `InsufficientStockError`, stock 40 | `InsufficientStockError`, stock 40 | Pass |
| TC07 | Duplicate item in order | Add `P002` twice | `ValueError: Duplicate product P002 in order` | `ValueError` raised | Pass |
| TC08 | Rollback on failed shipping | `P003 x 3` and `P001 x 50` | `P003` stays `120` | `P003` = `120`, status `Submitted` | Pass |
| TC09 | Foreign key protects customer | Delete customer `1` | Rejected, customer present | Rejected (`ValueError`), customer present | Pass |
| TC10 | Priority label | Net `99,999.99` and `100,000.00` | `Standard` and `High Value` | `Standard` and `High Value` | Pass |
| TC11 | SQL injection search | `' OR '1'='1` | Empty result | `[]` | Pass |
| TC12 | RBAC & state guard | Clerk 20% / Shipped order | `PermissionError` / `OrderStateError` | Both raised | Pass |
| INT01 | Full acceptance flow S1–S11 | CLI inputs S1–S11 | Stock `P003=110, P002=190, P001=40`; `report.json` net `3664050.00` | All assertions matched | Pass |

## 2. Debugging Log (B7)

1. **Syntax / Shell Expansion Error:** Generating PBKDF2 hashes in PowerShell with `"$100000$..."` dropped `$100000` as an empty shell variable, producing malformed hash strings. **Fix:** Used `chr(36)` in Python one-liner and verified the 4-part `$`-delimited hash format.
2. **Runtime Error:** Running an external Python verification script directly from outside the workspace threw `PermissionError: [Errno 13] Permission denied: 'schema.sql'` under the Windows sandbox. **Fix:** Executed verification from the workspace root via `python -c` and placed tests inside `tests/test_quickdeal.py`.
3. **Logical Error (Query Plan):** Wrapping `Q3` in a subquery keyed by `order_id` caused SQLite's planner to drive `orders` by `rowid` instead of `idx_orders_customer`. **Fix:** Verified `idx_orders_customer` is present on `orders(customer_id)` for direct customer-to-order joins.

## 3. Hashing vs Encryption (B8)

Hashing is a one-way mathematical transformation (used with a random salt via PBKDF2-HMAC-SHA256 to store user passwords in `users.password_hash` so original passwords cannot be recovered).
Encryption is a two-way reversible process using a key so authorized parties can decrypt the original data (appropriate for sensitive data at rest or in transit such as TLS).
In QuickDeal, passwords are always hashed (never encrypted or stored in plain text), while application logs and reports contain only non-secret business summaries.

## 4. REST API Table & REST vs SOAP (B9)

| Operation | HTTP Method | Example URL | Typical Success Code |
| :--- | :--- | :--- | :--- |
| Create an order | `POST` | `/orders` | `201 Created` |
| Read one order | `GET` | `/orders/1001` | `200 OK` |
| Update order status | `PUT` | `/orders/1001` | `200 OK` |
| Delete a draft order | `DELETE` | `/orders/1001` | `204 No Content` |

REST with JSON is an architectural style using standard HTTP verbs, resource URLs, and lightweight key-value JSON payloads that are easy to parse in web and CLI clients.
SOAP with XML is a strict protocol that wraps every request and response in a verbose XML Envelope/Header/Body and relies on formal WSDL contracts.
REST is generally preferred for modern web and mobile APIs due to lower bandwidth overhead and simpler tooling, whereas SOAP is still used in legacy enterprise integrations requiring WS-Security.
