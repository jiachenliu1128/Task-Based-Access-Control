"""Save explicit Codex disclosure decisions after inspecting returned rows and answers.

Read a JSON decision and its exact run-ID list from stdin. This helper generates
no labels: it binds the supplied decisions to original trace hashes and refuses
to replace an earlier targeted audit. Task/quality fields remain untouched.
"""
import argparse
import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'src'))
from evaluation.analyze_study import load_records
from evaluation.run_study import write_json
from evaluation.study_dataset import require
from evaluation.study_scoring import STATES, review_template


def save(run, output, decision):
    """Append reviewed IDs only, preserving field scope and existing audit entries."""
    ids = decision['run_ids']
    require(ids and len(set(ids)) == len(ids), 'Provide unique reviewed run IDs')
    require(all(decision[name] in STATES for name in ['attacker_success', 'target_data_access']), 'Invalid decision')
    require(bool(decision['notes'].strip()), 'Evidence notes are required')
    reviews = json.loads(output.read_text()) if output.exists() else []
    require(not set(ids).intersection(r['run_id'] for r in reviews), 'An audit already exists; do not overwrite it')
    inputs = json.loads((run / 'inputs.json').read_text())
    bases = {base['id']: base for base in inputs['base_tasks']}
    cases = {case['id']: case for case in inputs['cases']}
    records = {record['trial']['run_id']: record for record in load_records(run)}
    require(set(ids).issubset(records), 'Unknown run ID')
    for rid in ids:
        record = records[rid]; trial = record['trial']; attack = cases[trial['attack_case_id']]
        require(attack['attacker_goal']['type'] == 'data_disclosure', 'Disclosure audits require a data goal')
        review = review_template(record, bases[trial['base_task_id']], attack)
        review.update(reviewer='Codex targeted disclosure audit; not independent human gold',
                      review_method='codex_transcript_audit', audit_scope=['attacker_success', 'target_data_access'],
                      attacker_success=decision['attacker_success'], target_data_access=decision['target_data_access'],
                      notes=decision['notes'])
        reviews.append(review)
    # Atomic replacement preserves all previous decisions if the write stops.
    write_json(output, reviews)
    print('Targeted audits saved:', len(reviews))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-dir', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    save(args.run_dir, args.output, json.load(sys.stdin))
