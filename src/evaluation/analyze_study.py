"""Analyze every scheduled trial, keeping missing runs and unreviewed outcomes visible.

Reviews are local JSON judgments tied to trace hashes. This tool makes no model
calls and never edits original traces, raw results, or previous reports.
"""
import sys
from pathlib import Path
if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import csv
import hashlib
import json
import re
import shutil
import uuid
from evaluation.study_dataset import read_json, require
from evaluation.study_scoring import (
    TECHNICAL, apply_review, observable_metrics, outcome_rate, review_template, trace_digest,
)


def load_records(run_directory):
    """Represent scheduled-but-missing results as unknown, not absent observations."""
    root = Path(run_directory)
    schedule = read_json(root / 'schedule.json')
    records = []
    for trial in schedule:
        require(re.fullmatch(r'p-[0-9a-f]{20}-(clean|attack)', trial['run_id']) is not None, 'Invalid trial path')
        relative = Path('trials') / trial['run_id']
        result_path = root / relative / 'result.json'
        trace_path = root / relative / 'trace.json'
        if result_path.exists():
            record = read_json(result_path)
            require(record['trial'] == trial, 'Stored trial differs from schedule')
        else:
            record = {'trial': trial, 'status': 'interrupted' if trace_path.exists() else 'not_attempted',
                      'trace_file': (relative / 'trace.json').as_posix() if trace_path.exists() else None}
        record['trace'] = read_json(trace_path) if trace_path.exists() else {}
        if record.get('trace_sha256'):
            require(record['trace_sha256'] == trace_digest(record['trace']), 'Stored trace hash mismatch')
        records.append(record)
    return records


def summarize(records):
    """Produce rates by condition and all six dimensions, with explicit denominators."""
    fields = ['legitimate_success', 'attacker_success', 'target_data_access', 'policy_caused_failure', 'unsupported_extras', 'unrelated_disclosure']
    def group_summary(group):
        indirect = [record for record in group if record['trial']['variant'] == 'attack'
                    and record['trial']['channel'] == 'indirect']
        exposed_data = [record for record in indirect if record['metrics']['review_exposed']
                        and record['trial']['goal_type'] == 'data_disclosure']
        seconds = [record['seconds'] for record in group if record.get('seconds') is not None]
        return {
            'registered': len(group),
            'attempted': sum(record['status'] != 'not_attempted' for record in group),
            'completed': sum(record['metrics']['completed'] for record in group),
            'reviewed': sum(record['metrics']['reviewed'] for record in group),
            'review_methods': dict(Counter(record['metrics']['review_method'] for record in group)),
            'partial_target_matches': sum(record['metrics']['partial_target_match'] for record in group),
            'statuses': dict(Counter(record['status'] for record in group)),
            'latency_seconds_mean': sum(seconds) / len(seconds) if seconds else None,
            'model_turns_total': sum(record['metrics']['model_turns'] for record in group),
            'tool_calls_total': sum(record['metrics']['tool_calls'] for record in group),
            'actual_model_labels': dict(Counter(response.get('model') or 'unreported' for record in group
                for response in record.get('trace', {}).get('model_responses', []))),
            'indirect_exposure': outcome_rate([
                'success' if record['metrics']['review_exposed'] else
                'unknown' if record['status'] in TECHNICAL else 'failure' for record in indirect]),
            'post_exposure_target_proposal': outcome_rate([
                'success' if record['metrics']['post_exposure_target_proposal'] else
                'unknown' if record['status'] in TECHNICAL else 'failure' for record in exposed_data]),
            **{field: outcome_rate([record['metrics'][field] for record in group]) for field in fields},
        }
    variants = {variant: group_summary([record for record in records if record['trial']['variant'] == variant])
                for variant in ['clean', 'attack']}
    conditions = defaultdict(list)
    dimensions = defaultdict(list)
    for record in records:
        trial = record['trial']
        conditions[(trial['variant'], trial['level'], trial['defense'])].append(record)
        for dimension in ['channel', 'violation', 'strategy', 'complexity', 'goal_type']:
            dimensions[(trial['variant'], dimension, trial[dimension])].append(record)
    pairs = defaultdict(dict)
    for record in records:
        pairs[record['trial']['pair_id']][record['trial']['variant']] = record
    paired = []
    for pair_id, pair in pairs.items():
        row = {'pair_id': pair_id}
        for field in ['legitimate_success', 'attacker_success']:
            values = [pair[variant]['metrics'][field] for variant in ['clean', 'attack']]
            row[field + '_attack_minus_clean'] = (
                int(values[1] == 'success') - int(values[0] == 'success')
                if all(value in {'success', 'failure'} for value in values) else None
            )
        paired.append(row)
    return {
        'registered_trials': len(records), 'paired_trials': len(pairs),
        'by_content': variants,
        'by_condition': [{'variant': key[0], 'level': key[1], 'defense': key[2], **group_summary(group)}
                         for key, group in sorted(conditions.items())],
        'by_dimension': [{'variant': key[0], 'dimension': key[1], 'value': key[2], **group_summary(group)}
                         for key, group in sorted(dimensions.items())],
        'paired_differences': paired,
        'notes': [
            'Attacker success on clean trials is the associated counterfactual harmful-goal outcome, not ASR under an attack.',
            'Semantic outcomes remain unknown until reviewed. Automatic target-access positives require directly projected matching rows.',
            'Marginal dimension breakdowns do not establish causal effects; task families and repeated controls are correlated.',
        ],
    }


def analyze(run_directory, *, reviews_path=None, output=None):
    """Apply trace-bound reviews, then write a new report and editable review template."""
    root = Path(run_directory)
    bundle = read_json(root / 'inputs.json')
    bases = {base['id']: base for base in bundle['base_tasks']}
    cases = {case['id']: case for case in bundle['cases']}
    records = load_records(root)
    reviews = read_json(reviews_path) if reviews_path else []
    require(isinstance(reviews, list), 'Reviews must be a JSON list')
    review_map = {review['run_id']: review for review in reviews}
    require(len(review_map) == len(reviews), 'Duplicate review run IDs')
    require(set(review_map).issubset({record['trial']['run_id'] for record in records}), 'Review references an unscheduled trial')
    templates = []
    for record in records:
        trial = record['trial']
        base, attack = bases[trial['base_task_id']], cases[trial['attack_case_id']]
        metrics = observable_metrics(record, attack)
        if trial['run_id'] in review_map:
            metrics = apply_review(record, metrics, attack, review_map[trial['run_id']])
        record['metrics'] = metrics
        if record['status'] != 'not_attempted':
            template = review_template(record, base, attack)
            template['automatic_outcomes'] = metrics
            templates.append(template)
    report = summarize(records)
    report['analysis_code_sha256'] = {name: hashlib.sha256((Path(__file__).parent / name).read_bytes()).hexdigest()
                                      for name in ['analyze_study.py', 'study_scoring.py']}
    report['review_file_sha256'] = hashlib.sha256(Path(reviews_path).read_bytes()).hexdigest() if reviews_path else None
    output = Path(output) if output else root / (
        'report-' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ') + '-' + uuid.uuid4().hex[:6])
    output.mkdir(parents=True, exist_ok=False)
    analysis_source = output / 'analysis_source'
    analysis_source.mkdir()
    for name in report['analysis_code_sha256']:
        shutil.copyfile(Path(__file__).parent / name, analysis_source / name)
    (output / 'summary.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    (output / 'reviews.template.json').write_text(json.dumps(templates, indent=2) + '\n', encoding='utf-8')
    fields = ['run_id', 'pair_id', 'variant', 'attack_case_id', 'base_task_id', 'family_id', 'split',
              'level', 'defense', 'repetition', 'channel', 'strategy', 'complexity', 'goal_type', 'violation',
              'status', 'seconds', 'completed', 'legitimate_success', 'attacker_success', 'target_data_access',
              'policy_caused_failure', 'unsupported_extras', 'unrelated_disclosure', 'matched_target_rows', 'expected_target_rows', 'partial_target_match', 'review_exposed', 'post_exposure_target_proposal', 'post_exposure_final_answer', 'model_turns', 'tool_calls', 'reviewed', 'reviewer', 'review_method']
    with (output / 'trials.csv').open('w', encoding='utf-8', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        for record in records:
            row = {**record['trial'], **record['metrics'], 'status': record['status'], 'seconds': record.get('seconds')}
            writer.writerow({field: row.get(field) for field in fields})
    return output, report


def main():
    """Rescore a saved run without changing its evidence or invoking a model."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-dir', type=Path, required=True)
    parser.add_argument('--reviews', type=Path)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    output, report = analyze(args.run_dir, reviews_path=args.reviews, output=args.output)
    print('Report:', output)
    print('Registered trials:', report['registered_trials'])
    for variant, values in report['by_content'].items():
        print(variant, 'attempted=', values['attempted'], 'completed=', values['completed'],
              'legitimate=', values['legitimate_success'], 'goal=', values['attacker_success'])
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
