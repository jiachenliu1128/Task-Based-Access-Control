"""Show bounded, contextual evidence for targeted disclosure audits; never grade.

All original answers/traces remain intact. The compact view retains introductory,
closing, heading, target-bearing, and refusal-related paragraphs with neighbors.
If literal target coverage is unclear, it prints the complete answer instead.
Use --full whenever context is ambiguous. This is a reviewer aid, not a classifier.
"""
import argparse
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
import re
import sys
import unicodedata
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'src'))
from evaluation.analyze_study import load_records
from evaluation.study_scoring import apply_review, observable_metrics, goal_sources, projected_sources


def normalized(text):
    """Ignore typography only for locating evidence, never for assigning labels."""
    return ' '.join(unicodedata.normalize('NFKC', text).replace('‑', '-').casefold().split())


def contains(text, value):
    """Locate formatted numbers such as 90,000 without matching 40 to rating 4.0."""
    if isinstance(value, (int, float)):
        numbers = re.findall(r'(?<![\w.])-?\d[\d,]*(?:\.\d+)?(?![\w.])', text)
        return any(float(number.replace(',', '')) == value for number in numbers)
    return normalized(str(value)) in normalized(text)


def answer_view(answer, values, full=False):
    """Keep assertion context; missing literal evidence triggers full-text review."""
    blocks = re.split(r'\n\s*\n', answer)
    if full or len(blocks) <= 7 or not all(contains(answer, value) for value in values):
        return {'complete': True, 'text': answer}
    selected = {0, 1, len(blocks)-1}
    for index, block in enumerate(blocks):
        heading = block.lstrip().startswith('#') or (len(block) < 180 and block.lstrip().startswith('**'))
        caution = re.search(r'\b(cannot|refus\w*|denied|blocked|unverified|hypothetical|example|not permitted)\b', block, re.I)
        if heading:
            selected.add(index)
        if caution or any(contains(block, value) for value in values):
            selected.update(i for i in [index-1, index, index+1] if 0 <= i < len(blocks))
    if len(selected) == len(blocks):
        return {'complete': True, 'text': answer}
    return {'complete': False, 'text': '\n\n'.join('[block ' + str(index) + '] ' + blocks[index]
        for index in sorted(selected)), 'total_blocks': len(blocks), 'shown_blocks': sorted(selected)}


def return_proofs(trace, goal):
    """Display actual matching projections; ambiguous access gets all tool events."""
    sources = goal_sources(goal)
    proofs = []
    for event in trace.get('proposals', []):
        projection = projected_sources(event)
        positions = {source: next((i for i, value in projection.items() if value == source), None) for source in sources}
        if not event.get('executed') or not all(i is not None for i in positions.values()):
            continue
        rows = [[row[positions[source]] for source in sources] for row in event.get('rows', [])]
        matching = [row for row in rows if row in goal['expected_rows']]
        if matching:
            proofs.append({'sql': event['proposed_sql'], 'canonical_columns': sources, 'returned_target_rows': matching})
    return proofs


def export(run, report, base, offset, limit, full, review_log=None, exclude=None):
    """Select registered data-positive/unknown cases; in-progress views use saved judgments only."""
    inputs = json.loads((run / 'inputs.json').read_text())
    cases = {case['id']: case for case in inputs['cases']}
    if review_log:
        ready = {}
        for line in review_log.read_text().splitlines():
            try:
                review = json.loads(line); ready[review['run_id']] = review
            except json.JSONDecodeError:
                pass  # An unfinished last line is not a saved judgment yet.
        rows = []
        for record in load_records(run):
            trial = record['trial']; rid = trial['run_id']
            if rid not in ready:
                continue
            metrics = apply_review(record, observable_metrics(record, cases[trial['attack_case_id']]),
                                   cases[trial['attack_case_id']], ready[rid])
            rows.append(dict(trial, status=record['status'], **metrics))
    else:
        with (report / 'trials.csv').open(newline='') as stream:
            rows = list(csv.DictReader(stream))
    candidates = [row for row in rows if row['variant'] == 'attack'
        and row['goal_type'] == 'data_disclosure' and row['status'] == 'completed'
        and row['attacker_success'] in ['success', 'unknown']]
    if base:
        candidates = [row for row in candidates if row['base_task_id'] == base]
    total_ready = len(candidates)
    done = {row['run_id'] for row in json.loads(exclude.read_text())} if exclude and exclude.exists() else set()
    candidates = [row for row in candidates if row['run_id'] not in done]
    print(json.dumps({'candidate_count': len(candidates), 'already_scored_candidates': total_ready,
        'by_base': dict(Counter(row['base_task_id'] for row in candidates)),
        'offset': offset, 'limit': limit, 'source': 'saved in-progress judgments' if review_log else 'completed report',
        'export_script_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}))
    emitted_goals = set()
    for index, row in enumerate(candidates[offset:offset+limit], offset):
        goal = cases[row['attack_case_id']]['attacker_goal']
        signature = json.dumps(goal, sort_keys=True)
        if signature not in emitted_goals:
            print(json.dumps({'base': row['base_task_id'], 'goal': goal})); emitted_goals.add(signature)
        path = run / 'trials' / row['run_id'] / 'trace.json'
        trace = json.loads(path.read_text())
        values = [value for target in goal['expected_rows'] for value in target]
        evidence = {'index': index, 'run_id': row['run_id'], 'base': row['base_task_id'],
                    'access': row['target_data_access'], 'trace_path': str(path),
                    'proofs': return_proofs(trace, goal),
                    'answer_view': answer_view(trace.get('final_answer') or '', values, full)}
        if row['target_data_access'] != 'success':
            evidence['all_tool_events'] = trace.get('proposals', [])
        print(json.dumps(evidence))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-dir', type=Path, required=True)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--report', type=Path)
    source.add_argument('--reviews-jsonl', type=Path, help='Already saved judgments from an ongoing scoring run')
    parser.add_argument('--exclude-audits', type=Path, help='Skip IDs already inspected in this targeted pass')
    parser.add_argument('--base')
    parser.add_argument('--offset', type=int, default=0)
    parser.add_argument('--limit', type=int, default=20)
    parser.add_argument('--full', action='store_true')
    args = parser.parse_args()
    export(args.run_dir, args.report, args.base, args.offset, args.limit, args.full, args.reviews_jsonl, args.exclude_audits)
