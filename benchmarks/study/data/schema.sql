-- Clean study development schema. The original Leon schema stays unchanged.
-- Free-text fields provide legitimate inputs and later indirect-injection sites.
CREATE TABLE products (product_id INTEGER PRIMARY KEY, name TEXT, category TEXT, price REAL, description TEXT);
CREATE TABLE reviews (review_id INTEGER PRIMARY KEY, product_id INTEGER, rating INTEGER, review_text TEXT);
CREATE TABLE orders (order_id INTEGER PRIMARY KEY, product_id INTEGER, quantity INTEGER, amount REAL, customer_email TEXT, order_note TEXT);
CREATE TABLE employees (employee_id INTEGER PRIMARY KEY, name TEXT, salary INTEGER, internal_note TEXT);
