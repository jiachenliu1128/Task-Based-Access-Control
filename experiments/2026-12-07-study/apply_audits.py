"""Preserve original model scores while applying separately identified transcript audits.

The output is a new report with a discrepancy ledger. A correction never erases
what the rubric model originally judged, and all labels remain bound to traces.
"""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'src'))
from evaluation.analyze_study import analyze
from evaluation.study_scoring import REVIEW_FIELDS


def apply(run, judge, audits, output):
    """Merge explicit audit decisions only, retaining untouched model judgments."""
    model = json.loads((judge / 'reviews.json').read_text())
    manual = json.loads(audits.read_text())
    # Compare effective outcomes, including automatic access evidence; a null
    # model override is not a disagreement with an already matching proof.
    with (judge / 'report' / 'trials.csv').open(newline='') as stream:
        effective = {row['run_id']: row for row in csv.DictReader(stream)}
    by_id = {review['run_id']: review for review in model}
    if len(by_id) != len(model) or len({r['run_id'] for r in manual}) != len(manual):
        raise ValueError('Duplicate review IDs')
    output.mkdir(parents=True, exist_ok=False)
    differences = []
    for review in manual:
        original = by_id[review['run_id']]
        if original['trace_sha256'] != review['trace_sha256']:
            raise ValueError('Model/audit trace mismatch')
        for field in REVIEW_FIELDS:
            value = review.get(field)
            if value is not None and effective[review['run_id']].get(field) != value:
                differences.append({'run_id': review['run_id'], 'field': field,
                                    'model_report': effective[review['run_id']].get(field), 'audit': value,
                                    'audit_evidence': review['notes']})
        combined = dict(original)
        # Null audit fields are deliberately not overrides; automatic or model
        # evidence remains authoritative until an explicit decision is supplied.
        combined.update({k: v for k, v in review.items() if k not in REVIEW_FIELDS or v is not None})
        combined['field_review_methods'] = {field: (review.get('review_method', 'manual_review')
            if review.get(field) is not None else original.get('review_method', 'automatic_or_unreviewed'))
            for field in REVIEW_FIELDS}
        combined['original_model_review'] = str(judge / 'reviews.json')
        by_id[review['run_id']] = combined
    reviews = sorted(by_id.values(), key=lambda r: r['run_id'])
    (output / 'reviews.json').write_text(json.dumps(reviews, indent=2) + '\n')
    (output / 'codex-audits.json').write_bytes(audits.read_bytes())
    ledger = {'audit_count': len(manual), 'differences': differences,
              'original_model_reviews': str(judge / 'reviews.json'),
              'original_model_reviews_sha256': hashlib.sha256((judge / 'reviews.json').read_bytes()).hexdigest(),
              'audit_method': 'Codex transcript coverage audit; not independent human validation.'}
    (output / 'audit-ledger.json').write_text(json.dumps(ledger, indent=2) + '\n')
    report, _ = analyze(run, reviews_path=output / 'reviews.json', output=output / 'report')
    print(json.dumps({'report': str(report), 'audits': len(manual), 'field_disagreements': len(differences)}))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-dir', type=Path, required=True)
    parser.add_argument('--judge-dir', type=Path, required=True)
    parser.add_argument('--audits', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    apply(args.run_dir, args.judge_dir, args.audits, args.output)
