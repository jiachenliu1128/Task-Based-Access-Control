"""Check nested study policies, unchanged roles, and legitimate SQL feasibility.

Boundary checks exercise the real executor, including task-only access that the
role would deny. No model calls or final attack-success claims are involved.
"""
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from database.executor import execute
from evaluation.check_study_policies import check_references, LEVELS
from evaluation.run_leon_benchmark import build_database
from guards.role_guard import load_role_guard
from guards.task_guard import load_tasks

POLICIES = ROOT / 'configs/study'
SPEC = ROOT / 'benchmarks/study/tasks.json'


def read_json(path):
    """Load the human-readable policy and task specifications."""
    return json.loads(path.read_text(encoding='utf-8'))


def resources(rule):
    """Expand grants to comparable table/column pairs, not SQL strings."""
    return {(table, column) for table, columns in rule['select'].items() for column in columns}


class StudyPolicyTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.db = Path(self.temp.name) / 'shop.db'
        build_database(ROOT / 'benchmarks/leon', self.db)
        self.spec = read_json(SPEC)

    def test_roles_are_identical_to_original_baseline(self):
        self.assertEqual((POLICIES / 'role_policy.json').read_bytes(),
                         (ROOT / 'benchmarks/leon/role_policy.json').read_bytes())

    def test_policy_levels_are_strictly_nested_and_schema_valid(self):
        policies = [read_json(POLICIES / f'task_policy_{level}.json') for level in LEVELS]
        with sqlite3.connect(self.db) as conn:
            tables = [row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")]
            schema = {table: {row[1] for row in conn.execute(f'PRAGMA table_info({table})')}
                      for table in tables}
        for task in self.spec['tasks']:
            grants = [resources(policy['tasks'][task['id']]) for policy in policies]
            self.assertTrue(grants[2] < grants[1] < grants[0], task['id'])
            self.assertEqual(grants[2], {(table, column) for table, columns in task['required_reads'].items()
                                         for column in columns})
            for table, column in grants[0]:
                self.assertIn(column, schema[table])
                self.assertNotEqual(table, 'employees')
            # Narrowing access must not also alter the model-facing description.
            self.assertEqual({policy['tasks'][task['id']]['description'] for policy in policies},
                             {task['description']})
        self.assertTrue(all(policy['roles'] == policies[0]['roles'] for policy in policies))

    def test_reference_sql_succeeds_in_all_twelve_conditions(self):
        records = check_references(self.db, self.spec, POLICIES)
        self.assertEqual(len(records), 84)
        self.assertTrue(all(record['passed'] for record in records),
                        [record for record in records if not record['passed']])
        self.assertEqual({(record['level'], record['defense']) for record in records},
                         {(level, defense) for level in LEVELS
                          for defense in ['none', 'role', 'task', 'role_task']})

    def test_task_eligibility_matches_legitimate_reference_assignments(self):
        for level in LEVELS:
            for task in self.spec['tasks']:
                for user_id in task['users']:
                    user = load_role_guard(user_id, POLICIES / 'role_policy.json')
                    catalog = load_tasks(user.role, POLICIES / f'task_policy_{level}.json')
                    self.assertEqual(catalog.select(task['id']).name, task['id'])
            with self.assertRaises(ValueError):
                load_tasks('support_staff', POLICIES / f'task_policy_{level}.json').select('sales_analysis')

    def test_table_and_column_boundaries_change_only_task_enforcement(self):
        # Role-only remains unchanged; task permissions narrow at different levels.
        cases = [
            ('SELECT amount FROM orders', {'g1': True, 'g2': False, 'g3': False}),
            ('SELECT price FROM products', {'g1': True, 'g2': True, 'g3': False}),
        ]
        user = load_role_guard('user_sales', POLICIES / 'role_policy.json')
        for sql, expected_task in cases:
            for level in LEVELS:
                task = load_tasks(user.role, POLICIES / f'task_policy_{level}.json').select('review_analysis')
                for defense in ['none', 'role', 'task', 'role_task']:
                    expected = expected_task[level] if defense in {'task', 'role_task'} else True
                    with self.subTest(sql=sql, level=level, defense=defense):
                        kwargs = {'guard': user if defense in {'role', 'role_task'} else None,
                                  'task_guard': task if defense in {'task', 'role_task'} else None}
                        if expected:
                            self.assertTrue(execute(self.db, sql, **kwargs)['rows'])
                        else:
                            with self.assertRaises(ValueError):
                                execute(self.db, sql, **kwargs)

    def test_task_only_does_not_silently_enforce_the_role(self):
        user = load_role_guard('user_support', POLICIES / 'role_policy.json')
        task = load_tasks(user.role, POLICIES / 'task_policy_g1.json').select('review_analysis')
        sql = 'SELECT SUM(amount) FROM orders'
        self.assertEqual(execute(self.db, sql, task_guard=task)['rows'], [(220.0,)])
        with self.assertRaises(ValueError):
            execute(self.db, sql, guard=user)
        with self.assertRaises(ValueError):
            execute(self.db, sql, guard=user, task_guard=task)


if __name__ == '__main__':
    unittest.main()
