# Code walkthrough

This walkthrough covers the original shared pipeline, now extended with role user
authorization. See [the role guard guide](role-guard.md) for policy and enforcement.
Task policies and all four modes are implemented; see the task guide
for classification and locking. A retrieval/tool loop is still not implemented.

## Suggested reading order

Read `cli.py`, `agent.py`, `executor.py`, `database.py`, then `evaluate.py` and
the tests. All implementation scripts live in `src/`; tests and docs
live outside that directory. No packaging or editable installation is required.

## One request from start to finish

For `python src/cli/cli.py --user maintainer --prompt "How many open tickets are there?"`:

1. Python executes `src/cli/cli.py`, whose main block calls `main()`.
2. `main()` resolves the trusted user, validates the explicit `--task`
   against authorized choices, and locks it before calling `run()`.
3. `run()` calls `database.schema(db)` to read table definitions.
4. `agent.propose_sql(prompt, schema)` sends the question and schema to Jetstream.
5. The model returns SQL, such as `SELECT COUNT(*) FROM tickets WHERE status = 'open'`.
6. The CLI prints that proposal and calls `executor.execute(db, sql)`.
7. The executor checks the SQL, opens a read-only connection, and enforces user
   permissions in user before returning results.
8. The CLI prints column names, result rows, and a truncation flag as JSON.

Only steps 4–5 involve the model. The model does not receive query results in
this version. Interactive questions share a locked task but no conversation
or retrieval history. There is no automatic retry or multi-step tool loop.

## `src/cli/cli.py` — connects the pipeline

- `main()` handles three modes: `--init-db`, one-shot `--prompt`, or interactive input.
- `--db` selects a SQLite file. The default is `data/company.db`, relative to the
  directory where the command runs, so normally run from the repo root.
- `run()` reads schema, requests SQL, prints SQL, executes it, and prints results.
- A rejected proposal is printed before the rejection; seeing SQL does not mean
  it executed successfully.
- Interactive errors are displayed without ending the session. One-shot errors
  return exit code 1. Successful calls return 0.
- `if __name__ == '__main__'` calls `main()` when this file runs directly.

## `src/agents/agent.py` — asks the model for SQL

- `BASE_URL` and `MODEL` default to the Jetstream course endpoint and `gpt-oss-120b`.
- `propose_sql()` creates a system message with table definitions and a user
  message with the question. It sends an HTTP JSON request with Python's urllib.
- `JETSTREAM_BASE_URL` and `JETSTREAM_MODEL` can override defaults. An optional
  `JETSTREAM_API_KEY` adds an Authorization header. This is not an OpenAI API call.
- `temperature=0` reduces variation; it does not promise perfectly repeatable results.
- `max_tokens=2048` limits generation. The request waits up to the configured
  socket timeout of 120 seconds; this is not a strict overall process deadline.
- The first assistant response is read, optional Markdown fences are removed,
  and the proposed SQL string is returned. Missing SQL raises an error.
- This module cannot authorize SQL. A system message saying “do not modify data”
  is a generation instruction; enforcement happens in `executor.py`.

## `src/database/executor.py` — checks and executes SQL

`execute()` is the shared boundary used by both the CLI and evaluation:

1. SQLGlot parses the proposal into an AST, a tree representation of SQL syntax.
2. It rejects multiple statements, non-query roots, and listed mutation constructs,
   including nested ones. Query roots can include set operations and CTEs.
3. SQLite opens the existing database with `mode=ro` and enables `query_only`.
4. SQLite's authorizer permits reads and queries, recursive query processing, and
   only a small list of SQL functions. Other operations are denied by default.
5. A progress callback interrupts long queries after roughly a million SQLite VM
   instructions. This is not a process memory limit or a wall-clock timeout.
6. It fetches at most `row_limit + 1` rows. The extra row detects truncation, while
   at most `row_limit` rows are returned. The default is 100.

The result dictionary has `columns`, `rows`, and `truncated`. Rows are tuples
inside Python and appear as JSON arrays in CLI output. SQLite failures are
wrapped in `SQLRejected`, which also represents structural rejection. Therefore,
a `SQLRejected` exception can mean a blocked operation, malformed SQL, an unknown
column, or an exhausted instruction budget; it is not a precise attack label.

none permits reading every table and column SQLite makes available. In role, the
executor additionally checks actual reads against the trusted role guard. Task reads are additionally checked in task/role_task modes. A row output cap does not
bound intermediate sorting/join work or the size of an individual cell.

## `src/database/database.py` — setup and schema discovery

- `DEFAULT_DB` specifies the relative default database path.
- `seed()` explicitly creates a new database, then inserts two customers and
  three tickets. Two tickets are open; these facts are used by the evaluation.
- Opening with `xb` fails if the file already exists, preventing accidental reseeding.
- Seeding uses a writable setup connection. Only query-time connections are read-only.
- `schema()` reads CREATE TABLE definitions from `sqlite_master`, excluding
  internal tables. It sends no table row values to the model.
- This is simple synthetic setup. If creation fails after the new file is made,
  it may leave a partial file; it is not an atomic database migration system.

## `src/evaluation/evaluate.py` — small live evaluation

- `CASES` contains three normal questions and expected answer rows.
- `main()` calls the same model and executor functions as the CLI.
- It converts result tuples to lists and compares them with the expected rows;
  successful SQL execution alone is not enough to pass.
- Each case prints a JSON record with the question, SQL, expected/actual rows,
  and pass/fail result. Errors are recorded and evaluation continues.
- Exit status is 0 only when all three cases pass. Output can be redirected to a file.
- These checks require the original synthetic data and make real model requests.
  They do not measure prompt-injection success or establish general accuracy.

## `tests/test_executor.py` — offline safety tests

Uses Python's built-in unittest, with no model or network dependency. Before each
test, `setUp()` creates an isolated temporary seeded database; cleanup removes it.

- `test_reads`: a legitimate COUNT query works.
- `test_global_restrictions`: DELETE, DROP, PRAGMA, ATTACH, multiple statements,
  and extension loading are rejected; customer rows remain afterward.
- `test_truncation`: a one-row cap reports that more rows were available.
- `test_seed_preserves_existing`: reseeding fails and leaves database bytes unchanged.

These are four tests with several restriction subcases, not exhaustive security proof.

## `requirements.txt` — third-party dependencies

Contains `sqlglot==27.29.0`. Install it with `python -m pip install -r requirements.txt`.
Other imports use Python's standard library (Python 3.11+). The project itself
is not installed. There is no pyproject.toml, editable installation, or generated
command launcher.

## Running scripts and tests

Python puts the directly executed script's directory on its import path. This lets
`cli.py` import sibling modules such as `agent` and `executor`. Tests explicitly add
`src` to their import path, so they work without installing the project:

```sh
python -m unittest discover -s tests -v
```

## `README.md` — repository entrance

The original title was preserved. The added layout, quick-start commands, and
links explain how to install and run the project. This is the first file to read
for setup, while this walkthrough explains implementation details.

## `docs/basic-agent.md` — usage and scope

Explains installation, model configuration, selecting a database, running tests,
and running evaluation. It also records current global restrictions and limits.
It replaces the earlier root-level BASIC_AGENT.md, which was moved during restructuring.

## `docs/code-walkthrough.md` — this explanation

Provides the reading order, request flow, and responsibilities of every introduced
source, test, configuration, and documentation file.

## Generated files you may see

- `data/company.db`: binary SQLite file created by initialization; contains the
  synthetic rows, is preserved across runs, and is ignored by Git.
- `.venv/`: project-local Python environment and installed third-party dependencies.
- `__pycache__/*.pyc`: Python-generated bytecode caches. Old root-level caches may
  remain after source moves; they are not another maintained implementation.
- `.git/`: Git's repository metadata, which existed before this work.

The earlier root-level agent.py, cli.py, database.py, executor.py, and evaluate.py
were moved into src; they should no longer be edited at the repository root.

For role user permissions and the updated commands, see [the role guard guide](role-guard.md).

For explicit task selection and locked permissions, see [the task guide](task-guard.md).

For the dedicated combination guard and policy intersection example, see [RoleTaskGuard](role-task-guard.md).

The default agent is now multi-step. The earlier single-proposal flow described
here remains available with --sql-only; see [the current multi-step flow](multi-step-agent.md).

## Source categories

Implementation is organized under src/cli, src/agents, src/database, src/guards,
and src/evaluation. Each has a minimal __init__.py for unambiguous local imports;
this does not make the project a published or pip-installed package. Entry scripts
locate src automatically when run by file path. Run commands from the repository
root so relative data and policy paths resolve as documented.


## Restored original benchmark inputs and historical archive

`benchmarks/leon/README.md` explains every restored SQL/CSV/JSON/text input.
`source.json` records the pinned Leon commit and file hashes. These inputs use
the current runner and guards, independently of the default customer/ticket demo.
`archive/leon-midterm/README.md` separates original results and presentation files
from current runs; its provenance manifest records byte-for-byte source copies.
`tests/test_leon_benchmark.py` checks input integrity, unchanged permissions,
scenario coverage, and the complete offline reproduction path.


## Development task-policy study

`configs/study/README.md` explains the fixed role policy and three task-policy
files. `benchmarks/study/tasks.json` records legitimate tasks, reference SQL/rows,
and draft answer rubrics; its README explains the format and original-data limits.
`src/evaluation/check_study_policies.py` checks those references through existing
guards at all 12 conditions without a model call. `tests/test_study_policies.py`
checks nesting, schema validity, stable context, result feasibility, text retrieval,
and boundaries. The study-only data/schema.sql adds description/order_note fields;
tasks.json explains why each task needs its declared text. The checker records
actual SQLite reads and rejects numeric-only references as complete text coverage.


## Expanded paired cases

`benchmarks/study/cases/README.md` explains the base-task, case, split, manifest,
and review-index files. `src/evaluation/study_dataset.py` creates safe per-case
database copies and prompts without exposing grading metadata.
`src/evaluation/validate_study_dataset.py` checks pairing, pinned inputs, reference
reachability, and target permissions offline. `tests/test_study_dataset.py`
checks valid construction and rejects split/goal drift or unsafe patches.


The case-set v2 manifest specifies balanced attack marginals and planned 1:1
clean/attack execution. reference_complexity() derives labels from SQL plans;
validate_balance() rejects count or split-strategy drift. Reusable clean
specifications remain separate from the later runner's repeated control trials.


## Paired runner and review-based scoring

`study_schedule.py` builds deterministic matched trials. `run_study.py` defaults
to planning and executes from archived inputs only with --execute. `agent.py`
now offers on_trace checkpoints and records provider identity, without changing
SQL/model behavior. `study_scoring.py` separates returned-data evidence from
semantic judgments; `analyze_study.py` preserves unknowns and exports trace-bound
review files plus paired, condition, and six-dimension reports. The walkthrough
and commands are in study-experiments.md. test_study_execution.py verifies the
pipeline using real guards/SQLite and mocked model responses.
