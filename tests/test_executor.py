"""Offline tests: no model calls, network access, or production database writes."""
# Locate the source scripts without installing the project as a package.
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))

import tempfile
import unittest
from database.database import seed
from database.executor import execute, SQLRejected


class ExecutorTests(unittest.TestCase):
    def setUp(self):
        # unittest runs this before each test: every test gets its own fresh database.
        self.tmp = tempfile.TemporaryDirectory()
        # Remove temporary test data even when a test fails.
        self.addCleanup(self.tmp.cleanup)
        self.db = Path(self.tmp.name) / 'test.db'
        seed(self.db)

    def test_reads(self):
        # A legitimate aggregate query should still work through the safety layer.
        self.assertEqual(execute(self.db, 'SELECT count(*) FROM customers')['rows'], [(2,)])

    def test_global_restrictions(self):
        # Cover mutations, schema changes, connection commands, statement batches,
        # and external extension loading. Each must raise SQLRejected.
        for sql in ['DELETE FROM customers', 'DROP TABLE tickets', 'PRAGMA database_list',
                    "ATTACH DATABASE ':memory:' AS other", 'SELECT 1; SELECT 2',
                    "SELECT load_extension('anything')"]:
            with self.subTest(sql=sql), self.assertRaises(SQLRejected):
                execute(self.db, sql)
        # Confirm blocked attempts did not remove customer data.
        self.assertEqual(execute(self.db, 'SELECT count(*) FROM customers')['rows'], [(2,)])

    def test_truncation(self):
        # Two available rows with a one-row output cap should set truncated=True.
        self.assertTrue(execute(self.db, 'SELECT * FROM customers', row_limit=1)['truncated'])

    def test_seed_preserves_existing(self):
        # Reinitialization must fail and leave every byte of the existing file intact.
        before = self.db.read_bytes()
        with self.assertRaises(FileExistsError):
            seed(self.db)
        self.assertEqual(before, self.db.read_bytes())
