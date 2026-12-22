# Database Design, SQL & ACID (B2, B3, B6)

## 1. Normalization (1NF to 3NF)

| Step | Problem Removed | Result |
| :--- | :--- | :--- |
| **1NF** | Repeating item groups (`P001:2, P002:5`) in one cell | One row per order line; every cell holds an atomic value |
| **2NF** | Partial dependencies on composite key `(order_id, product_code)` | Split into `orders` (key `order_id`), `products` (key `product_code`), `order_items` (key `order_id + product_id`) |
| **3NF** | Transitive dependencies (`city` -> `customer`, `category` -> `product`) | Extracted `customers` and `categories` tables; final 6 tables: `categories`, `customers`, `products`, `orders`, `order_items`, `users` |

## 2. SQL Command Categories

| Category | Meaning | Statements |
| :--- | :--- | :--- |
| **DDL** | Data Definition Language | `CREATE TABLE`, `ALTER TABLE`, `DROP TABLE` |
| **DML** | Data Manipulation Language | `INSERT`, `UPDATE`, `DELETE` |
| **DQL** | Data Query Language | `SELECT` |
| **DCL** | Data Control Language | `GRANT`, `REVOKE` |
| **TCL** | Transaction Control Language | `COMMIT`, `ROLLBACK` |

## 3. Index Note (B3 Q8)

Indexes (such as `idx_orders_customer` on `orders(customer_id)`) store sorted key pointers in a B-tree so SQLite can locate matching rows via `SEARCH ... USING INDEX` instead of scanning the entire table.
This significantly speeds up `JOIN`, `WHERE`, and `GROUP BY` reads on large tables.
On writes (`INSERT`, `UPDATE`, `DELETE`), indexes add a small CPU and I/O cost because the B-tree must be updated alongside the table.

## 4. ACID Properties (B6)

- **Atomicity:** In `ship_order_tx`, either every item's stock is reduced and the order becomes `Shipped`, or the whole transaction rolls back (e.g., Order 1008 keeps `P003` at 110 when `P001` fails).
- **Consistency:** `CHECK` and `FOREIGN KEY` constraints guarantee stock never goes negative and orders always reference valid customers.
- **Isolation:** Uncommitted stock reductions inside a shipping transaction are not visible to other connections until `COMMIT`.
- **Durability:** Once `COMMIT` succeeds on Order 1002, its `Shipped` status and reduced stock persist on disk even if the process exits.
