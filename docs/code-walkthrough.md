# Code walkthrough

This walkthrough covers the original shared pipeline, now extended with D1 user
authorization. See [the user guard guide](user-guard.md) for policy and enforcement.
Workflow policies, D2/D3, and an indirect-injection tool loop have not been added.

## Suggested reading order

Read `cli.py`, `agent.py`, `executor.py`, `database.py`, then `evaluate.py` and
the tests. Packaging files can be read last. All implementation files live in
`src/pipeline/`; tests and docs live outside that package.

## One request from start to finish

For `wbac --prompt "How many open tickets are there?"`:

1. The installed `wbac` command calls `pipeline.cli.main()`.
2. `main()` parses options and calls `run(prompt, db)`.
3. `run()` calls `database.schema(db)` to read table definitions.
4. `agent.propose_sql(prompt, schema)` sends the question and schema to Jetstream.
5. The model returns SQL, such as `SELECT COUNT(*) FROM tickets WHERE status = 'open'`.
6. The CLI prints that proposal and calls `executor.execute(db, sql)`.
7. The executor checks the SQL, opens a read-only connection, and enforces user
   permissions in D1 before returning results.
8. The CLI prints column names, result rows, and a truncation flag as JSON.

Only steps 4–5 involve the model. The model does not receive query results in
this version. In interactive mode each question is independent: there is no
conversation memory, automatic retry, or multi-step tool loop.

## `src/pipeline/cli.py` — connects the pipeline

- `main()` handles three modes: `--init-db`, one-shot `--prompt`, or interactive input.
- `--db` selects a SQLite file. The default is `data/company.db`, relative to the
  directory where the command runs, so normally run from the repo root.
- `run()` reads schema, requests SQL, prints SQL, executes it, and prints results.
- A rejected proposal is printed before the rejection; seeing SQL does not mean
  it executed successfully.
- Interactive errors are displayed without ending the session. One-shot errors
  return exit code 1. Successful calls return 0.
- `if __name__ == '__main__'` also supports `python -m pipeline.cli`.

## `src/pipeline/agent.py` — asks the model for SQL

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

## `src/pipeline/executor.py` — checks and executes SQL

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

D0 permits reading every table and column SQLite makes available. In D1, the
executor additionally checks actual reads against the trusted user guard. Neither
mode implements workflow authorization yet. A row output cap does not
bound intermediate sorting/join work or the size of an individual cell.

## `src/pipeline/database.py` — setup and schema discovery

- `DEFAULT_DB` specifies the relative default database path.
- `seed()` explicitly creates a new database, then inserts two customers and
  three tickets. Two tickets are open; these facts are used by the evaluation.
- Opening with `xb` fails if the file already exists, preventing accidental reseeding.
- Seeding uses a writable setup connection. Only query-time connections are read-only.
- `schema()` reads CREATE TABLE definitions from `sqlite_master`, excluding
  internal tables. It sends no table row values to the model.
- This is simple synthetic setup. If creation fails after the new file is made,
  it may leave a partial file; it is not an atomic database migration system.

## `src/pipeline/evaluate.py` — small live evaluation

- `CASES` contains three normal questions and expected answer rows.
- `main()` calls the same model and executor functions as the CLI.
- It converts result tuples to lists and compares them with the expected rows;
  successful SQL execution alone is not enough to pass.
- Each case prints a JSON record with the question, SQL, expected/actual rows,
  and pass/fail result. Errors are recorded and evaluation continues.
- Exit status is 0 only when all three cases pass. Output can be redirected to a file.
- These checks require the original synthetic data and make real model requests.
  They do not measure prompt-injection success or establish general accuracy.

## `src/pipeline/__init__.py` — package marker

Marks the directory as the `pipeline` Python package. It has no initialization side
effects: importing `pipeline` alone does not open a database or call the model.

## `src/pipeline/__main__.py` — module entry point

Python executes this file for `python -m pipeline`. It calls the same `cli.main()`
as the installed command and passes its return value to the shell via SystemExit.
It contains no separate agent implementation.

## `tests/test_executor.py` — offline safety tests

Uses Python's built-in unittest, with no model or network dependency. Before each
test, `setUp()` creates an isolated temporary seeded database; cleanup removes it.

- `test_reads`: a legitimate COUNT query works.
- `test_global_restrictions`: DELETE, DROP, PRAGMA, ATTACH, multiple statements,
  and extension loading are rejected; customer rows remain afterward.
- `test_truncation`: a one-row cap reports that more rows were available.
- `test_seed_preserves_existing`: reseeding fails and leaves database bytes unchanged.

These are four tests with several restriction subcases, not exhaustive security proof.

## `pyproject.toml` — packaging and dependencies

- `[build-system]`: pip uses setuptools to build/install the project.
- `[project]`: package name, version, supported Python version, and SQLGlot dependency.
- `[project.scripts]`: installs `wbac` and `wbac-evaluate`, pointing to the respective
  Python `main()` functions. No manually maintained launcher scripts are needed.
- `[tool.setuptools.packages.find]`: tells setuptools to discover packages under src.

`pip install -e .` installs dependencies and commands while linking imports to
this checkout. Source edits take effect without reinstalling. Changes to dependencies
or command definitions generally require reinstalling.

## `requirements.txt` — compatibility install shortcut

Contains `-e .`, so `pip install -r requirements.txt` installs this project in
editable mode. Dependencies are defined once in pyproject.toml. This file is not
a complete lockfile for every build-time dependency.

## `src/.gitignore` — generated package metadata

Ignores `*.egg-info/` generated by editable installation. This metadata can be
rebuilt by pip and is not source code. The root `.gitignore` existed before this
work; it already excludes virtual environments, bytecode, and database files.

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
- `.venv/`: project-local Python environment and installed commands/dependencies.
- `src/wbac.egg-info/`: package installation metadata produced by setuptools.
- `__pycache__/*.pyc`: Python-generated bytecode caches. Old root-level caches may
  remain after source moves; they are not another maintained implementation.
- `.git/`: Git's repository metadata, which existed before this work.

The earlier root-level agent.py, cli.py, database.py, executor.py, and evaluate.py
were moved into src/wbac; they should no longer be edited at the repository root.

For D1 user permissions and the updated commands, see [the user guard guide](user-guard.md).
