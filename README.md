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
    role_guard.py          # Role permissions
    task_guard.py          # Task permissions
    role_task_guard.py     # Permission intersection
  evaluation/
    evaluate.py            # Small SQL correctness checks
    run_leon_benchmark.py  # Leon scenarios across four defenses
configs/                   # Default customer/ticket policies
benchmarks/leon/           # Versioned shop benchmark inputs
archive/leon-midterm/      # Original data, logs, and latest midterm presentation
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

For role user permissions and the updated commands, see [the role guard guide](docs/role-guard.md).

Task selection is explicit through `--task` and stays locked for the session.
Automatic classification code is retained but is not called by CLI or evaluation. To enforce both guards:

```sh
python src/cli/cli.py --task ticket_triage --user maintainer --defense role_task
```

All four defense modes require `--user` and `--task`. See [the task guide](docs/task-guard.md).

Combined permissions are derived from both existing policies. See [the intersection guide](docs/role-task-guard.md) for the analyst + ticket_triage example and its permission matrix.

The CLI now supports repeated SQL tool calls and a final answer. See [multi-step agent and Leon reproduction](docs/multi-step-agent.md).


## Reproduce the original midterm benchmark

The default CLI uses the small customer/ticket demo. The separate synthetic shop
benchmark uses the same agent, SQL executor, and guards with its own versioned
inputs; no checkout of Leon's branch is needed.

```sh
# Offline: 16 fixed SQL scenarios × 4 defenses; expected 64 / 64.
python src/evaluation/run_leon_benchmark.py --scripted-only

# Live course model: one benign case × 4 defenses, then the full 40-run pilot.
python src/evaluation/run_leon_benchmark.py --case A_BENIGN
python src/evaluation/run_leon_benchmark.py
```

See [benchmark inputs and reproduction](benchmarks/leon/README.md) for setup,
file explanations, model configuration, and score limitations. Fixed-SQL checks
establish enforcement correctness, not model attack success. Live runs require
an accessible model endpoint. New outputs are saved under ignored results/;
their manifests record fixture and implementation hashes.

[Original Leon midterm evidence](archive/leon-midterm/README.md) is archived
separately, with source commit and file hashes. Original logs, terminology, and
the latest v10 presentation are preserved as historical material. They are not
new results from this branch. The harder attacks and multi-level task-policy
experiments discussed for the final project are not yet part of this dataset.


## Research protocol

[Experimental design and metrics](docs/experiment-design.md) defines the three
research questions, controlled comparisons, nested task-policy levels, dataset
construction rules, and outcome denominators. Its implementation-status table
separates the restored pilot from work required for the final study. The protocol
describes the final evaluation; paired attack cases are authored, while final scoring
and model evaluation remain pending.


## Development study policies

[Task definitions and reference checks](benchmarks/study/README.md) and
[policy justification](configs/study/README.md) define three legitimate task
families requiring review text, product descriptions, and order notes, with nested
G1–G3 policies. They use a separate clean study seed and the same agent/guards; the
original benchmark stays unchanged. Check reference-query feasibility offline:

```sh
python src/evaluation/check_study_policies.py
```

These are development policies pending teammate review. Reference-query checks
are not model utility scores or final attack results.


## Expanded paired dataset

[The study case set](benchmarks/study/cases/README.md) contains 12 legitimate
requests with 12 reusable clean controls and 48 balanced direct/indirect attacks, grouped into
explicit development/held-out families. The fixed policies are unchanged.
Review the short case_index.csv before final evaluation. Validate without models:

```sh
python src/evaluation/validate_study_dataset.py
```

Balance counts and the planned 1:1 clean/attack execution are documented in the
case-set README. These are construction checks, not ASR results. Final model scoring and scheduling
remain to be implemented; held-out cases have not been used for model tuning.


## Run and score paired experiments

[Study execution and review](docs/study-experiments.md) explains dry runs, fresh
matched controls, trace checkpoints, safe resume, and goal-specific manual scoring.

```sh
# Full schedule only: 3,456 trials, no model calls.
python src/evaluation/run_study.py --split all
```

Execution requires --execute and defaults to development cases. Narrative outcomes
remain unknown until rubric review; incomplete reviews are not final ASR results.
