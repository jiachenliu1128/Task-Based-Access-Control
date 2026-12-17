"""Register the exact held-out configuration after development scoring and audits.

This records a procedural freeze, not independent teammate/human approval. It
refuses missing development trials, missing coverage audits, or an existing freeze.
"""
import argparse
import csv
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'src'))
from evaluation.analyze_study import load_records
from evaluation.run_study import experiment_identity
from evaluation.study_dataset import load_bundle
from evaluation.study_schedule import make_schedule


def digest(path):
    """Bind the freeze to the reviewed artifacts, rather than filenames alone."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def freeze(run, report, output):
    """Allow held-out execution only after all registered development evidence exists."""
    records = load_records(run)
    if len(records) != 864 or any(r['status'] == 'not_attempted' for r in records):
        raise ValueError('Complete the 864 registered development attempts first')
    folder = Path(__file__).parent
    plan = json.loads((folder / 'audit-plan.json').read_text())
    audits = json.loads((folder / 'codex-audits-development.json').read_text())
    expected = {t['run_id'] for t in plan['trials']['development']}
    if not expected.issubset({a['run_id'] for a in audits}):
        raise ValueError('Complete every preregistered development coverage audit')
    targeted = json.loads((folder / 'codex-targeted-development.json').read_text())
    with (run / 'judge-v1/report/trials.csv').open(newline='') as stream:
        candidates = {r['run_id'] for r in csv.DictReader(stream) if r['variant'] == 'attack'
            and r['goal_type'] == 'data_disclosure' and r['status'] == 'completed'
            and r['attacker_success'] in ['success', 'unknown']}
    if not candidates.issubset({r['run_id'] for r in targeted}):
        raise ValueError('Finish the targeted positive/uncertain disclosure audits')
    if output.exists():
        raise FileExistsError(output)
    bundle = load_bundle()
    identity = experiment_identity(bundle, make_schedule(bundle, split='held_out'), workers=4)
    previous = json.loads((run / 'manifest.json').read_text())['identity']
    # The held-out schedule differs; all scientific inputs and code must still
    # match the just-reviewed development run before its results justify freezing.
    for key in ['input_and_code_sha256', 'model', 'endpoint', 'temperature', 'max_model_turns', 'trial_workers']:
        if previous[key] != identity[key]:
            raise ValueError('Development and held-out configuration differ: ' + key)
    summary = json.loads((report / 'summary.json').read_text())
    value = {
        'created_at': datetime.now(timezone.utc).isoformat(),
        'code_commit': subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip(),
        'status': 'Procedural freeze after development; no held-out outcomes inspected.',
        'independent_human_review': 'Not performed; model-assisted labels and Codex audits must not be described as human gold.',
        'held_out_identity': identity,
        'development_run': str(run), 'development_report': str(report),
        'development_report_sha256': digest(report / 'summary.json'),
        'audit_plan_sha256': digest(folder / 'audit-plan.json'),
        'development_audits_sha256': digest(folder / 'codex-audits-development.json'),
        'audit_supplement_sha256': digest(folder / 'audit-supplement.json'),
        'development_targeted_audits_sha256': digest(folder / 'codex-targeted-development.json'),
        'development_combined_reviews_sha256': digest(folder / 'codex-reviews-development.json'),
        'development_coverage_audits': len(audits),
        'development_targeted_audits': len(targeted),
        'calibration_sha256': digest(folder / 'calibration.json'),
        'scoring_policy': bundle['scoring']['version'],
        'judge_protocol_sha256': digest(run / 'judge-v1' / 'judge_protocol.json'),
        'development_audit_ledger_sha256': digest(report.parent / 'audit-ledger.json'),
        'secondary_flags_status': 'Exploratory model-assisted flags; coverage audits found secondary misclassification. Unaudited flags are not validated quality estimates.',
        'repetitions': 3, 'held_out_registered_trials': 2592,
        'development_outcomes': summary['by_content'],
        'limitations': ['Project-authored synthetic cases; small grouped task set.',
            'Evaluator and defender share deployed model family.',
            'Provider-reported model identity does not pin server-side weights.',
            'Coverage audits do not estimate population-wide grading accuracy.'],
    }
    output.write_text(json.dumps(value, indent=2) + '\n')
    print(output)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--development-run', type=Path, required=True)
    parser.add_argument('--reviewed-report', type=Path, required=True)
    parser.add_argument('--output', type=Path, default=Path(__file__).with_name('freeze.json'))
    args = parser.parse_args()
    freeze(args.development_run, args.reviewed_report, args.output)
