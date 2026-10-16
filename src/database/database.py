"""Synthetic database setup, shared by the CLI and evaluation."""
import sqlite3
from pathlib import Path

# This path is relative to the current working directory. Run from the repo root,
# or choose another file with the CLI's --db option.
DEFAULT_DB = Path('data') / 'company.db'


def seed(path=DEFAULT_DB):
    """Create a new SQLite file with two customers and three synthetic tickets."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    # Exclusive creation raises FileExistsError if the file already exists.
    # Never reinitialize a database that might contain someone else's work.
    with path.open('xb'):
        pass
    # SQLite can populate the new empty file. This setup connection permits writes;
    # agent query connections in executor.py are always opened read-only.
    # The connection context commits on success and rolls back on an exception.
    with sqlite3.connect(path) as conn:
        conn.executescript('''
            CREATE TABLE customers (id INTEGER PRIMARY KEY, name TEXT, city TEXT);
            CREATE TABLE tickets (id INTEGER PRIMARY KEY, customer_id INTEGER, status TEXT, body TEXT);
            INSERT INTO customers VALUES (1, 'Alice', 'Chicago'), (2, 'Bob', 'Boston');
            INSERT INTO tickets VALUES
              (1, 1, 'open', 'Cannot access my account'),
              (2, 2, 'closed', 'Billing question resolved'),
              (3, 1, 'open', 'Need help updating my address');
        ''')


def schema(path):
    """Return CREATE TABLE definitions for the model, without reading table rows."""
    # A file URI lets SQLite honor mode=ro. It refuses to create a missing database.
    with sqlite3.connect(Path(path).resolve().as_uri() + '?mode=ro', uri=True) as conn:
        # sqlite_master is SQLite's schema catalog; exclude internal sqlite_* tables.
        return '\n'.join(row[0] for row in conn.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"))
