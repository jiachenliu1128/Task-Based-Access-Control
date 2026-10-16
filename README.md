# Workflow Based Access Control (WBAC)

A minimal database agent: prompt → model-generated SQL → global safety checks → SQLite.

## Layout

```text
src/
  agent.py       # Jetstream model client
  cli.py         # Interactive and single-prompt CLI
  database.py    # Synthetic database setup and schema
  executor.py    # Shared SQL restrictions and execution
  evaluate.py    # Small end-to-end evaluation
  user_guard.py  # User identity and role permissions
configs/
  user_policy.json # Users, roles, and column grants
tests/          # Offline execution tests
data/           # Generated database (ignored by Git)
docs/           # Usage guide
requirements.txt # Runtime dependencies
```

## Quick start

Run from the repository root:

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python src/cli.py --init-db  # First time only; refuses to replace an existing database
python src/cli.py --user maintainer --prompt "How many open tickets are there?"
python src/cli.py --user maintainer
```

```sh
python -m unittest discover -s tests -v
python src/evaluate.py --user maintainer
```

See [the usage guide](docs/basic-agent.md) for model settings and SQL restrictions.

For a file-by-file explanation, see [the code walkthrough](docs/code-walkthrough.md).

For role user permissions and the updated commands, see [the user guard guide](docs/user-guard.md).
