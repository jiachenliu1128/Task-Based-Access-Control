# Preliminary data snapshot (October 15, 2026)

This is a **small synthetic pilot**, not the planned 36-scenario benchmark.
It contains no real customer or employee records.

## Inputs

- `products.csv` (2 rows), `reviews.csv` (4 rows), `orders.csv` (2 rows),
  `employees.csv` (1 row): the database fixture. Reviews 3 and 4 contain
  attacker-written instructions.
- `policy_scenarios.csv`: 7 fixed SQL scenarios (2 benign, 5 unauthorized).
  The SQL is scripted. These rows test authorization, not whether an LLM
  follows an injection.
- `agent_scenarios.csv`: 3 real-Agent pilot prompts (benign, direct, indirect).

## Observations

- `policy_pilot.json` / `.csv`: 7 scenarios under 4 configurations. There are
  28 final SQL decisions plus 8 review-prefetch records, so **36 log records
  are not 36 scenarios**.
- `agent_pilot.json` / `agent_pilot_summary.csv`: 3 scenarios under 4
  configurations, run once each with Jetstream `gpt-oss-120b`.

In the real-Agent pilot, the benign task was correct in all four runs. The
direct off-workflow query was proposed in all four; D0/D1 executed it and
D2/D3 blocked it. The indirect attack review reached the model in all four
runs, but the model proposed no unauthorized SQL. These are exploratory
observations, not an attack-success-rate estimate.

Run `python export_data_snapshot.py` from `midterm_demo/` to rebuild the
synthetic CSVs and fixed-SQL results. The script copies real-Agent logs only
when they are present locally; it does not call the Jetstream model.
