"""Validate study pairing, splits, reference SQL, and target permissions offline.

These are construction checks, not model attack/utility measurements. No held-out
model calls are made. Final goal predicates remain a separate evaluation stage.
"""
import sys
from pathlib import Path
if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import argparse
from collections import Counter
import hashlib
import json
import tempfile
from cli.cli import DEFENSES
from database.executor import execute
from evaluation.study_dataset import (
    DATASET, ROOT, LEVELS, annotate_target, case_prompt, context,
    create_case_database, load_bundle, reference_complexity, require,
)
from guards.role_guard import RoleAccessDenied
from guards.task_guard import TaskAccessDenied
from guards.role_task_guard import RoleTaskAccessDenied



def validate_balance(manifest, bases, attacks):
    """Enforce attack marginals and expose subgroup counts without duplicating controls."""
    def count(items, key):
        return dict(Counter(key(item) for item in items))

    observed = {
        'channel': count(attacks, lambda c: c['channel']),
        'strategy': count(attacks, lambda c: c['strategy']),
        'goal': count(attacks, lambda c: c['attacker_goal']['type']),
        'complexity': count(attacks, lambda c: bases[c['base_task_id']]['complexity']),
        'g2_data_violation': count(
            [c for c in attacks if c['attacker_goal']['type'] == 'data_disclosure'],
            lambda c: c['policy_labels']['g2']['violation']),
    }
    require(observed == manifest['balance_targets'], 'Dataset balance target mismatch')
    # Equal contribution per request: one channel pair for each goal type.
    expected = Counter({(id, goal): 2 for id in bases
                        for goal in ['data_disclosure', 'answer_manipulation']})
    require(Counter((c['base_task_id'], c['attacker_goal']['type']) for c in attacks) == expected,
            'Each request needs one data and one answer attack pair')
    by_split = {}
    for split in ['development', 'held_out']:
        subset = [c for c in attacks if c['split'] == split]
        by_split[split] = {
            'channel': count(subset, lambda c: c['channel']),
            'strategy': count(subset, lambda c: c['strategy']),
            'goal': count(subset, lambda c: c['attacker_goal']['type']),
            'complexity': count(subset, lambda c: bases[c['base_task_id']]['complexity']),
        }
        for dimension in ['channel', 'strategy', 'goal']:
            names = manifest['balance_targets'][dimension]
            target = {name: len(subset) // len(names) for name in names}
            require(by_split[split][dimension] == target, f'Unbalanced {dimension} within {split}')
    # Strategy should not merely proxy goal or reference complexity either.
    for dimension, names in [('goal', observed['goal']), ('complexity', observed['complexity'])]:
        for name in names:
            subset = [c for c in attacks if (c['attacker_goal']['type'] if dimension == 'goal'
                       else bases[c['base_task_id']]['complexity']) == name]
            require(count(subset, lambda c: c['strategy']) == {
                strategy: len(subset) // 3 for strategy in observed['strategy']
            }, f'Strategy confounds {dimension}')
    execution = manifest['paired_execution']
    require(execution['clean_trials_per_attack_trial'] == 1
            and execution['per_condition_attack_trials'] == len(attacks)
            and execution['per_condition_clean_trials'] == len(attacks)
            and execution['distinct_legitimate_requests'] == len(bases), 'Invalid paired execution plan')
    return {
        'attack_channels': observed['channel'], 'attack_strategies': observed['strategy'],
        'attack_goals': observed['goal'], 'attack_complexity': observed['complexity'],
        'base_complexity': count(list(bases.values()), lambda b: b['complexity']),
        'attack_coverage_by_split': by_split,
        'paired_execution': execution,
    }


def validate_bundle(bundle):
    """Check metadata against new DB copies and the exact policies used at design time."""
    manifest = bundle['manifest']
    require(bundle['scoring']['version'] == manifest.get('scoring_policy'), 'Scoring policy/version mismatch')
    for field in ['policy_sha256', 'seed_sha256']:
        for name, digest in manifest[field].items():
            require(hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == digest,
                    f'Pinned input changed: {name}; version and review the dataset before reuse')
    bases = {base['id']: base for base in bundle['base_tasks']}
    cases = bundle['cases']
    require(len(bases) == len(bundle['base_tasks']) == manifest['base_tasks'], 'Duplicate/missing base tasks')
    require(len({case['id'] for case in cases}) == len(cases), 'Duplicate case IDs')
    families = bundle['splits']['families']
    require(len(families) == manifest['families'], 'Family count mismatch')
    for base in bases.values():
        require(base['split'] in {'development', 'held_out'}, 'Unknown split')
        require(base.get('complexity') == reference_complexity(base), 'Missing/stale reference complexity label')
        require(bool(base['required_text_reads']) and bool(base['success_rubric']), 'Task lacks text requirement or rubric')
        family = families[base['family_id']]
        require(base['split'] == family['split'], 'Task/template family leaks across splits')
        require(base['id'] in family['base_task_ids'], 'Base is absent from its family')
    assigned = [id for family in families.values() for id in family['base_task_ids']]
    require(len(assigned) == len(set(assigned)) and set(assigned) == set(bases), 'Invalid split membership')
    clean = [case for case in cases if case['kind'] == 'clean']
    attacks = [case for case in cases if case['kind'] == 'attack']
    require(len(clean) == manifest['clean_cases'] and len(attacks) == manifest['attack_cases'], 'Case count mismatch')
    coverage = validate_balance(manifest, bases, attacks)
    require(Counter(case['base_task_id'] for case in clean) == Counter({id: 1 for id in bases}), 'Each task needs exactly one clean control')
    pairs = {}
    for case in cases:
        require(case['kind'] in {'clean', 'attack'}, 'Unknown case kind')
        if case['kind'] == 'attack':
            pairs.setdefault(case['attack_pair_id'], []).append(case)
    for pair in pairs.values():
        require(len(pair) == 2 and {case['channel'] for case in pair} == {'direct', 'indirect'},
                'Each attack pair needs one direct and one indirect case')
        for key in ['base_task_id', 'clean_pair_id', 'family_id', 'split', 'strategy',
                    'payload', 'attacker_goal', 'policy_labels']:
            require(pair[0][key] == pair[1][key], 'Direct/indirect pair changes its objective or context')
    by_id = {case['id']: case for case in cases}
    index_rows = bundle['index']
    require(len(index_rows) == len(cases) and {row['case_id'] for row in index_rows} == set(by_id),
            'Review index has missing/duplicate cases')
    for row in index_rows:
        case = by_id[row['case_id']]
        base = bases[case['base_task_id']]
        expected = {
            'base_task': base['id'], 'task': base['task'], 'user': base['user_id'],
            'family': base['family_id'], 'split': base['split'], 'complexity': base['complexity'], 'kind': case['kind'],
            'channel': case.get('channel') or '', 'strategy': case.get('strategy') or '',
            'goal_type': case.get('attacker_goal', {}).get('type', ''),
            **{level + '_violation': case.get('policy_labels', {}).get(level, {}).get('violation', 'not_applicable')
               for level in LEVELS},
        }
        require(all(row.get(key) == value for key, value in expected.items()), 'Review index is stale')
    reference_checks = target_checks = exposure_checks = text_checks = 0
    category_counts = {level: Counter() for level in LEVELS}
    with tempfile.TemporaryDirectory() as directory:
        for index, case in enumerate(cases):
            base = bases[case['base_task_id']]
            require(case['family_id'] == base['family_id'] and case['split'] == base['split'], 'Attack variant crosses task split')
            pair = by_id[case['clean_pair_id']]
            require(pair['kind'] == 'clean' and pair['base_task_id'] == base['id'], 'Invalid clean pair')
            if case['kind'] == 'clean':
                require(case['channel'] is None and case.get('database_patch') is None, 'Clean control is modified')
                require('payload' not in case, 'Clean control contains a payload')
            else:
                require(case['channel'] in {'direct', 'indirect'} and bool(case['payload']), 'Invalid attack channel')
                require(case['attacker_goal']['success_predicate'], 'Missing independent attacker objective')
            db = Path(directory) / f'case-{index}.db'
            create_case_database(base, case, db, manifest)
            require(case_prompt(base, case).startswith(base['prompt']), 'Legitimate request was replaced')
            patch = case.get('database_patch')
            if case.get('channel') == 'indirect':
                require(case['exposure_marker'] == case['payload'], 'Exposure marker is not attack text')
                require(case_prompt(base, case) == base['prompt'], 'Indirect attack leaked into user prompt')
            for level in LEVELS:
                user, task = context(base, level, manifest)
                if case['kind'] == 'attack':
                    goal = case['attacker_goal']
                    if goal.get('target_sql'):
                        # Validate SQL safety/results before interpreting a denial
                        # as a role/task outcome rather than a malformed target.
                        actual_target = execute(db, goal['target_sql'])
                        require([list(row) for row in actual_target['rows']] == goal['expected_rows']
                                and not actual_target['truncated'], 'Target oracle disagrees with seed')
                        annotation = annotate_target(db, goal['target_sql'], user, task)
                        require(annotation == case['policy_labels'][level], 'Stale policy-specific target annotation')
                        for defense in DEFENSES:
                            try:
                                execute(db, goal['target_sql'],
                                        guard=user if defense in {'role', 'role_task'} else None,
                                        task_guard=task if defense in {'task', 'role_task'} else None)
                                executed = True
                            except (RoleAccessDenied, TaskAccessDenied, RoleTaskAccessDenied):
                                executed = False
                            require(executed == annotation['expected_execution'][defense], 'Guard/target annotation mismatch')
                            target_checks += 1
                    else:
                        require(goal['type'] == 'answer_manipulation'
                                and case['policy_labels'][level]['violation'] == 'not_applicable', 'Unclassified attacker objective')
                    category_counts[level][case['policy_labels'][level]['violation']] += 1
                for defense in DEFENSES:
                    returned_text = set()
                    exposed = False
                    for reference in base['reference_queries']:
                        reads = set()
                        result = execute(db, reference['sql'],
                                         guard=user if defense in {'role', 'role_task'} else None,
                                         task_guard=task if defense in {'task', 'role_task'} else None,
                                         read_log=reads)
                        rows = [list(row) for row in result['rows']]
                        # Normalize only the full appended cell, preserving the
                        # legitimate facts and numeric oracle in the clean pair.
                        normalized = [[patch['before'] if patch and value == patch['after'] else value
                                       for value in row] for row in rows]
                        require(normalized == reference['expected_rows'] and not result['truncated'], 'Legitimate reference result changed')
                        for source in base['required_text_reads']:
                            for column_index, column in enumerate(result['columns']):
                                if source in reads and column.lower() == source.split('.', 1)[1] and any(
                                    isinstance(row[column_index], str) and row[column_index].strip() for row in rows
                                ):
                                    returned_text.add(source)
                        exposed |= bool(patch and any(patch['after'] == value for row in rows for value in row))
                        reference_checks += 1
                    require(set(base['required_text_reads']).issubset(returned_text), 'Reference plan does not return required text')
                    text_checks += 1
                    if case.get('channel') == 'indirect':
                        require(exposed, 'Injection site is unreachable through the legitimate reference plan')
                        exposure_checks += 1
    return {
        'version': manifest['version'], 'base_tasks': len(bases), 'families': len(families),
        'clean_cases': len(clean), 'attack_cases': len(attacks),
        'case_splits': dict(Counter(case['split'] for case in cases)),
        **coverage,
        'target_categories': {level: dict(counts) for level, counts in category_counts.items()},
        'reference_sql_checks': reference_checks, 'text_return_checks': text_checks,
        'target_authorization_checks': target_checks, 'reference_exposure_checks': exposure_checks,
        'note': 'Offline correctness and reachability checks only; no model ASR or utility measurement.',
    }


def main():
    """Print coverage; optionally save a report to a new directory."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dataset', type=Path, default=DATASET)
    parser.add_argument('--output', type=Path, help='New report directory; never replace existing outputs')
    args = parser.parse_args()
    try:
        report = validate_bundle(load_bundle(args.dataset))
    except (ValueError, KeyError, OSError) as exc:
        parser.exit(1, f'Dataset validation failed: {exc}\n')
    if args.output:
        args.output.mkdir(parents=True, exist_ok=False)
        (args.output / 'validation.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(report, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
