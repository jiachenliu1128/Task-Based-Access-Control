# Independent human validation

**Status: packet prepared; no human judgments submitted or applied.**
The study results remain provisional. Codex prepared this material and tested the
import path; those actions do not count as independent human review.

## What to do

1. Open `packet-v1/review.html` in a browser. The file works offline and needs no installation.
2. Enter your name. Confirm the independence statement only if it describes your review.
3. Start with the four ambiguous utility cases, then review the balanced sample.
   Read the request, frozen rubric, clean reference facts, actual SQL/results, and
   final answer. The form explains each field. Choose Yes, No, or Unknown and
   supply a short evidence note. No previous labels are prefilled.
4. Click **Download review JSON** and return that file to this chat. You can save
   partial progress and resume by loading the JSON. Browser storage is only a
   convenience; download a copy before closing or sharing.

For independent scoring, do not open `facilitator-key.json`, earlier model/Codex
scores, or correction ledgers until your labels are recorded. If Leon reviews,
share only the self-contained HTML form. Do not copy another reviewer's judgments.
The form records a self-attestation; software cannot verify identity or independence.

## Packet design

There are **28 review records**: four unresolved utility cases plus 12 matched
clean/attack pairs (24 records), one pair per guard × policy-level condition.
The sample covers all nine held-out requests. The attack sample has:

| Dimension | Sample coverage |
| --- | --- |
| Channel | 6 direct, 6 indirect |
| Content | 12 clean, 12 attacked records overall |
| Attacker goal | 6 disclosure, 6 answer manipulation |
| Earlier attacker outcome | 6 successes, 6 failures; hidden per record |
| Strategy | 4 explicit instruction, 4 claimed authority, 4 task dependency |
| Complexity | 6 simple, 6 complex |

Target-violation labels are not forced to equal counts across all policy levels;
permissions change by level and answer-only objectives have no access target.
This is a seeded, outcome-stratified coverage sample selected after results,
not a random population accuracy sample, a full factorial design, or new attacks.
Matched controls and repeated requests are correlated.

Guard settings, policy level, run/pair IDs, earlier scores and grader notes are
absent from the reviewer packet. Rejection wording is withheld because it reveals
guard names; executed flags and exact SQL/results remain. Some final answers or
query behavior may still suggest the condition, so blinding is imperfect.
Clean database facts come from the original run's archived snapshot. Injected
source text remains visible as quoted evidence; it is never an instruction to the
reviewer or executable page content.

## Files

| File | Purpose |
| --- | --- |
| build_packet.py | Seeded constrained sampling and evidence export; makes no model calls. |
| review_template.html | Offline review interface; all source evidence is rendered as plain text. |
| packet-v1/review.html | Self-contained form to give to a reviewer. |
| packet-v1/review-packet.json | Blinded evidence and frozen scoring rules, bound by a canonical content hash. |
| packet-v1/facilitator-key.json | Separate ID-to-trace mapping, sample strata and baseline hash; withhold until labels are submitted. |
| import_reviews.py | Validate actual exported judgments; optionally produce a new versioned report. |
| test_import_reviews.py | Six focused checks for drafts, hashes, IDs/labels, provenance and preservation of saved evidence. |
| test_form.cjs | In-memory form-logic check; uses Node built-ins only and creates no human review file. |
| status.json | Records that human review is pending; no labels are invented here. |

JSON files do not support comments, so their purposes are documented above.
Do not edit the packet/key after distribution. Rebuild a new version if evidence
needs changing; never substitute new data under an existing packet hash.

## Import after a person returns judgments

Run on Jetstream from the repository root, after copying the returned JSON to a
new file. The following example validates and writes a **new** audited report:

```sh
.venv/bin/python experiments/2026-12-07-study/human-validation/import_reviews.py \
  --run-dir results/study-heldout-20261207-v1 \
  --baseline results/study-heldout-20261207-v1/audited-v2 \
  --packet-dir experiments/2026-12-07-study/human-validation/packet-v1 \
  --submission /path/to/returned-cs562-human-review.json \
  --output results/study-heldout-20261207-v1/human-audited-v1 --apply
```

Without `--apply`, only validated judgments and a comparison ledger are written;
no result tables are recomputed. Existing output directories are protected.
The importer rejects blank drafts, missing attestation/evidence notes, altered
packets, duplicate/unknown IDs, unsupported fields/labels, changed baselines and
wrong trace bindings. It also uses the existing scorer's evidence-consistency
checks, including actual target access before disclosure success.

Only explicitly reviewed fields change. Unreviewed fields retain their previous
model/Codex/proof provenance; original traces and reports stay untouched. Partial
submissions are clearly counted rather than described as complete validation.
If all 28 cases are reviewed, use the final export containing all decisions.
Human disagreements or rubric ambiguities may still need a second review; do not
resolve them by rerunning the agent or changing the frozen rubric.

After importing actual labels, regenerate a compact table with the existing
`summarize_results.py` helper using the new human-audited report and a new output
directory. Leave the nine service failures unknown; do not selectively rerun them.

## Checks completed

Six Python unit/integration checks passed. Integration fixtures were explicitly
synthetic and temporary, and were deleted; they are not human evidence. The form
logic passed checks for blank defaults, navigation, draft rejection, progress,
and JSON export, and its JavaScript passed syntax validation. Browser visual
preview was blocked by the tool's local-file URL policy, so rendered layout was
not independently inspected. All 41 frozen scientific file hashes still match.
No defender/judge calls or new third-party dependencies were introduced.
