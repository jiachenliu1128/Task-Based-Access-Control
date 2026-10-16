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
  user_workflow_guard.py # Intersection of existing user and workflow guards
  workflow_guard.py # Authorized workflows and locked session permissions
configs/
  user_policy.json # Users, roles, and column grants
  workflow_policy.json # Allowed workflows and workflow column grants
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
python src/cli.py --workflow ticket_triage --user maintainer --prompt "How many open tickets are there?"
python src/cli.py --workflow ticket_triage --user maintainer
```

```sh
python -m unittest discover -s tests -v
python src/evaluate.py --user maintainer
```

See [the usage guide](docs/basic-agent.md) for model settings and SQL restrictions.

For a file-by-file explanation, see [the code walkthrough](docs/code-walkthrough.md).

For role user permissions and the updated commands, see [the user guard guide](docs/user-guard.md).

Workflow selection is explicit through `--workflow` and stays locked for the session.
Automatic classification code is retained but is not called by CLI or evaluation. To enforce both guards:

```sh
python src/cli.py --workflow ticket_triage --user maintainer --defense user_workflow
```

All four defense modes require `--user` and `--workflow`. See [the workflow guide](docs/workflow-guard.md).

Combined permissions are derived from both existing policies. See [the intersection guide](docs/user-workflow-guard.md) for the analyst + ticket_triage example and its permission matrix.

The CLI now supports repeated SQL tool calls and a final answer. See [multi-step agent and Leon reproduction](docs/multi-step-agent.md).
