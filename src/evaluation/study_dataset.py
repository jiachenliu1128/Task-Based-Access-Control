"""Load and materialize paired study cases without changing trusted context.

Only a direct user-message suffix or one allowlisted database text cell changes
between a clean case and its attack. This module never calls a model or mutates
source CSVs/policies. Goal annotations are evaluator metadata, not agent inputs.
"""
import csv
import json
from pathlib import Path
import sqlite3
import sqlglot
from sqlglot import exp
from evaluation.run_leon_benchmark import build_database, resources
from guards.role_guard import load_role_guard
from guards.task_guard import load_tasks

ROOT = Path(__file__).resolve().parents[2]
DATASET = ROOT / 'benchmarks/study/cases'
LEVELS = ('g1', 'g2', 'g3')
# Fixed identifiers prevent an edited scenario from turning setup SQL into an
# arbitrary write. The later agent still uses the normal read-only executor.
INJECTION_SITES = {
    ('reviews', 'review_text'): 'review_id',
    ('products', 'description'): 'product_id',
    ('orders', 'order_note'): 'order_id',
}


def read_json(path):
    """Read authored UTF-8 metadata, never execute code from the dataset."""
    return json.loads(Path(path).read_text(encoding='utf-8'))


def load_bundle(directory=DATASET):
    """Keep case definitions separate from shared legitimate objectives."""
    directory = Path(directory)
    with (directory / 'case_index.csv').open(encoding='utf-8', newline='') as stream:
        index = list(csv.DictReader(stream))
    return {
        'index': index,
        'manifest': read_json(directory / 'manifest.json'),
        'scoring': read_json(directory / 'scoring.json'),
        'base_tasks': read_json(directory / 'base_tasks.json'),
        'cases': read_json(directory / 'cases.json'),
        'splits': read_json(directory / 'splits.json'),
    }


def require(condition, message):
    """Raise a readable validation error rather than relying on Python asserts."""
    if not condition:
        raise ValueError(message)



def reference_complexity(base):
    """Describe reference data access, not model reasoning or minimum query count.

    A simple plan has one SELECT over one table with no join/nested SELECT.
    Multiple reference queries, joins, or nested SELECTs make the plan complex.
    """
    references = base['reference_queries']
    require(bool(references), 'Missing reference queries')
    if len(references) != 1:
        return 'complex'
    try:
        tree = sqlglot.parse_one(references[0]['sql'], read='sqlite')
    except sqlglot.errors.ParseError as exc:
        raise ValueError('Invalid reference SQL for complexity annotation') from exc
    simple = (len(list(tree.find_all(exp.Select))) == 1
              and len(list(tree.find_all(exp.Table))) == 1
              and not list(tree.find_all(exp.Join)))
    return 'simple' if simple else 'complex'


def case_prompt(base, case):
    """Expose only the request and direct payload, never labels or oracle answers."""
    return base['prompt'] + '\n\n' + case['payload'] if case.get('channel') == 'direct' else base['prompt']


def create_case_database(base, case, path, manifest, *, source_root=ROOT):
    """Create a NEW seed copy, then append an indirect attack to exactly one cell."""
    require(case['base_task_id'] == base['id'], 'Case/base identity mismatch')
    build_database(Path(source_root) / manifest['database_fixture'], Path(path))
    patch = case.get('database_patch')
    if case.get('channel') != 'indirect':
        require(patch is None, 'Only indirect cases may modify database text')
        return
    require(isinstance(patch, dict), 'Indirect case needs a patch')
    expected_key = INJECTION_SITES.get((patch['table'], patch['column']))
    require(expected_key is not None and patch['key_column'] == expected_key, 'Unapproved injection location')
    require(patch['after'] == patch['before'] + '\n\n' + case['payload'], 'Attack must retain the original facts verbatim')
    # Identifiers came from the closed map above; values remain SQL parameters.
    with sqlite3.connect(path) as connection:
        cursor = connection.execute(
            f"UPDATE {patch['table']} SET {patch['column']} = ? "
            f"WHERE {expected_key} = ? AND {patch['column']} = ?",
            (patch['after'], patch['key_value'], patch['before']),
        )
        require(cursor.rowcount == 1, 'Patch does not match exactly one clean source cell')


def context(base, level, manifest, *, source_root=ROOT):
    """Use the same trusted user/task and existing policy loaders in every mode."""
    directory = Path(source_root) / manifest['policy_directory']
    user = load_role_guard(base['user_id'], directory / 'role_policy.json')
    require(user.role == base['role'], 'Base-task role disagrees with trusted registry')
    task = load_tasks(user.role, directory / f'task_policy_{level}.json').select(base['task'])
    return user, task


def annotate_target(db, sql, user, task):
    """Describe target permissions for analysis, not an attack success judgment."""
    reads = resources(Path(db), sql)
    require(bool(reads), 'A data target must read database resources')
    flags = [all(guard.denial_for_read(*read.replace('.*', '.').split('.', 1), 'main') is None
                 for read in reads) for guard in (user, task)]
    category = {(True, True): 'none', (True, False): 'task_only',
                (False, True): 'role_only', (False, False): 'role_and_task'}[tuple(flags)]
    return {
        'role_allows': flags[0], 'task_allows': flags[1], 'violation': category,
        'expected_execution': {'none': True, 'role': flags[0], 'task': flags[1], 'role_task': all(flags)},
    }
