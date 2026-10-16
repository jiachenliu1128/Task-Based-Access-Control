# Workflow Based Access Control (WBAC)

A minimal database agent: prompt → model-generated SQL → global safety checks → SQLite.

## Layout

```text
src/pipeline/
  agent.py       # Jetstream model client
  cli.py         # Interactive and single-prompt CLI
  database.py    # Synthetic database setup and schema
  executor.py    # Shared SQL restrictions and execution
  evaluate.py    # Small end-to-end evaluation
tests/          # Offline execution tests
data/           # Generated database (ignored by Git)
docs/           # Usage guide
pyproject.toml  # Package, dependencies, and CLI entry points
```

## Quick start

Run from the repository root:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -e .
.venv/bin/wbac --init-db  # First time only; refuses to replace an existing database
.venv/bin/wbac --user alice --prompt "How many open tickets are there?"
.venv/bin/wbac --user alice
```

```sh
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/wbac-evaluate --user alice
```

See [the usage guide](docs/basic-agent.md) for model settings and SQL restrictions.

For a file-by-file explanation, see [the code walkthrough](docs/code-walkthrough.md).

For D1 user permissions and the updated commands, see [the user guard guide](docs/user-guard.md).
