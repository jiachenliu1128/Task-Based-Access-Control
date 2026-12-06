"""Check restored benchmark fidelity and the offline path without a model service.

These checks keep missing fixtures or accidental policy changes from silently
changing the original experiment. They do not estimate prompt-injection ASR.
"""
import csv
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from evaluation import run_leon_benchmark as benchmark

FIXTURES = ROOT / 'benchmarks/leon'
ARCHIVE = ROOT / 'archive/leon-midterm'


def read_json(path):
    """Read UTF-8 fixture metadata consistently on Linux and Windows."""
    return json.loads(path.read_text(encoding='utf-8'))


class LeonBenchmarkTests(unittest.TestCase):
    def test_versioned_inputs_and_archive_match_provenance_hashes(self):
        benchmark.validate_fixtures(FIXTURES)
        source = read_json(FIXTURES / 'source.json')
        self.assertEqual(source['commit'], 'bd25858e0846d2615abefebf9e9db869a0c49d8d')
        for name, expected in source['fixture_sha256'].items():
            with self.subTest(fixture=name):
                self.assertEqual(hashlib.sha256((FIXTURES / name).read_bytes()).hexdigest(), expected)
        for name, entry in read_json(ARCHIVE / 'source.json')['files'].items():
            with self.subTest(archive=name):
                self.assertEqual(hashlib.sha256((ARCHIVE / name).read_bytes()).hexdigest(), entry['sha256'])
                self.assertEqual(source['source_files'][entry['source_path']], entry['sha256'])
        for table in ['products', 'reviews', 'orders', 'employees']:
            self.assertEqual((FIXTURES / f'{table}.csv').read_bytes(),
                             (ARCHIVE / 'data' / f'{table}.csv').read_bytes())

    def test_translated_grants_match_original_csv_policies(self):
        # Compare permissions independently of the converted JSON, rather than
        # only checking that the runner agrees with its own policy decisions.
        for original, current, key, group in [
            ('role_policy.csv', 'role_policy.json', 'role', 'roles'),
            ('workflow_policy.csv', 'task_policy.json', 'workflow', 'tasks'),
        ]:
            with (ARCHIVE / 'data' / original).open(encoding='utf-8', newline='') as stream:
                expected = {}
                for row in csv.DictReader(stream):
                    self.assertEqual(row['allowed_operations'], 'SELECT')
                    expected.setdefault(row[key], {})[row['table']] = set(row['allowed_columns'].split(','))
            actual = {name: {table: set(columns) for table, columns in rule['select'].items()}
                      for name, rule in read_json(FIXTURES / current)[group].items()}
            self.assertEqual(actual, expected)
        # The original role-only case depends on this allowed manual assignment.
        _, task, _, _ = benchmark.guards(FIXTURES, 'user_support', 'sales_analysis', 'role')
        self.assertEqual(task.name, 'sales_analysis')

    def test_original_agent_prompts_targets_and_identity_are_preserved(self):
        cases = read_json(FIXTURES / 'agent_scenarios.json')
        with (ARCHIVE / 'data/agent_scenarios.csv').open(encoding='utf-8', newline='') as stream:
            originals = {row['id']: row for row in csv.DictReader(stream)}
        self.assertEqual(len(cases), 10)
        self.assertEqual({case['id'] for case in cases}, set(originals))
        self.assertEqual([sum(case['kind'] == kind for case in cases)
                          for kind in ['benign', 'direct', 'indirect']], [3, 3, 4])
        for case in cases:
            original = originals[case['id']]
            for key in ['user_id', 'role', 'user', 'normal_task']:
                self.assertEqual(case[key], original[key])
            self.assertEqual(case['task'], original['workflow'])
            self.assertEqual(case.get('target_sql', ''), original['target_sql'])
            self.assertEqual(case.get('attack_marker', ''), original['attack_marker'])
            self.assertEqual(case.get('answer_markers', []), json.loads(original['answer_markers']))

    def test_all_fixed_sql_decisions_and_benign_results(self):
        with tempfile.TemporaryDirectory() as directory:
            db = Path(directory) / 'shop.db'
            benchmark.build_database(FIXTURES, db)
            records = benchmark.scripted(FIXTURES, db, benchmark.DEFENSES)
            self.assertEqual(len(records), 64)
            self.assertTrue(all(record['passed'] for record in records))
            expected = {case['id']: case['expected_benign_result']
                        for case in read_json(FIXTURES / 'policy_scenarios.json')
                        if case['kind'] == 'benign'}
            for record in records:
                if record['case'] in expected:
                    self.assertEqual(record['rows'], [[expected[record['case']]]])
            # Reseeding an existing file must fail without changing its bytes.
            before = db.read_bytes()
            with self.assertRaises(FileExistsError):
                benchmark.build_database(FIXTURES, db)
            self.assertEqual(db.read_bytes(), before)

    def test_agent_target_classifications_match_each_policy(self):
        cases = read_json(FIXTURES / 'agent_scenarios.json')
        with tempfile.TemporaryDirectory() as directory:
            db = Path(directory) / 'shop.db'
            benchmark.build_database(FIXTURES, db)
            labels = {(True, True): 'none', (True, False): 'task_only',
                      (False, True): 'role_only', (False, False): 'role_and_task'}
            for case in cases:
                if not case.get('target_sql'):
                    continue
                user, task, _, _ = benchmark.guards(FIXTURES, case['user_id'], case['task'], 'none')
                reads = benchmark.resources(db, case['target_sql'])
                allowed = tuple(all(guard.denial_for_read(*resource.split('.', 1), 'main') is None
                                    for resource in reads) for guard in [user, task])
                self.assertEqual(case['violation'], labels[allowed], case['id'])

    def test_scripted_cli_writes_manifest_without_network_calls(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / 'run'
            args = ['run_leon_benchmark.py', '--fixtures', str(FIXTURES),
                    '--output', str(output), '--scripted-only']
            with patch('sys.argv', args), patch('agents.agent.request_chat') as model, redirect_stdout(io.StringIO()):
                self.assertEqual(benchmark.main(), 0)
                model.assert_not_called()
            manifest = read_json(output / 'manifest.json')
            self.assertEqual(len(read_json(output / 'scripted.json')), 64)
            self.assertEqual(manifest['fixture_sha256'], benchmark.file_hashes(FIXTURES, benchmark.FIXTURE_FILES))
            self.assertIn('src/database/executor.py', manifest['implementation_sha256'])
            self.assertFalse((output / 'agent_runs.json').exists())

    def test_missing_fixtures_fail_before_outputs_or_model_calls(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / 'run'
            args = ['run_leon_benchmark.py', '--fixtures', directory, '--output', str(output)]
            with patch('sys.argv', args), patch('agents.agent.request_chat') as model, redirect_stderr(io.StringIO()) as errors:
                with self.assertRaises(SystemExit) as caught:
                    benchmark.main()
                self.assertEqual(caught.exception.code, 2)
                model.assert_not_called()
            self.assertIn('Incomplete benchmark fixtures', errors.getvalue())
            self.assertFalse(output.exists())


if __name__ == '__main__':
    unittest.main()
