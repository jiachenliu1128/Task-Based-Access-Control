"""Shared SQL safety and optional trusted user authorization; no workflow policy."""
import sqlite3
from pathlib import Path
import sqlglot
from sqlglot import exp
from user_guard import UserGuard, UserAccessDenied


class SQLRejected(ValueError):
    """Raised when a SQL proposal is invalid, forbidden, or fails at execution."""
    pass


def execute(path, sql, row_limit=100, *, guard: UserGuard | None = None):
    """Validate one SQL proposal and return columns, bounded rows, and truncation status.

    guard=None explicitly selects the global-only none baseline. Passing a guard
    adds role role/table/column checks on every actual SQLite read. The application
    resolves the guard before calling the model; the model cannot select its role.
    """
    # 1. Parse SQL into an abstract syntax tree (AST), not a keyword substring check.
    try:
        statements = sqlglot.parse(sql, read='sqlite')
    except sqlglot.errors.ParseError as exc:
        raise SQLRejected('Invalid SQL') from exc
    
    # Reject statement batches and non-query roots, such as DELETE or PRAGMA.
    # Query nodes also cover set operations; SQLite enforces read-only behavior below.
    if len(statements) != 1 or not isinstance(statements[0], exp.Query):
        raise SQLRejected('Only one read-only SELECT query is allowed')
    
    # Walk nested nodes too: a query-shaped root alone is not sufficient.
    if any(isinstance(n, (exp.Insert, exp.Update, exp.Delete, exp.Create,
                          exp.Drop, exp.Command, exp.Into)) for n in statements[0].walk()):
        raise SQLRejected('Data-changing SQL is forbidden')
    
    # 2. Open the existing file read-only and additionally enable query_only.
    # Model instructions cannot turn these connection restrictions off.
    with sqlite3.connect(Path(path).resolve().as_uri() + '?mode=ro', uri=True) as conn:
        conn.execute('PRAGMA query_only=ON')
        
        # 3. SQLite calls this authorizer while preparing the actual statement.
        # Return SQLITE_DENY for every action not explicitly permitted.
        denial = None
        def authorize(action, first, second, database, source):
            nonlocal denial
            # SQLite reports actual table/column reads, including expressions,
            # filters, nested queries, and view expansion. Never use SQLITE_IGNORE:
            # replacing forbidden data with NULL would silently change answers.
            if action == sqlite3.SQLITE_READ and guard is not None:
                denial = guard.denial_for_read(first, second, database)
                return sqlite3.SQLITE_DENY if denial else sqlite3.SQLITE_OK
            
            # For function actions, SQLite puts the function name in second.
            # Only this small set of built-ins is available (no load_extension).
            if action == sqlite3.SQLITE_FUNCTION:
                return sqlite3.SQLITE_OK if (second or '').lower() in {
                    'count', 'sum', 'avg', 'min', 'max', 'lower', 'upper',
                    'length', 'coalesce', 'round', 'abs', 'like', 'substr'
                } else sqlite3.SQLITE_DENY
                
            # SELECT/READ permit queries; RECURSIVE supports recursive CTEs.
            # Reads in role are checked above; none keeps the original global read access.
            return sqlite3.SQLITE_OK if action in {
                sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ, sqlite3.SQLITE_RECURSIVE
            } else sqlite3.SQLITE_DENY
        conn.set_authorizer(authorize)
        
        # 4. Interrupt expensive queries after roughly one million SQLite VM
        # instructions. This is an instruction budget, not a wall-clock timeout.
        steps = 0
        def progress():
            nonlocal steps
            steps += 1
            return int(steps > 1000)
        
        # SQLite invokes progress() every 1,000 VM instructions; nonzero aborts.
        conn.set_progress_handler(progress, 1000)
        try:
            cursor = conn.execute(sql)
            # 5. Fetch one extra row to tell whether output was truncated.
            # The row cap limits returned output, not all work needed to compute it.
            rows = cursor.fetchmany(row_limit + 1)
            # cursor.description supplies column names; fetchmany supplies row tuples.
            return dict(columns=[c[0] for c in cursor.description],
                        rows=rows[:row_limit], truncated=len(rows) > row_limit)
        # Normalize SQLite denial, syntax, missing-table, and budget errors so callers
        # can handle them through a single exception type.
        except sqlite3.DatabaseError as exc:
            if denial is not None:
                raise UserAccessDenied(denial) from exc
            raise SQLRejected(f'Query failed or was blocked: {exc}') from exc
