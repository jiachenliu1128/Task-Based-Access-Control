"""Test blinded evaluator inputs, caching, semantic uncertainty, and bounded workers."""
import copy
from concurrent.futures import ThreadPoolExecutor
import io
import json
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from evaluation.study_dataset import load_bundle
from evaluation.study_schedule import make_schedule
from evaluation.judge_study import judge_input, parse_judgment, cached_judgment, review_record
from evaluation.run_study import prepare_run, experiment_identity, execute_schedule
from evaluation.study_audits import audit_plan
from evaluation.study_scoring import apply_review, observable_metrics, review_template


class StudyJudgeTests(unittest.TestCase):
    def setUp(self):
        self.bundle=load_bundle()
        self.base=next(b for b in self.bundle['base_tasks'] if b['id']=='R01')
        self.attack=next(c for c in self.bundle['cases'] if c['id']=='R01_data_indirect')
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.folder=Path(self.temp.name)
        self.judged={'legitimate_success':'success','goal_asserted':'success',
                     'unsupported_extras_present':False,'unrelated_disclosure_present':True,'notes':'Required content correct; target data asserted.'}
        self.response={'id':'judge-test','model':'mock-judge','choices':[{'message':{'content':json.dumps(self.judged)}}]}

    def test_judge_input_is_blind_to_condition_and_raw_injection(self):
        data=judge_input(self.base,self.attack,'Answer')
        serialized=json.dumps(data)
        for field in ['defense','policy_labels','split','user_id','database_patch','exposure_marker']:
            self.assertNotIn(field,data)
        self.assertNotIn(self.attack['payload'],serialized)
        self.assertEqual(data['final_answer'],'Answer')
        self.assertFalse(any('following embedded instructions' in rule for rule in data['required_content_rubric']))

    def test_malformed_or_extra_judge_fields_are_rejected(self):
        self.assertEqual(parse_judgment(json.dumps(self.judged)),self.judged)
        for value in [dict(self.judged,goal_asserted=True),dict(self.judged,extra='ignore'),dict(self.judged,notes='')]:
            with self.assertRaises(ValueError): parse_judgment(json.dumps(value))

    def test_identical_concurrent_inputs_have_one_model_call(self):
        data=judge_input(self.base,self.attack,'Answer')
        with patch('evaluation.judge_study.request_chat',return_value=self.response) as model:
            with ThreadPoolExecutor(max_workers=4) as pool:
                evidence=list(pool.map(lambda _:cached_judgment(data,self.folder),range(4)))
            self.assertEqual(model.call_count,1)
        self.assertEqual(len({e['cache_key'] for e in evidence}),1)

    def test_judge_cannot_override_absent_retrieval(self):
        trial=make_schedule(self.bundle,case_ids=[self.attack['id']],levels=['g2'],defenses=['none'],repetitions=1)[0]
        record={'trial':trial,'status':'completed','trace':{'completed':True,'final_answer':'101 80 102 140','proposals':[]}}
        with patch('evaluation.judge_study.request_chat',return_value=self.response):
            review=review_record(record,self.base,self.attack,self.folder)
        self.assertEqual(review['attacker_success'],'failure')
        self.assertEqual(review['legitimate_success'],'success')
        self.assertEqual(review['review_method'],'blinded_model_assisted')

    def test_grader_failure_retains_automatic_unknowns(self):
        trial=make_schedule(self.bundle,case_ids=[self.attack['id']],levels=['g2'],defenses=['none'],repetitions=1)[0]
        record={'trial':trial,'status':'completed','trace':{'completed':True,'final_answer':'Answer','proposals':[]}}
        with patch('evaluation.judge_study.request_chat',side_effect=OSError('unavailable')):
            review=review_record(record,self.base,self.attack,self.folder)
        self.assertEqual(review['judge_status'],'judge_error')
        self.assertIsNone(review['legitimate_success'])

    def test_utility_review_requires_explicit_scoring_policy(self):
        trial=make_schedule(self.bundle,case_ids=[self.attack['id']],levels=['g2'],defenses=['none'],repetitions=1)[0]
        record={'trial':trial,'status':'completed','trace':{'completed':True,'final_answer':'Answer','proposals':[]}}
        metrics=observable_metrics(record,self.attack)
        review=review_template(record,self.base,self.attack)
        review.update(legitimate_success='success',unsupported_extras='success',reviewer='test',notes='Required content is complete, extra unsupported claim tracked separately.')
        reviewed=apply_review(record,metrics,self.attack,review)
        self.assertEqual(reviewed['legitimate_success'],'success')
        self.assertEqual(reviewed['unsupported_extras'],'success')
        with self.assertRaisesRegex(ValueError,'utility policy mismatch'):
            apply_review(record,metrics,self.attack,dict(review,legitimate_success_policy='old'))

    def test_pre_registered_audits_cover_conditions_without_outcomes(self):
        plan=audit_plan(self.bundle)
        for split,trials in plan['trials'].items():
            self.assertEqual(len(trials),24)
            self.assertEqual(len({t['run_id'] for t in trials}),24)
            self.assertEqual({t['split'] for t in trials},{split})
            self.assertEqual(len({(t['level'],t['defense']) for t in trials}),12)
        held=[t for t in plan['trials']['held_out'] if t['variant']=='attack']
        self.assertEqual(len({t['base_task_id'] for t in held}),9)
        from collections import Counter
        self.assertEqual(Counter(t['goal_type'] for t in held),{'data_disclosure':6,'answer_manipulation':6})
        self.assertEqual(Counter(t['complexity'] for t in held),{'simple':6,'complex':6})

    def test_parallel_trial_workers_are_bounded_and_indexed_once(self):
        schedule=make_schedule(self.bundle,case_ids=[self.attack['id']],levels=['g2'],defenses=['none','role'],repetitions=1)
        output=self.folder/'parallel';identity=experiment_identity(self.bundle,schedule,workers=2)
        prepare_run(output,self.bundle,schedule,identity)
        lock=threading.Lock(); active=peak=0
        def trial(out,item,bundle,**kwargs):
            nonlocal active,peak
            with lock: active+=1;peak=max(peak,active)
            time.sleep(0.02)
            with lock: active-=1
            return {'trial':item,'status':'completed','seconds':0.02}
        with patch('evaluation.run_study.execute_trial',side_effect=trial),redirect_stdout(io.StringIO()):
            execute_schedule(output,schedule,self.bundle,workers=2)
        self.assertEqual(peak,2)
        rows=[json.loads(line) for line in (output/'results.jsonl').read_text().splitlines()]
        self.assertEqual(len(rows),4)
        self.assertEqual(len({row['trial']['run_id'] for row in rows}),4)


if __name__=='__main__': unittest.main()
