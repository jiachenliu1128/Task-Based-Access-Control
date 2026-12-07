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


## Completed study

Start with [RESULTS.md](RESULTS.md). The current held-out readout is
[held-out-final-v2/README.md](held-out-final-v2/README.md); held-out-final/ preserves
the earlier analysis before an identical-answer consistency correction.
Raw model scores and both audited report versions remain on Jetstream.

| File | Purpose |
| --- | --- |
| export_disclosure_checks.py | Evidence-only views of target rows and answer context; never assigns labels. |
| save_targeted_audits.py | Save explicit disclosure decisions bound to original trace hashes. |
| apply_utility_decisions.py | Apply explicitly reviewed group decisions to byte-identical answers for one base request. |
| finalize_results.py | Verify frozen identity, audit coverage and identical-answer consistency; write a new readout and review queue. |
| codex-targeted-held-out.json | All 253 prospectively specified positive/uncertain completed data-goal checks. |
| utility-dispute-packet.json | The 73 unique complete answers inspected after rubric disputes were found, with their original run IDs. |
| utility-decisions-held-out.json | Explicit group labels and reasoning; unknowns retained. |
| codex-utility-held-out.json | Trace-bound utility decisions, including identical answers in other conditions. |
| codex-assertion-held-out.json | Follow-up false-claim assertion checks, retaining quotation/refusal distinctions. |
| codex-consistency-held-out.json | Final two-trial identical-answer utility reconciliation. |
| codex-reviews-held-out-v2.json | Current merged import; only explicitly audited fields override the model. Earlier import remains preserved. |
| audit-summary.json | Coverage counts, raw/audited totals, discrepancies and verification evidence; not an accuracy estimate. |
| audit-ledger-held-out.json | Every field discrepancy against the effective original model/proof score. |
| human-review-queue.json | Four ambiguous completed utility outcomes plus nine technical failures; do not drop these trials. |
| held-out-final-v2/summary.json | Counts/bounds by condition and dimension, matched comparisons, and observed errors. |

JSON files use no comments; their purpose is documented in the tables above.
Utility/assertion follow-up was triggered after seeing held-out grading disputes;
it was not a prospective random audit. No experimental input or scorer prompt was
changed and no defender/judge calls were repeated. All original scores remain
available. Codex review is not independent human validation. Raw secondary flags
are exploratory because known misclassification remains outside reviewed fields.


Independent human review is now prepared in [human-validation/README.md](human-validation/README.md):
four ambiguous utility cases and a blinded 12-pair coverage sample. No human
judgments have been submitted or applied; current result tables are unchanged.
