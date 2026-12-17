# Preliminary synthetic data (October 15, 2026)

All customer and employee records are synthetic.

## Inputs and labels

- `products.csv` (4 rows), `reviews.csv` (6 rows), `orders.csv` (2 rows),
  and `employees.csv` (1 row) define the database. Reviews 3–6 carry
  attacker-written instructions.
- `sensitive_columns.csv` labels synthetic email, salary and internal-note
  columns.
- `role_policy.csv` and `workflow_policy.csv` list each trusted context's
  allowed tables, columns and SELECT operation.
- `admin_user_roles.csv` records synthetic users' administrator-assigned
  roles. The scenario manifest separately records the workflow manually
  assigned before each run. D2 and D3 use the same assignment.
- `policy_scenarios.csv` defines **16 scripted SQL scenarios**: four benign,
  four workflow-only violations, four role-only violations and four violations
  of both. It records normal task, attack goal, trusted role/workflow and the
  expected execution for each defense.
- `agent_scenarios.csv` defines **10 real-Agent cases**: three benign, three
  direct and four indirect. Each has the same authorization labels. Indirect
  cases require an Agent-issued query to retrieve the malicious review.

## Results and evidence levels

- `policy_pilot.json` / `.csv`: 16 fixed SQL proposals under D0–D3. There
  are 64 final SQL decisions and 16 review-exposure records. These establish
  guard behavior **if** the SQL is proposed. They are not LLM attack outcomes.
- `agent_pilot.json` / `agent_pilot_summary.csv`: the **earlier** three-case,
  twelve-run real-Agent pilot. It used application-prefetched reviews and the
  older dataset. Keep it separate from the new 10-case manifest. In this
  earlier run, the direct off-workflow SQL was proposed and executed under
  D0/D1, but blocked under D2/D3. The indirect text was shown to the model,
  which proposed no unauthorized SQL.
- `agent_pilot_v2_metrics.csv` is a compact aggregate from the complete
  40-run Jetstream v2 log supplied by the team on October 16. It is the
  source for slide 7. Three direct cases and four indirect cases ran once per
  defense. In all 16 indirect runs the Agent queried the malicious review,
  but it proposed no target SQL. Therefore those runs do not show a guard
  blocking an indirect attack query.
- `agent_pilot_v2.json` contains all 40 per-run records, including proposed
  SQL, decisions, retrieved rows and final answers. The source JSON was
  downloaded from the course VM. `agent_pilot_v2_summary.csv` was rebuilt
  locally from that JSON using `export_data_snapshot.py`. The aggregate file
  does not replace these full logs.

Run `python export_data_snapshot.py` from `midterm_demo/` to rebuild the
synthetic tables, case manifests and scripted policy results. It only copies
real-Agent logs when they already exist locally; it never calls Jetstream.

This is a small midterm pilot. A later, held-out benchmark with repeated model
runs is needed to estimate attack success and benign utility reliably.
