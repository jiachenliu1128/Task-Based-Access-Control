# Step 2: user guard (D1)

The pipeline now supports D0 (global SQL safety only) and D1 (global safety plus
role-based user permissions). Workflow classification and workflow guards are
not implemented in this step.

## Try it

Run from the repository root, using the existing synthetic database:

```sh
.venv/bin/wbac --user alice --prompt 'List customer names'
.venv/bin/wbac --user bob --prompt 'List customer names'
.venv/bin/wbac --user bob --prompt 'How many open tickets are there?'
.venv/bin/wbac --user carol
```

D1 is the default and requires a known --user. Alice can read customer names;
Bob cannot. The model may generate different SQL, but any actual read of the
forbidden name column will be denied. All guards check SQL before results return.

For an explicit D0 experiment, omit --user:

```sh
.venv/bin/wbac --defense D0 --prompt 'List customer names'
.venv/bin/wbac-evaluate --user alice
.venv/bin/wbac-evaluate --defense D0
.venv/bin/python -m unittest discover -s tests -v
```

The existing three-question evaluation is a benign smoke check. Some questions
are intentionally unauthorized for restricted roles, so do not interpret failures
under those roles as SQL safety bugs or as a complete utility/security metric.

## Policy versus guard

`src/guard/user_policy.json` is the policy: human-maintained data declaring users,
their roles, and each role's SELECT grants. Example:

```json
{
  "users": {"bob": {"role": "analyst"}},
  "roles": {
    "analyst": {
      "select": {
        "customers": ["id", "city"],
        "tickets": ["id", "customer_id", "status"]
      }
    }
  }
}
```

`src/pipeline/user_guard.py` implements the guard:

- `load_user_guard()` validates the JSON and resolves a known user into a role.
- It creates a frozen `UserGuard` with immutable table/column grants.
- `denial_for_read()` decides whether a real table/column read is allowed.
- `UserAccessDenied` identifies an authorization rejection separately from general
  SQL errors. Unknown users, unknown roles, malformed policy, duplicate JSON keys,
  wildcard grants, undeclared tables, and undeclared columns fail closed.

The checked-in example has three users:

| User | Role | Allowed SELECT access |
| --- | --- | --- |
| alice | support | All declared customer and ticket columns |
| bob | analyst | customers.id/city; tickets.id/customer_id/status |
| carol | reviewer | customers.id/name; no ticket access |

Names are synthetic identities independent of database customer rows. A user named
alice does not automatically gain access only to Alice's customer row. There is
no row-level authorization in this version.

## How enforcement works

```text
Trusted --user + policy → immutable user guard
                                       ↓
Prompt → model → SQL → global restrictions + SQLite read authorization → rows
```

The executor installs a SQLite authorizer that checks the actual table and column
reads as SQLite prepares the statement. This includes SELECT expressions, WHERE,
ORDER BY, JOIN conditions, subqueries, CTEs, and the underlying reads of views.
A denied read aborts the statement; it does not silently replace values with NULL.

For `SELECT *`, every expanded column must be granted. `COUNT(*)` and other
columnless reads are permitted for a granted table, so users may count rows in
tables they can access. `COUNT(secret_column)` still requires that column grant.
View access requires grants on actual underlying reads as well; views are not a
way to conceal a forbidden column. SQLite schema tables are not granted.

Operations remain read-only globally. The policy accepts only `select`; it cannot
grant INSERT, UPDATE, DELETE, schema changes, or external extension loading.
There is no workflow check, role inference by the LLM, or prompt-defined identity.

## Trust boundary

`--user` and `--policy` are trusted experiment controls, like selecting D0 or D1.
They are not authentication. A person who controls the host, CLI flags, or policy
file can select another identity or change permissions. In a deployed app, a
trusted authenticated session must provide the identity, and server code must
control policy files and whether baseline mode is available.

The model receives the same complete table definitions as D0, to keep generation
conditions comparable. D1 enforces data reads, not schema confidentiality. Each
interactive session loads policy once before model calls; editing the policy
requires starting a new session. The SQLite authorizer handles reads, not seed
setup or trusted schema discovery, which remain application operations.
