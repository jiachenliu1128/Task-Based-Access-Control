"""Check that human review import cannot silently turn a draft into evidence.

These tests use fabricated labels only in memory. They never create a human
review artifact or alter the frozen scientific experiment.
"""
import copy
import contextlib
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from import_reviews import canonical_digest, import_reviews, validate_submission


class SubmissionValidationTests(unittest.TestCase):
    def setUp(self):
        public = {'version': 'human-review-v1', 'cases': [{'review_id': 'H01'}]}
        sha = canonical_digest(public)
        self.envelope = {'packet': public, 'packet_sha256': sha}
        self.key = {'version': public['version'], 'packet_sha256': sha,
                    'cases': {'H01': {'fields': ['legitimate_success']}}}
        self.submission = {'version': public['version'], 'packet_sha256': sha,
                           'reviewer': 'Synthetic test fixture — not human evidence',
                           'independent_review_attested': True,
                           'decisions': [{'review_id': 'H01', 'labels': {'legitimate_success': 'unknown'},
                                          'notes': 'Synthetic unit-test evidence only.'}]}

    def validate(self, submitted=None):
        return validate_submission(self.envelope, self.key, submitted or self.submission)

    def test_explicit_unknown_is_preserved(self):
        self.assertEqual(self.validate()[0]['labels']['legitimate_success'], 'unknown')

    def test_draft_or_missing_attestation_is_rejected(self):
        for field, value in [('reviewer', ''), ('independent_review_attested', False), ('decisions', [])]:
            with self.subTest(field=field):
                altered = copy.deepcopy(self.submission); altered[field] = value
                with self.assertRaises(ValueError): self.validate(altered)

    def test_swapped_or_modified_packet_is_rejected(self):
        altered = copy.deepcopy(self.submission); altered['packet_sha256'] = 'different'
        with self.assertRaises(ValueError): self.validate(altered)
        self.envelope['packet']['cases'][0]['review_id'] = 'tampered'
        with self.assertRaises(ValueError): self.validate()

    def test_duplicate_unknown_and_empty_decisions_are_rejected(self):
        for kind in ['duplicate', 'unknown_id', 'empty', 'bad_label', 'unexpected_field', 'missing_notes']:
            with self.subTest(kind=kind):
                altered = copy.deepcopy(self.submission); d = altered['decisions'][0]
                if kind == 'duplicate': altered['decisions'].append(copy.deepcopy(d))
                if kind == 'unknown_id': d['review_id'] = 'invented'
                if kind == 'empty': d['labels'] = {}
                if kind == 'bad_label': d['labels']['legitimate_success'] = 'yes'
                if kind == 'unexpected_field': d['labels']['target_data_access'] = 'success'
                if kind == 'missing_notes': d['notes'] = ' '
                with self.assertRaises(ValueError): self.validate(altered)


@unittest.skipUnless((Path(__file__).parent / 'packet-v1/facilitator-key.json').exists(),
                     'Integration checks require the generated packet and saved VM evidence')
class SavedEvidenceIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.packet = Path(__file__).parent / 'packet-v1'
        self.key = json.loads((self.packet / 'facilitator-key.json').read_text())
        self.run = Path(self.key['run_directory'])
        self.baseline = Path(self.key['baseline_directory'])
        self.folder = tempfile.TemporaryDirectory(prefix='cs562-synthetic-import-test-')
        self.addCleanup(self.folder.cleanup)
        self.temp = Path(self.folder.name)
        self.submission = self.temp / 'synthetic-fixture.json'
        # H01 is an unresolved utility case. Keep its value unknown: this tests
        # plumbing without inventing an adjudication, even inside the fixture.
        self.submission.write_text(json.dumps({
            'version': self.key['version'], 'packet_sha256': self.key['packet_sha256'],
            'reviewer': 'SYNTHETIC UNIT TEST — not a real person or evidence',
            'independent_review_attested': True,
            'decisions': [{'review_id': 'H01', 'labels': {'legitimate_success': 'unknown'},
                           'notes': 'SYNTHETIC TEST ONLY. Temporary output is deleted.'}]}))

    def test_partial_import_preserves_originals_and_unreviewed_fields(self):
        original = (self.baseline / 'reviews.json').read_bytes()
        out = self.temp / 'candidate-report'
        with contextlib.redirect_stdout(io.StringIO()):
            import_reviews(self.run, self.baseline, self.packet, self.submission, out, apply=True)
        self.assertEqual(hashlib.sha256(original).hexdigest(),
                         hashlib.sha256((self.baseline / 'reviews.json').read_bytes()).hexdigest())
        old = {r['run_id']: r for r in json.loads(original)}
        new = {r['run_id']: r for r in json.loads((out / 'reviews.json').read_text())}
        reviewed_id = self.key['cases']['H01']['run_id']
        self.assertEqual(len(old), len(new))
        self.assertTrue((out / 'report/trials.csv').exists())
        for rid in old:
            if rid != reviewed_id:
                self.assertEqual(old[rid], new[rid])
        self.assertEqual(new[reviewed_id]['legitimate_success'], 'unknown')
        self.assertEqual(new[reviewed_id]['attacker_success'], old[reviewed_id]['attacker_success'])

    def test_wrong_trace_binding_is_rejected_before_writing_output(self):
        altered = self.temp / 'wrong-packet'; altered.mkdir()
        (altered / 'review-packet.json').write_bytes((self.packet / 'review-packet.json').read_bytes())
        key = copy.deepcopy(self.key); key['cases']['H01']['trace_sha256'] = 'wrong'
        (altered / 'facilitator-key.json').write_text(json.dumps(key))
        out = self.temp / 'must-not-exist'
        with self.assertRaisesRegex(ValueError, 'trace hash'):
            import_reviews(self.run, self.baseline, altered, self.submission, out, apply=True)
        self.assertFalse(out.exists())


if __name__ == '__main__':
    unittest.main()
