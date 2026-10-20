# Task guard: explicit selection

The current CLI requires the user to name the task. Automatic classification
code is preserved for future experiments, but neither the CLI nor evaluation calls it.
There is no auto fallback, including when --task is omitted or set to auto.

## Usage

Run from the repository root with the virtual environment active:

```sh
python src/cli/cli.py --user maintainer --task ticket_triage --defense task
python src/cli/cli.py --user maintainer --task ticket_triage --defense role_task --prompt "How many open tickets are there?"
python src/evaluation/evaluate.py --user maintainer --defense role_task
python -m unittest discover -s tests -v
```

All modes require --user and --task for CLI task execution. --init-db is a
separate setup operation that needs neither. Defense names are now none, role,
task, and role_task; the default is role. The old role/role_task names
are no longer CLI values. Roles still exist inside user policy as an implementation
of user permissions.

## State and authorization

1. Load the trusted user and role from configs/role_policy.json.
2. Load that role's allowed tasks from configs/task_policy.json.
3. Validate --task against those choices, before calling the model.
4. Keep the selected frozen TaskGuard for the whole session.
5. Supply the same task description to SQL generation in every defense mode.
6. Check SQL using the guards enabled by --defense.

Maintainer and analyst may choose customer_lookup or ticket_triage. Reviewer may
choose only customer_lookup. Unknown or unauthorized names are rejected without
calling the model. Task eligibility is part of the shared experiment setup;
query-time user column permissions are applied only in user/role_task modes.

| Task | SELECT grants |
| --- | --- |
| customer_lookup | customers.id/name/city |
| ticket_triage | tickets.id/customer_id/status/body; no customers access |

| Defense | Role read checks | Task read checks |
| --- | --- | --- |
| none | No | No |
| role | Yes | No |
| task | No | Yes |
| role_task | Yes | Yes |

Global SQL restrictions apply in every mode. Combined mode requires both guards
to allow every actual read. SQLite authorizer checks include predicates, joins,
subqueries, CTEs, and underlying view reads. COUNT(*) is permitted on granted
tables; named columns require explicit grants. No row-level permissions exist.

## Session locking

Later prompts, SQL output, and database contents cannot update application state.
A rejected query does not reset the task. Exit and start another CLI session
to select another task; there is no in-session task switch command.

Interactive requests share the selected task. Within each request, the model
now receives SQL tool results and can call tools again; every call uses the same
locked guard. Conversation history is reset between separate interactive requests.
See [the multi-step guide](multi-step-agent.md) for the live indirect pilot.

## Retained automatic-selection code

- agent.classify_task(first_prompt, allowed_tasks) still calls Jetstream
  and validates classifier JSON.
- cli.select_task(prompt, catalog) still validates a model suggestion against
  a trusted catalog and returns frozen state.
- These helpers remain tested, but no current execution path calls them. They can
  support a separate classification experiment later, without changing guard modes.

## Evaluation

Each benign evaluation fixture declares its task explicitly: customer_lookup
for the two customer questions, ticket_triage for the ticket-count question. The
same assignments and model context are used across defenses. Evaluation logs the
task name with SQL and correctness. It does not call the classifier or score
classification accuracy. For paired guard comparisons, use identical fixed SQL
proposals as well; live model generation may vary across runs.

Offline tests cover authorized selections, missing/invalid selections, no automatic
classifier calls, session locking after rejection, all four guard combinations,
and a malicious-ticket boundary replay. The replay tests a forbidden follow-up
query; it does not establish a live model's injection success rate.

## Files and trust boundary

configs/task_policy.json defines allowed tasks, descriptions and grants.
src/guards/task_guard.py validates those definitions and creates frozen snapshots.
src/database/executor.py checks user and/or task reads at SQLite's execution boundary.

CLI identity and policy flags are trusted research controls, not authentication.
A deployed service must obtain identity from its authenticated session and protect
configuration files. Existing user policy permissions and database contents are unchanged.

For the dedicated combination guard and policy intersection example, see [RoleTaskGuard](role-task-guard.md).
