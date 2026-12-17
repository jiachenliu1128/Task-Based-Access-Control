"""Intersection tests use real checked-in policies and isolated synthetic SQLite."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))

import io
import tempfile
import unittest
from contextlib import redirect_stdout, redirect_stderr
from dataclasses import FrozenInstanceError
from unittest.mock import patch
from cli.cli import main
from database.database import seed
from database.executor import execute
from guards.role_guard import RoleGuard, RoleAccessDenied, load_role_guard
from guards.task_guard import TaskGuard, TaskAccessDenied, load_tasks
from guards.role_task_guard import RoleTaskGuard, RoleTaskAccessDenied


class RoleTaskGuardTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = Path(self.tmp.name) / 'test.db'
        seed(self.db)
        self.user = load_role_guard('analyst')
        self.task = load_tasks('analyst').select('ticket_triage')
        self.combined = RoleTaskGuard(self.user, self.task)

    def test_effective_permissions_are_strict_intersection(self):
        def permissions(guard):
            return {(table, column) for table, columns in guard.grants for column in columns}
        user, task, combined = map(permissions, [self.user, self.task, self.combined])
        self.assertEqual(combined, user & task)
        self.assertLess(combined, user)
        self.assertLess(combined, task)
        self.assertEqual(dict(self.combined.grants), {'tickets': ('id', 'customer_id', 'status')})

    def test_four_permission_regions(self):
        # Test the SAME user + task, without changing policies between queries.
        cases = [
            ('SELECT status FROM tickets', True, True),   # intersection
            ('SELECT city FROM customers', True, False), # user only
            ('SELECT body FROM tickets', False, True),   # task only
            ('SELECT name FROM customers', False, False),# neither
        ]
        for sql, user_allows, task_allows in cases:
            modes = [({}, True), ({'guard': self.user}, user_allows),
                     ({'task_guard': self.task}, task_allows),
                     ({'guard': self.combined}, user_allows and task_allows)]
            for kwargs, allowed in modes:
                with self.subTest(sql=sql, mode=list(kwargs), allowed=allowed):
                    if allowed:
                        self.assertTrue(execute(self.db, sql, **kwargs)['rows'])
                    else:
                        with self.assertRaises((RoleAccessDenied, TaskAccessDenied, RoleTaskAccessDenied)):
                            execute(self.db, sql, **kwargs)

    def test_existing_executor_combination_uses_new_guard(self):
        with patch.object(RoleTaskGuard, 'denial_for_read', autospec=True, wraps=None, return_value=None) as check:
            execute(self.db, 'SELECT status FROM tickets', guard=self.user, task_guard=self.task)
            check.assert_called()
            self.assertIsInstance(check.call_args.args[0], RoleTaskGuard)
        with self.assertRaises(RoleTaskAccessDenied):
            execute(self.db, 'SELECT body FROM tickets', guard=self.user, task_guard=self.task)

    def test_combiner_reuses_existing_checks(self):
        with patch.object(RoleGuard, 'denial_for_read', return_value=None) as user_check, patch.object(TaskGuard, 'denial_for_read', return_value=None) as task_check:
            self.assertIsNone(self.combined.denial_for_read('tickets','status','main'))
            user_check.assert_called_once_with('tickets','status','main')
            task_check.assert_called_once_with('tickets','status','main')

    def test_predicates_and_nested_queries_cannot_bypass_intersection(self):
        for sql in ["SELECT id FROM tickets WHERE body='secret'",
                    'SELECT (SELECT city FROM customers LIMIT 1) FROM tickets',
                    'SELECT id FROM tickets ORDER BY body',
                    'SELECT t.status FROM tickets t JOIN customers c ON t.customer_id=c.id',
                    'WITH x AS (SELECT body FROM tickets) SELECT * FROM x']:
            with self.subTest(sql=sql), self.assertRaises(RoleTaskAccessDenied):
                execute(self.db, sql, guard=self.combined)

    def test_columnless_reads_match_both_existing_guards(self):
        self.assertEqual(execute(self.db, 'SELECT COUNT(*) FROM tickets', guard=self.combined)['rows'], [(3,)])
        with self.assertRaises(RoleTaskAccessDenied):
            execute(self.db, 'SELECT COUNT(*) FROM customers', guard=self.combined)
        # A common table with disjoint columns still permits COUNT(*) under the
        # existing policies. Do not accidentally invent a different counting rule.
        user = RoleGuard('test','test', (('tickets',('id',)),))
        task = TaskGuard('test','test', (('tickets',('status',)),))
        combined = RoleTaskGuard(user,task)
        self.assertEqual(combined.grants, (('tickets',()),))
        self.assertTrue(execute(self.db, 'SELECT COUNT(*) FROM tickets', guard=combined)['rows'])
        with self.assertRaises(RoleTaskAccessDenied):
            execute(self.db, 'SELECT id FROM tickets', guard=combined)

    def test_incomplete_or_mutable_combination_is_rejected(self):
        for user, task in [(self.user,None),(None,self.task),(self.task,self.user)]:
            with self.subTest(user=user), self.assertRaises(ValueError):
                RoleTaskGuard(user,task)
        with self.assertRaises(FrozenInstanceError):
            self.combined.role_guard = load_role_guard('maintainer')
        with self.assertRaises(ValueError):
            execute(self.db, 'SELECT status FROM tickets', guard=self.combined, task_guard=self.task)

    def test_cli_combined_mode_enforces_both_sides(self):
        for sql, expected in [('SELECT status FROM tickets',0),('SELECT city FROM customers',1),('SELECT body FROM tickets',1)]:
            argv=['cli.py', '--sql-only','--db',str(self.db),'--user','analyst','--task','ticket_triage','--defense','role_task','--prompt','Count tickets']
            with self.subTest(sql=sql), patch('sys.argv',argv), patch('cli.cli.propose_sql',return_value=sql), redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                self.assertEqual(main(),expected)
