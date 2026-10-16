# Task-Scoped Authorization for LLM Database Agents

A minimal database agent: prompt → model-generated SQL → global safety checks → SQLite.

## Layout

```text
src/
  cli/
    cli.py                 # Command-line entry point
  agents/
    agent.py               # Model calls and SQL tool loop
  database/
    database.py            # Seed data and schema discovery
    executor.py            # SQL safety, guard checks, and execution
  guards/
    user_guard.py          # User permissions
    task_guard.py          # Task permissions
    user_task_guard.py     # Permission intersection
  evaluation/
    evaluate.py            # Small SQL correctness checks
    run_leon_benchmark.py  # Leon scenarios across four defenses
configs/                   # Policies
benchmarks/                # Experiment fixtures
tests/                    # Offline tests
data/                     # Generated database
docs/                     # Usage and design guides
requirements.txt           # Third-party dependencies
```

## Quick start

Run from the repository root:

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python src/cli/cli.py --init-db  # First time only; refuses to replace an existing database
python src/cli/cli.py --task ticket_triage --user maintainer --prompt "How many open tickets are there?"
python src/cli/cli.py --task ticket_triage --user maintainer
```

```sh
python -m unittest discover -s tests -v
python src/evaluation/evaluate.py --user maintainer
```

See [the usage guide](docs/basic-agent.md) for model settings and SQL restrictions.

For a file-by-file explanation, see [the code walkthrough](docs/code-walkthrough.md).

For role user permissions and the updated commands, see [the user guard guide](docs/user-guard.md).

Task selection is explicit through `--task` and stays locked for the session.
Automatic classification code is retained but is not called by CLI or evaluation. To enforce both guards:

```sh
python src/cli/cli.py --task ticket_triage --user maintainer --defense user_task
```

All four defense modes require `--user` and `--task`. See [the task guide](docs/task-guard.md).

Combined permissions are derived from both existing policies. See [the intersection guide](docs/user-task-guard.md) for the analyst + ticket_triage example and its permission matrix.

The CLI now supports repeated SQL tool calls and a final answer. See [multi-step agent and Leon reproduction](docs/multi-step-agent.md).
