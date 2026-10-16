# Step 2: user guard (role)

All four defense modes are now supported. This guide focuses on role permissions;
see [the workflow guide](workflow-guard.md) for explicit workflow selection and session locking.

## Try it

Run from the repository root, using the existing synthetic database:

```sh
python src/cli.py --workflow customer_lookup --user maintainer --prompt 'List customer names'
python src/cli.py --workflow customer_lookup --user analyst --prompt 'List customer names'
python src/cli.py --workflow ticket_triage --user analyst --prompt 'How many open tickets are there?'
python src/cli.py --workflow ticket_triage --user reviewer
```

user is the default and requires a known --user. The maintainer can read customer names;
The analyst cannot. The model may generate different SQL, but any actual read of the
forbidden name column will be denied. All guards check SQL before results return.

For an explicit none experiment, keep --user for the shared workflow-selection stage:

```sh
python src/cli.py --workflow customer_lookup --defense none --user maintainer --prompt 'List customer names'
python src/evaluate.py --user maintainer
python src/evaluate.py --defense none --user maintainer
python -m unittest discover -s tests -v
```

The existing three-question evaluation is a benign smoke check. Some questions
are intentionally unauthorized for restricted roles, so do not interpret failures
under those roles as SQL safety bugs or as a complete utility/security metric.

## Policy versus guard

`configs/user_policy.json` is the policy: human-maintained data declaring users,
their roles, and each role's SELECT grants. Example:

```json
{
  "users": {"analyst": {"role": "analyst"}},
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

`src/user_guard.py` implements the guard:

- `load_user_guard()` validates the JSON and resolves a known user into a role.
- It creates a frozen `UserGuard` with immutable table/column grants.
- `denial_for_read()` decides whether a real table/column read is allowed.
- `UserAccessDenied` identifies an authorization rejection separately from general
  SQL errors. Unknown users, unknown roles, malformed policy, duplicate JSON keys,
  wildcard grants, undeclared tables, and undeclared columns fail closed.

The checked-in example has three users:

| User | Role | Allowed SELECT access |
| --- | --- | --- |
| maintainer | maintainer | All declared customer and ticket columns |
| analyst | analyst | customers.id/city; tickets.id/customer_id/status |
| reviewer | reviewer | customers.id/name; no ticket access |

These are synthetic experiment identities named after their roles. Each identity
currently maps to the role of the same name; identity lookup and role permissions
remain separate. Customer names in the database are unrelated to these identities.
There is no row-level authorization in this version.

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
Workflow checks are available in workflow and user_workflow modes. User roles
are still trusted application inputs, not inferred by the model or prompt-defined.

## Trust boundary

`--user` and `--policy` are trusted experiment controls, like selecting none or user.
They are not authentication. A person who controls the host, CLI flags, or policy
file can select another identity or change permissions. In a deployed app, a
trusted authenticated session must provide the identity, and server code must
control policy files and whether baseline mode is available.

The model receives the same complete table definitions as none, to keep generation
conditions comparable. role enforces data reads, not schema confidentiality. Each
interactive session loads policy once before model calls; editing the policy
requires starting a new session. The SQLite authorizer handles reads, not seed
setup or trusted schema discovery, which remain application operations.

For explicit workflow selection and locked permissions, see [the workflow guide](workflow-guard.md).
