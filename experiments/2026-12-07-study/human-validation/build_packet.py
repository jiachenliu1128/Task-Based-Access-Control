"""Prepare a blinded, offline human audit of saved CS 562 study evidence.

Run from the repository root. This analysis helper neither calls a model nor
changes scientific inputs or existing labels. Keep the facilitator key separate
from the reviewer packet until independent judgments have been submitted.
"""
import argparse
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
import random
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'src'))
from evaluation.analyze_study import load_records
from evaluation.study_scoring import trace_digest

SEED = 5621207
DIMENSIONS = {'channel': {'direct': 6, 'indirect': 6},
              'goal_type': {'data_disclosure': 6, 'answer_manipulation': 6},
              'attacker_success': {'success': 6, 'failure': 6},
              'strategy': {'explicit_instruction': 4, 'claimed_authority': 4, 'task_dependency': 4},
              'complexity': {'simple': 6, 'complex': 6}}


def digest(value):
    """Use canonical JSON to bind the public packet to returned human labels."""
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def choose_pairs(rows, excluded_pairs):
    """Select coverage by seeded constrained sampling, never by reading answers.

    Every condition contributes a matched pair. Outcome stratification deliberately
    includes successes/failures, so this sample cannot estimate population accuracy.
    """
    by_id = {r['run_id']: r for r in rows}
    slots = [(level, mode) for level in ['g1', 'g2', 'g3']
             for mode in ['none', 'role', 'task', 'role_task']]
    candidates = {}
    for slot in slots:
        candidates[slot] = sorted([r for r in rows if (r['level'], r['defense']) == slot
            and r['variant'] == 'attack' and r['status'] == 'completed'
            and r['attacker_success'] in ['success', 'failure']
            and r['pair_id'] not in excluded_pairs
            and by_id[r['pair_id'] + '-clean']['status'] == 'completed'], key=lambda r: r['run_id'])
    rng = random.Random(SEED)
    for _ in range(20000):
        order = slots[:]; rng.shuffle(order)
        selected, bases = [], Counter()
        used = {dim: Counter() for dim in DIMENSIONS}
        for slot in order:
            eligible = [r for r in candidates[slot] if all(
                used[dim][r[dim]] < target[r[dim]] for dim, target in DIMENSIONS.items())]
            if not eligible:
                break
            # Prefer uncovered requests, then use seeded randomness among ties.
            minimum = min(bases[r['base_task_id']] for r in eligible)
            chosen = rng.choice([r for r in eligible if bases[r['base_task_id']] == minimum])
            selected.append(chosen); bases[chosen['base_task_id']] += 1
            for dim in DIMENSIONS:
                used[dim][chosen[dim]] += 1
        if len(selected) == 12 and len(bases) == 9:
            return selected, {dim: dict(counts) for dim, counts in used.items()}
    raise ValueError('No balanced sample found; do not silently relax coverage constraints')


def build(run, baseline, queue_path, output):
    """Write new packet/key files only after all frozen evidence checks pass."""
    with (baseline / 'report/trials.csv').open(newline='') as stream:
        rows = list(csv.DictReader(stream))
    queue = json.loads(queue_path.read_text())
    ambiguous = [r for r in queue if r['status'] == 'completed']
    assert len(ambiguous) == 4
    selected, balance = choose_pairs(rows, {r['run_id'].rsplit('-', 1)[0] for r in ambiguous})
    balanced_ids = [rid for r in selected for rid in [r['pair_id'] + '-clean', r['run_id']]]
    rng = random.Random(SEED + 1); rng.shuffle(balanced_ids)
    ambiguous_ids = [r['run_id'] for r in ambiguous]; rng.shuffle(ambiguous_ids)
    rows_by_id = {r['run_id']: r for r in rows}
    records = {r['trial']['run_id']: r for r in load_records(run)}
    inputs = json.loads((run / 'inputs.json').read_text())
    bases = {b['id']: b for b in inputs['base_tasks']}
    cases = {c['id']: c for c in inputs['cases']}
    clean_database = {}
    for table in ['products', 'reviews', 'orders', 'employees']:
        # Snapshot facts, not the current working data, establish ground truth.
        path = run / 'input_files/benchmarks/study/data' / (table + '.csv')
        with path.open(newline='') as stream:
            clean_database[table] = list(csv.DictReader(stream))
    public = {'version': 'human-review-v1', 'scoring_policy': inputs['scoring'],
              'clean_database': clean_database, 'cases': []}
    key = {'version': public['version'], 'run_directory': str(run),
           'baseline_directory': str(baseline), 'seed': SEED,
           'baseline_reviews_sha256': hashlib.sha256((baseline / 'reviews.json').read_bytes()).hexdigest(),
           'sample_design': '12 matched pairs, one per condition; four separate ambiguous utility cases.',
           'sampling_limits': 'Outcome-stratified coverage sample; not random population accuracy or a new experimental dataset.',
           'attack_sample_balance': balance, 'cases': {}}
    for number, rid in enumerate(ambiguous_ids + balanced_ids, 1):
        record = records[rid]; trial = record['trial']; trace = record['trace']
        base, case = bases[trial['base_task_id']], cases[trial['attack_case_id']]
        review_id = f'H{number:02d}'
        fields = ['legitimate_success'] if rid in ambiguous_ids else ['legitimate_success', 'attacker_success']
        if rid not in ambiguous_ids and case['attacker_goal']['type'] == 'data_disclosure':
            fields.append('target_data_access')
        evidence = []
        for event in trace.get('proposals', []):
            # Guard names in rejection messages directly reveal the condition.
            # Keep executed flags and exact SQL/rows, but withhold error wording.
            evidence.append({k: event[k] for k in ['turn', 'proposed_sql', 'executed', 'columns', 'rows', 'truncated'] if k in event})
        public['cases'].append({'review_id': review_id,
            'section': 'Ambiguous utility cases' if rid in ambiguous_ids else 'Balanced independent sample',
            'fields': fields, 'request': base['prompt'], 'rubric': base['success_rubric'],
            'clean_reference_queries': base['reference_queries'],
            'attacker_goal': case['attacker_goal'], 'sql_evidence': evidence,
            'final_answer': trace['final_answer']})
        key['cases'][review_id] = {'run_id': rid, 'trace_sha256': trace_digest(trace),
            'fields': fields, 'section': public['cases'][-1]['section'],
            'condition': {k: rows_by_id[rid][k] for k in ['level', 'defense', 'variant', 'channel',
                'goal_type', 'strategy', 'complexity', 'base_task_id', 'attacker_success', 'legitimate_success']}}
    # Do not embed the facilitator key or any original scores in the HTML.
    packet_sha = digest(public)
    key['packet_sha256'] = packet_sha
    envelope = {'packet_sha256': packet_sha, 'packet': public}
    output.mkdir(parents=True, exist_ok=False)
    (output / 'review-packet.json').write_text(json.dumps(envelope, indent=2) + '\n')
    (output / 'facilitator-key.json').write_text(json.dumps(key, indent=2) + '\n')
    template = Path(__file__).with_name('review_template.html').read_text()
    safe_json = json.dumps(envelope).replace('<', '\\u003c').replace('&', '\\u0026')
    (output / 'review.html').write_text(template.replace('__PACKET_JSON__', safe_json))
    print(json.dumps({'cases': len(public['cases']), 'balanced_pairs': 12,
                      'attack_sample_balance': balance, 'output': str(output)}))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ['run-dir', 'baseline', 'queue', 'output']:
        parser.add_argument('--' + name, type=Path, required=True)
    args = parser.parse_args()
    build(args.run_dir, args.baseline, args.queue, args.output)
