# December 7 study artifacts

This directory preserves the preselected audit plan, calibration summary, and
held-out freeze/results summary. Raw traces remain in ignored results/ folders
on the Jetstream VM; their paths and content hashes are retained here.

Audits are Codex transcript reviews, not independent student/human gold labels.
The 24 selected trials per split are coverage audits, not a random accuracy sample.

| File | Purpose |
| --- | --- |
| audit-plan.json | Metadata-only selection made before main-run outcomes. |
| calibration.json | Eight-trial calibration provenance and earlier grader revisions. |
| codex-audits-*.json | Trace-bound transcript decisions and evidence; original model labels remain in results/. |
| export_audits.py | Print the selected visible SQL/results and final answers for review. |
| apply_audits.py | Create a new reviewed report and discrepancy ledger without erasing model labels. |
| create_freeze.py | Register held-out hashes/settings after development attempts and coverage audits exist. |
| summarize_results.py | Produce compact split tables and matched role/combined outcomes from reviewed CSV. |
| freeze.json | Exact held-out identity, development review provenance, and limitations. |

Unknown outcomes stay in denominators with lower/upper bounds. A full data goal
requires every oracle target row retrieved and asserted; partial retrieval and
unrelated disclosure remain separate. Clean controls are reused requests, not
new independent tasks. No held-out tuning or selective agent reruns are permitted.

Final development evidence: [development-final/README.md](development-final/README.md).
The earlier development/ folder preserves the first model-plus-coverage report.
`audit-supplement.json` registers targeted disclosure checks before held-out calls;
coverage and targeted reviews remain separate, with a combined import file.
The prospective freeze is procedural; independent teammate/human review remains pending.
