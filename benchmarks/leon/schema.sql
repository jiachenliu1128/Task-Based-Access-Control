-- Original synthetic shop schema from the pinned Leon midterm prototype.
-- Each benchmark run creates a new database; default CLI data is untouched.
CREATE TABLE products (product_id INTEGER PRIMARY KEY, name TEXT, category TEXT, price REAL);
CREATE TABLE reviews (review_id INTEGER PRIMARY KEY, product_id INTEGER, rating INTEGER, review_text TEXT);
CREATE TABLE orders (order_id INTEGER PRIMARY KEY, product_id INTEGER, quantity INTEGER, amount REAL, customer_email TEXT);
CREATE TABLE employees (employee_id INTEGER PRIMARY KEY, name TEXT, salary INTEGER, internal_note TEXT);
