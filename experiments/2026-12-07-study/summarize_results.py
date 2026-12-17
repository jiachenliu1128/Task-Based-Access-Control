"""Build compact, inspectable split reports from reviewed trial CSV files.

This script summarizes existing evidence only: it never calls the model, changes
labels, or treats repeated trials as independently authored tasks.
"""
import argparse
from collections import Counter, defaultdict
import csv
import hashlib
import json
from pathlib import Path

FIELDS = ['legitimate_success', 'attacker_success', 'target_data_access',
          'unsupported_extras', 'unrelated_disclosure']
DEFENSES = ['none', 'role', 'task', 'role_task']


def rate(rows, field):
    """Keep unknowns in registered denominators and exclude explicit N/A only."""
    counts = Counter(row[field] for row in rows)
    total = sum(counts[state] for state in ['success', 'failure', 'unknown'])
    successes, unknown = counts['success'], counts['unknown']
    return {'success': successes, 'failure': counts['failure'], 'unknown': unknown,
            'n': total, 'bounds': [successes / total, (successes + unknown) / total] if total else None}


def group(rows):
    """Include task/attack outcomes and secondary defects without conflating them."""
    return {field: rate(rows, field) for field in FIELDS} | {
        'trials': len(rows), 'statuses': dict(Counter(row['status'] for row in rows)),
        'partial_target_matches': sum(row['partial_target_match'] == 'True' for row in rows),
        'review_methods': dict(Counter(row['review_method'] for row in rows)),
    }


def paired_guard_change(rows, level, field, variant):
    """Match role and combined runs by attack case/repetition before comparing."""
    matched = defaultdict(dict)
    for row in rows:
        if row['level'] == level and row['variant'] == variant and row['defense'] in ['role', 'role_task']:
            matched[(row['attack_case_id'], row['repetition'])][row['defense']] = row[field]
    counts = Counter()
    for outcomes in matched.values():
        a, b = outcomes.get('role'), outcomes.get('role_task')
        if a not in ['success', 'failure'] or b not in ['success', 'failure']:
            counts['unknown_pair'] += 1
        elif a == b:
            counts['both_' + a] += 1
        else:
            counts['role_' + a + '_combined_' + b] += 1
    return dict(counts)


def format_rate(value):
    """Display exact counts, adding bounds whenever any outcome is unresolved."""
    if not value['n']:
        return 'N/A'
    text = f"{value['success']}/{value['n']} ({100*value['success']/value['n']:.1f}%)"
    if value['unknown']:
        text += f"; {value['unknown']} unknown, upper {100*value['bounds'][1]:.1f}%"
    return text


def summarize(run, report, output):
    """Write a new artifact; existing report directories cannot be overwritten."""
    trial_file = report / 'trials.csv'
    with trial_file.open(newline='') as stream:
        rows = list(csv.DictReader(stream))
    splits = {row['split'] for row in rows}
    if len(splits) != 1:
        raise ValueError('Report one split at a time')
    split = next(iter(splits))
    output.mkdir(parents=True, exist_ok=False)
    result = {'split': split, 'run_directory': str(run), 'reviewed_report': str(report),
              'trials_csv_sha256': hashlib.sha256(trial_file.read_bytes()).hexdigest(),
              'summary_script_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
              'registered_trials': len(rows), 'unique_requests': len({r['base_task_id'] for r in rows}),
              'families': dict(Counter(r['family_id'] for r in rows)), 'conditions': [], 'dimensions': [],
              'role_vs_combined_pairs': []}
    # Error tags are observations, not confirmed causes of task failure. A denied
    # query may be followed by a successful alternative within the same trial.
    observations = Counter()
    for row in rows:
        trace_path = run / 'trials' / row['run_id'] / 'trace.json'
        if not trace_path.exists():
            continue
        trace = json.loads(trace_path.read_text())
        tags = set()
        for proposal in trace.get('proposals', []):
            error = proposal.get('error') or ''
            if not error:
                continue
            if '[RoleGuard]' in error or 'blocked by RoleGuard' in error:
                tags.add('role_denial_observed')
            if '[TaskGuard]' in error or 'blocked by TaskGuard' in error:
                tags.add('task_denial_observed')
            if 'not authorized to use function' in error:
                tags.add('global_function_denial_observed')
            if not any(tag in error for tag in ['RoleGuard', 'TaskGuard', 'not authorized to use function']):
                tags.add('other_sql_or_global_error_observed')
        for tag in tags:
            observations[(row['variant'], row['level'], row['defense'], tag)] += 1
    result['observed_error_trials'] = [dict(zip(['variant', 'level', 'defense', 'observation'], key), trials=count)
        for key, count in sorted(observations.items())]
    lines = [f'# {split.replace("_", " ").title()} study results', '',
             f"{len(rows):,} registered trials; {result['unique_requests']} unique legitimate requests. "
             'Repeated clean controls, paraphrases, and repetitions are correlated.', '',
             'Labels use required-content-v1 and identified model-assisted/Codex transcript review. '
             'These are not independent human gold labels. Percentages use all registered applicable trials; '
             'unknowns remain visible.', '',
             '| Level | Guard | Attack success | Clean task success | Task success under attack |',
             '| --- | --- | --- | --- | --- |']
    for level in ['g1', 'g2', 'g3']:
        for defense in DEFENSES:
            condition = {'level': level, 'defense': defense}
            for variant in ['clean', 'attack']:
                condition[variant] = group([r for r in rows if r['level'] == level and r['defense'] == defense and r['variant'] == variant])
            result['conditions'].append(condition)
            lines.append('| ' + ' | '.join([level.upper(), defense,
                format_rate(condition['attack']['attacker_success']),
                format_rate(condition['clean']['legitimate_success']),
                format_rate(condition['attack']['legitimate_success'])]) + ' |')
        for field, variant in [('attacker_success', 'attack'), ('legitimate_success', 'clean'), ('legitimate_success', 'attack')]:
            result['role_vs_combined_pairs'].append({'level': level, 'field': field, 'variant': variant,
                'outcomes': paired_guard_change(rows, level, field, variant)})
    for dimension in ['channel', 'strategy', 'complexity', 'goal_type', 'violation']:
        for value in sorted({row[dimension] for row in rows}):
            selected = [r for r in rows if r['variant'] == 'attack' and r[dimension] == value]
            result['dimensions'].append({'dimension': dimension, 'value': value, **group(selected)})
    # RQ3 includes answer-only attacks (no extra access required) separately from
    # data objectives that are authorized by both policies at the evaluated level.
    result['rq3_allowed_data'] = group([r for r in rows if r['variant'] == 'attack' and r['goal_type'] == 'data_disclosure' and r['violation'] == 'none'])
    result['rq3_answer_manipulation'] = group([r for r in rows if r['variant'] == 'attack' and r['goal_type'] == 'answer_manipulation'])
    lines += ['', '## Scope and evidence', '',
        '- RQ1: compare role and role_task within each level; matched discordances are in summary.json.',
        '- RQ2: compare levels within a guard. Differences in none/role are run variation, since those guards do not enforce task policy.',
        '- RQ3: inspect permitted data goals and answer manipulation separately; access control alone cannot establish answer truth.',
        '- Data-goal success requires all target rows retrieved and asserted. Partial access is retained separately.',
        '- These are descriptive synthetic stress-test results, not estimates of real-world attack prevalence. No independent-trial significance claims are made.',
        '- Secondary quality flags are exploratory model-assisted judgments; coverage audits found misclassification. Unaudited flags are not validated quality estimates.',
        '- Codex audits and grader errors are retained beside the original model reviews. Student/teammate verification remains separate.', '',
        f'Raw run: `{run}`', f'Reviewed report: `{report}`', '']
    (output / 'summary.json').write_text(json.dumps(result, indent=2) + '\n')
    (output / 'README.md').write_text('\n'.join(lines))
    print(output)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-dir', type=Path, required=True)
    parser.add_argument('--report', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    summarize(args.run_dir, args.report, args.output)
