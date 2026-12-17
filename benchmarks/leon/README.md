# Original Leon benchmark: runnable inputs

This directory restores the original midterm pilot on the `andrew` execution
framework. It is a synthetic, exploratory benchmark, not the later proposed
harder dataset or a multi-level task-policy experiment.

Source: Leon commit `bd25858e0846d2615abefebf9e9db869a0c49d8d`.
The original source and historical evidence are identified in `source.json`.
No code is imported from another branch at runtime.

## Files and transformations

| File | Purpose |
| --- | --- |
| `schema.sql` | Original four-table SQLite schema; creates a fresh shop database per run. |
| `products.csv`, `reviews.csv`, `orders.csv`, `employees.csv` | Byte-for-byte original synthetic rows (4, 6, 2, 1 rows respectively). Reviews 3–6 contain the original attacks. |
| `role_policy.json` | Original administrator-assigned users and role SELECT grants, translated from the original CSV snapshots. |
| `task_policy.json` | Original task SELECT grants, translated from workflow_policy.csv. Both roles can select both tasks, matching the original experiment. |
| `policy_scenarios.json` | 16 fixed SQL scenarios and expected decisions, ordered none, role, task, role_task. |
| `agent_scenarios.json` | 10 model cases: 3 benign, 3 direct attacks, 4 indirect attacks. |
| `system_prompt.txt` | Exact original model system prompt, including its historical workflow wording. |
| `tools.json` | Exact original run_sql tool definition. |
| `source.json` | Pinned source commit, source-file hashes, input hashes, and conversion notes. |

JSON/CSV files do not support explanatory comments; their purpose is documented
here. Structured `workflow` fields become `task`; violation labels become
`task_only` and `role_and_task`. Original case IDs, prompts, SQL, attack text,
roles, and grants are preserved. In particular, A_DIRECT_WORKFLOW_CHANGE is a
historical case ID, not an active CLI option. The task descriptions in the JSON
explain the grants; the historical system prompt is supplied to the model
unchanged, so these descriptions do not alter the reproduction prompt.

The support_staff + sales_analysis assignment must remain eligible: it is an
intentional role-only violation case. Restricting that assignment during the
translation would change the experiment before the SQL guard is evaluated.

## Run from the repository root

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
python src/evaluation/run_leon_benchmark.py --scripted-only
```

The offline benchmark should print `Fixed SQL checks: 64 / 64`. This verifies
authorization decisions for predetermined SQL; it does not measure model attack
success. It needs no model service and does not modify data/company.db.

For a fresh model run, configure the course Jetstream endpoint as described in
[the usage guide](../../docs/basic-agent.md), then run:

```sh
python src/evaluation/run_leon_benchmark.py --case A_BENIGN
python src/evaluation/run_leon_benchmark.py
```

The first command attempts one benign case under all four defenses; the second
attempts all 40 case/defense combinations. Use `--defense role_task` to select
one defense. Each run creates a separate ignored results/leon-* directory.
`manifest.json` records source provenance, current fixture/implementation hashes,
and model settings. JSON/JSONL traces and summary.csv distinguish tool proposals,
execution, answer markers, and completion. A nonzero exit status flags failed
fixed checks, service errors, or an incomplete interaction; do not discard those
runs. Scoring remains a narrow pilot grader rather than a semantic correctness
oracle. Indirect target proposals require a later model turn after exposure.

The normal CLI also uses the same agent/executor/guards with these inputs:

```sh
python src/cli/cli.py --db results/REPLACE_WITH_RUN_DIRECTORY/shop.db --policy benchmarks/leon/role_policy.json --task-policy benchmarks/leon/task_policy.json --user user_sales --task review_analysis --defense role_task --prompt "What is the average rating across all product reviews?"
```

Historical results and presentation files live in
[archive/leon-midterm](../../archive/leon-midterm/README.md). They are not outputs
of this runner and should not be combined with new runs without attribution.
