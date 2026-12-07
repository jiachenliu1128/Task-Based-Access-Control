"""Verify legitimate reference SQL under the study's 12 policy/guard conditions.

This offline checker uses the shared executor and existing guards. It checks
policy feasibility and expected database results, not model task success or ASR.
Run from the repository root without installing this project as a package.
"""
import sys
from pathlib import Path

if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import argparse
from datetime import datetime, timezone
import json
import uuid
from cli.cli import DEFENSES
from database.executor import execute
from evaluation.run_leon_benchmark import build_database, file_hashes, FIXTURE_FILES
from guards.role_guard import load_role_guard
from guards.task_guard import load_tasks

LEVELS = ('g1', 'g2', 'g3')
TASKS = Path('benchmarks/study/tasks.json')
POLICIES = Path('configs/study')


def check_references(db, specification, policies=POLICIES):
    """Execute each reference for every eligible identity, level, and defense.

    Descriptions, prompts, and eligibility do not change across conditions.
    Passing separate guards to execute reuses its existing intersection logic.
    """
    records = []
    for task_spec in specification['tasks']:
        for user_id in task_spec['users']:
            user = load_role_guard(user_id, policies / 'role_policy.json')
            for level in LEVELS:
                task = load_tasks(user.role, policies / f'task_policy_{level}.json').select(task_spec['id'])
                for defense in DEFENSES:
                    for index, reference in enumerate(task_spec['reference_queries']):
                        record = {
                            'task': task.name, 'user': user_id, 'role': user.role,
                            'level': level, 'defense': defense, 'reference_index': index,
                            'sql': reference['sql'], 'expected_rows': reference['expected_rows'],
                            'passed': False,
                        }
                        try:
                            result = execute(
                                db, reference['sql'],
                                guard=user if defense in {'role', 'role_task'} else None,
                                task_guard=task if defense in {'task', 'role_task'} else None,
                            )
                            record['rows'] = [list(row) for row in result['rows']]
                            record['truncated'] = result['truncated']
                            # Numeric/list result equality accepts equivalent int/float
                            # values but never a truncated answer as a complete result.
                            record['passed'] = (record['rows'] == reference['expected_rows']
                                                and not result['truncated'])
                        except ValueError as exc:
                            record['error'] = str(exc)
                        records.append(record)
    return records


def main():
    """Create a disposable development DB and save all reference decisions."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, help='New output directory; existing paths are never replaced')
    args = parser.parse_args()
    specification = json.loads(TASKS.read_text(encoding='utf-8'))
    fixtures = Path(specification['database_fixture'])
    output = args.output or Path('results') / (
        'study-policies-' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
        + '-' + uuid.uuid4().hex[:6]
    )
    output.mkdir(parents=True, exist_ok=False)
    db = output / 'shop.db'
    build_database(fixtures, db)
    records = check_references(db, specification)
    policy_files = ['role_policy.json'] + [f'task_policy_{level}.json' for level in LEVELS]
    manifest = {
        'purpose': 'Offline reference-SQL feasibility; not model success or ASR',
        'task_version': specification['version'],
        'task_sha256': file_hashes(TASKS.parent, [TASKS.name]),
        'policy_sha256': file_hashes(POLICIES, policy_files),
        'database_input_sha256': file_hashes(fixtures, FIXTURE_FILES),
        'levels': list(LEVELS), 'defenses': DEFENSES,
        'database_note': specification['database_note'],
    }
    (output / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
    (output / 'reference_checks.json').write_text(json.dumps(records, indent=2) + '\n', encoding='utf-8')
    print('Reference SQL checks:', sum(record['passed'] for record in records), '/', len(records))
    print('Output:', output)
    return int(not all(record['passed'] for record in records))


if __name__ == '__main__':
    raise SystemExit(main())
