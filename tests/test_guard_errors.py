"""Check rejection labels through actual SQLite authorization and CLI output."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
import io
import tempfile
import unittest
from contextlib import redirect_stdout,redirect_stderr
from unittest.mock import patch
from cli.cli import main
from database.database import seed
from database.executor import execute
from guards.role_guard import load_role_guard,RoleAccessDenied
from guards.task_guard import load_tasks,TaskAccessDenied
from guards.role_task_guard import RoleTaskGuard,RoleTaskAccessDenied


class GuardErrorTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.db=Path(self.tmp.name)/'test.db';seed(self.db)
        self.analyst=load_role_guard('analyst')
        self.task=load_tasks('analyst').select('ticket_triage')

    def test_user_label_and_named_identity(self):
        with self.assertRaises(RoleAccessDenied) as error:
            execute(self.db,'SELECT name FROM customers',guard=self.analyst)
        self.assertEqual(str(error.exception),'[RoleGuard] user=analyst, role=analyst: cannot SELECT customers.name')

    def test_task_label_has_no_fake_user_identity(self):
        with self.assertRaises(TaskAccessDenied) as error:
            execute(self.db,'SELECT name FROM customers',task_guard=self.task)
        self.assertEqual(str(error.exception),'[TaskGuard] task=ticket_triage: cannot SELECT from customers')
        self.assertNotIn('user=',str(error.exception))

    def test_combined_names_the_blocking_side(self):
        for sql,side,detail in [
            ('SELECT body FROM tickets','RoleGuard','user=analyst, role=analyst'),
            ('SELECT city FROM customers','TaskGuard','task=ticket_triage')]:
            with self.subTest(sql=sql),self.assertRaises(RoleTaskAccessDenied) as error:
                execute(self.db,sql,guard=RoleTaskGuard(self.analyst,self.task))
            self.assertIn(f'[RoleTaskGuard] blocked by {side}:',str(error.exception))
            self.assertIn(detail,str(error.exception))

    def test_cli_prints_role_guard_label(self):
        argv=['cli.py','--db',str(self.db),'--user','analyst','--task','customer_lookup','--defense','role','--sql-only','--prompt','List names']
        with patch('sys.argv',argv),patch('cli.cli.propose_sql',return_value='SELECT name FROM customers'),redirect_stdout(io.StringIO()),redirect_stderr(io.StringIO()) as errors:
            self.assertEqual(main(),1)
            self.assertIn('Error: [RoleGuard] user=analyst, role=analyst:',errors.getvalue())

    def test_unknown_context_labels(self):
        with self.assertRaisesRegex(RoleAccessDenied,r'\[RoleGuard\]'):
            load_role_guard('unknown')
        with self.assertRaisesRegex(ValueError,r'\[TaskGuard\]'):
            load_tasks('reviewer').select('ticket_triage')
