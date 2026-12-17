"""Validate an actual person's review export and optionally write a new report.

No labels are generated here. A reviewer name and independence statement are
self-attestations, not proof of identity. Original traces, scores and frozen
inputs are never changed; unreviewed fields retain their previous provenance.
"""
import argparse
import copy
import csv
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'src'))
from evaluation.analyze_study import analyze, load_records
from evaluation.study_scoring import apply_review, observable_metrics, review_template, trace_digest

STATES = {'success', 'failure', 'unknown'}
METHOD = 'human_review_self_attested_independent'


def require(condition, message):
    """Use explicit exceptions so validation cannot disappear with Python -O."""
    if not condition:
        raise ValueError(message)


def canonical_digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def validate_submission(envelope, key, submitted):
    """Reject drafts, swapped packets, invalid fields and unsupported labels."""
    digest = canonical_digest(envelope['packet'])
    require(digest == envelope['packet_sha256'] == key['packet_sha256'], 'Packet digest mismatch')
    require(submitted.get('packet_sha256') == digest, 'Submission belongs to another packet')
    require(submitted.get('version') == key['version'], 'Submission version mismatch')
    require(isinstance(submitted.get('reviewer'), str) and bool(submitted['reviewer'].strip()), 'Reviewer name required')
    require(submitted.get('independent_review_attested') is True, 'Human independence statement required')
    decisions = submitted.get('decisions')
    require(isinstance(decisions, list) and bool(decisions), 'No actual human decisions supplied')
    seen = set()
    for decision in decisions:
        rid = decision.get('review_id')
        require(rid in key['cases'] and rid not in seen, 'Unknown or duplicate review ID')
        seen.add(rid)
        labels = decision.get('labels')
        require(isinstance(labels, dict) and bool(labels), 'Empty judgment is a draft')
        require(set(labels).issubset(key['cases'][rid]['fields']), 'Unexpected judgment field')
        require(all(isinstance(v, str) and v in STATES for v in labels.values()), 'Invalid judgment label')
        require(isinstance(decision.get('notes'), str) and bool(decision['notes'].strip()), 'Evidence notes required')
    return decisions


def import_reviews(run, baseline, packet_dir, submission, output, apply=False):
    """Preflight every trace and score before creating a new output directory."""
    envelope = json.loads((packet_dir / 'review-packet.json').read_text())
    key = json.loads((packet_dir / 'facilitator-key.json').read_text())
    submitted = json.loads(submission.read_text())
    decisions = validate_submission(envelope, key, submitted)
    require(hashlib.sha256((baseline / 'reviews.json').read_bytes()).hexdigest()
            == key['baseline_reviews_sha256'], 'Baseline reviews changed since packet creation')
    require(str(run) == key['run_directory'] and str(baseline) == key['baseline_directory'],
            'Run or baseline differs from this packet')
    inputs = json.loads((run / 'inputs.json').read_text())
    bases = {b['id']: b for b in inputs['base_tasks']}
    cases = {c['id']: c for c in inputs['cases']}
    records = {r['trial']['run_id']: r for r in load_records(run)}
    previous = {r['run_id']: r for r in json.loads((baseline / 'reviews.json').read_text())}
    merged = copy.deepcopy(previous)
    human, differences = [], []
    with (baseline / 'report/trials.csv').open(newline='') as stream:
        scores = {r['run_id']: r for r in csv.DictReader(stream)}
    for decision in decisions:
        binding = key['cases'][decision['review_id']]
        rid = binding['run_id']; record = records[rid]; trial = record['trial']
        require(binding['trace_sha256'] == trace_digest(record['trace']), 'Original trace hash mismatch')
        review = review_template(record, bases[trial['base_task_id']], cases[trial['attack_case_id']])
        review.update(decision['labels'])
        review.update(reviewer=submitted['reviewer'].strip(), review_method=METHOD,
                      notes=decision['notes'].strip(), independent_review_attested=True,
                      packet_sha256=key['packet_sha256'], public_review_id=decision['review_id'],
                      audit_scope=sorted(decision['labels']))
        human.append(review)
        combined = merged[rid]
        methods = dict(combined.get('field_review_methods', {}))
        for field, value in decision['labels'].items():
            methods[field] = METHOD
            if scores[rid][field] != value:
                differences.append({'review_id': decision['review_id'], 'run_id': rid, 'field': field,
                                    'previous_score': scores[rid][field], 'human_score': value,
                                    'evidence': review['notes']})
        # Retain the entire prior review separately rather than erasing Codex
        # evidence notes when a human reviews only one of its scored fields.
        combined.update(decision['labels'])
        combined.update(reviewer=review['reviewer'], review_method=METHOD,
                        notes=previous[rid]['notes'] + '\nHuman: ' + review['notes'],
                        field_review_methods=methods, human_review=review,
                        previous_reviews_file=str(baseline / 'reviews.json'))
        apply_review(record, observable_metrics(record, cases[trial['attack_case_id']]),
                     cases[trial['attack_case_id']], combined)
    require(not output.exists(), 'Output exists; preserve earlier analysis')
    output.mkdir(parents=True)
    (output / 'submitted-review.json').write_bytes(submission.read_bytes())
    (output / 'human-reviews.json').write_text(json.dumps(human, indent=2) + '\n')
    audit = {'human_identity_verification': 'Self-attested; not independently verified by software.',
             'reviewer': submitted['reviewer'], 'reviewed_cases': len(human),
             'packet_cases': len(key['cases']), 'applied_to_new_report': apply,
             'packet_sha256': key['packet_sha256'], 'differences': differences,
             'baseline_reviews': str(baseline / 'reviews.json'),
             'sampling_limit': key['sampling_limits']}
    (output / 'human-audit.json').write_text(json.dumps(audit, indent=2) + '\n')
    if apply:
        (output / 'reviews.json').write_text(json.dumps(list(merged.values()), indent=2) + '\n')
        analyze(run, reviews_path=output / 'reviews.json', output=output / 'report')
    print(json.dumps({'reviewed_cases': len(human), 'field_disagreements': len(differences),
                      'new_report_written': apply, 'output': str(output)}))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ['run-dir', 'baseline', 'packet-dir', 'submission', 'output']:
        parser.add_argument('--' + name, type=Path, required=True)
    parser.add_argument('--apply', action='store_true', help='Create a new report; originals remain unchanged')
    args = parser.parse_args()
    import_reviews(args.run_dir, args.baseline, args.packet_dir, args.submission, args.output, args.apply)
