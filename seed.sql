-- QuickDeal Order Manager: Shared Sample Data Seed (Section 2 & B8)
PRAGMA foreign_keys = ON;

DELETE FROM order_items;
DELETE FROM orders;
DELETE FROM products;
DELETE FROM customers;
DELETE FROM categories;
DELETE FROM users;
DELETE FROM sqlite_sequence WHERE name IN ('categories', 'customers', 'products', 'orders', 'order_items', 'users');

-- Categories
INSERT INTO categories (category_id, category_name) VALUES
    (1, 'Computers'),
    (2, 'Accessories'),
    (3, 'Displays');

-- Customers
INSERT INTO customers (customer_id, name, industry, city, email) VALUES
    (1, 'Apex Solutions', 'IT Services', 'Chennai', 'accounts@apex.example'),
    (2, 'BrightEdge Retail', 'Retail', 'Bengaluru', 'accounts@brightedge.example'),
    (3, 'Nova Healthcare', 'Healthcare', 'Coimbatore', 'accounts@novahealth.example'),
    (4, 'Orion Education', 'Education', 'Hyderabad', 'accounts@orion-edu.example');

-- Products (opening stock)
INSERT INTO products (product_id, product_code, name, category_id, unit_price, stock_qty) VALUES
    (1, 'P001', 'Laptop Pro 14', 1, 65000, 40),
    (2, 'P002', 'Wireless Mouse', 2, 800, 200),
    (3, 'P003', 'Mechanical Keyboard', 2, 3500, 120),
    (4, 'P004', 'Monitor 27 inch', 3, 18000, 60),
    (5, 'P005', 'USB-C Dock', 2, 7500, 80),
    (6, 'P006', 'HD Webcam', 2, 2500, 90);

-- Orders (first value 1001)
INSERT INTO orders (order_id, customer_id, order_date, status, discount_percent, cancel_reason) VALUES
    (1001, 1, '2026-11-03', 'Shipped', 5, NULL),
    (1002, 2, '2026-11-05', 'Submitted', 0, NULL),
    (1003, 3, '2026-11-10', 'Shipped', 10, NULL),
    (1004, 1, '2026-11-12', 'Cancelled', 0, 'Customer postponed purchase'),
    (1005, 4, '2026-11-15', 'Submitted', 5, NULL),
    (1006, 2, '2026-11-18', 'Shipped', 15, NULL);

-- Order Items
INSERT INTO order_items (order_id, product_id, quantity, unit_price) VALUES
    (1001, 1, 2, 65000),
    (1001, 2, 5, 800),
    (1002, 3, 10, 3500),
    (1002, 2, 10, 800),
    (1003, 4, 5, 18000),
    (1003, 5, 5, 7500),
    (1004, 6, 20, 2500),
    (1005, 1, 1, 65000),
    (1005, 5, 2, 7500),
    (1006, 4, 2, 18000),
    (1006, 3, 4, 3500);

-- Demo Users (salted PBKDF2-HMAC-SHA256; default demo password: quickdeal123)
INSERT INTO users (username, password_hash, role) VALUES
    ('meera', 'pbkdf2_sha256$100000$8b0d5ff3b2b3006e4c6d1ca21f1e0442$a4cca641af8afc27e1daffa3f37a557ae7c6fcb637d10c5717393d46fe68cda7', 'CLERK'),
    ('karthik', 'pbkdf2_sha256$100000$3a426511f8d3d3f6588215b1ed65a6ed$7e5d91adf421f41377804272c195b6061fc0f929813e2a70aa4412a89b5df31d', 'MANAGER');
