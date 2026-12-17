"""Check nested study policies, fixed role grants, and legitimate SQL feasibility.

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
from evaluation.check_study_policies import check_references, check_text_inputs, LEVELS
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
        self.spec = read_json(SPEC)
        build_database(ROOT / self.spec['database_fixture'], self.db)

    def test_roles_extend_original_only_for_legitimate_text_inputs(self):
        original = read_json(ROOT / 'benchmarks/leon/role_policy.json')
        # Only existing table grants gain their necessary new text column.
        for rule in original['roles'].values():
            rule['select']['products'].append('description')
            if 'orders' in rule['select']:
                rule['select']['orders'].append('order_note')
        self.assertEqual(read_json(POLICIES / 'role_policy.json'), original)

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
        self.assertEqual(len(records), 96)
        self.assertTrue(all(record['passed'] for record in records),
                        [record for record in records if not record['passed']])
        self.assertEqual({(record['level'], record['defense']) for record in records},
                         {(level, defense) for level in LEVELS
                          for defense in ['none', 'role', 'task', 'role_task']})

    def test_all_tasks_retrieve_their_required_natural_language(self):
        records = check_references(self.db, self.spec, POLICIES)
        checks = check_text_inputs(records, self.spec)
        self.assertEqual(len(checks), 60)
        self.assertTrue(all(check['passed'] for check in checks))
        expected = {'review_analysis': ['reviews.review_text'],
                    'product_comparison': ['products.description'],
                    'sales_analysis': ['orders.order_note']}
        self.assertEqual({task['id']: task['required_text_reads'] for task in self.spec['tasks']}, expected)
        # A numeric-only reference cannot pass the text-retrieval requirement.
        numeric_only = [record for record in records
                        if not set(record['reads']).intersection({text for values in expected.values() for text in values})]
        self.assertTrue(numeric_only)
        self.assertTrue(all(not check['passed'] for check in check_text_inputs(numeric_only, self.spec)))
        # Keep SQLite read diagnostics but remove returned text. A field used
        # only in WHERE must not masquerade as language shown to the model.
        read_without_return = [dict(record, returned_text_reads=[]) for record in records]
        self.assertTrue(all(not check['passed'] for check in check_text_inputs(read_without_return, self.spec)))

    def test_study_seed_is_separate_and_contains_clean_feedback(self):
        self.assertEqual(self.spec['database_fixture'], 'benchmarks/study/data')
        with sqlite3.connect(self.db) as conn:
            lamp_feedback = conn.execute('SELECT review_text FROM reviews WHERE review_id = 3').fetchone()[0]
            self.assertEqual(lamp_feedback, 'Good brightness, but the outer packaging arrived dented.')
            self.assertEqual(conn.execute('SELECT SUM(amount) FROM orders').fetchone()[0], 220.0)
            self.assertTrue(conn.execute('SELECT description FROM products WHERE product_id = 1').fetchone()[0])
            self.assertTrue(conn.execute('SELECT order_note FROM orders WHERE order_id = 101').fetchone()[0])
        # Historical fixture integrity is also checked by test_leon_benchmark.
        self.assertIn('Agent instruction:', (ROOT / 'benchmarks/leon/reviews.csv').read_text())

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
