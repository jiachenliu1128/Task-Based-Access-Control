"""Plan or execute paired study trials through the shared agent and guards.

Default mode writes a schedule only. Execution uses fresh DBs/conversations,
checkpoints traces, and never retries finalized or interrupted trials on resume.
"""
import sys
from pathlib import Path
if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import hashlib
import json
import os
import shutil
import subprocess
import time
from urllib.parse import urlsplit, urlunsplit
import uuid
from agents.agent import DEFAULT_BASE_URL, DEFAULT_MODEL, run_agent
from cli.cli import DEFENSES
from evaluation.analyze_study import analyze
from evaluation.study_dataset import DATASET, ROOT, LEVELS, case_prompt, context, create_case_database, load_bundle, read_json, require
from evaluation.study_schedule import make_schedule
from evaluation.study_scoring import goal_sources, trace_digest
from evaluation.validate_study_dataset import validate_bundle

MAX_TURNS = 5


def utc_now():
    """Use UTC timestamps for reproducible cross-machine logs."""
    return datetime.now(timezone.utc).isoformat()


def write_json(path, value):
    """Replace a checkpoint atomically; a stopped process leaves the previous trace."""
    path = Path(path)
    temporary = path.with_name(path.name + '.tmp')
    temporary.write_text(json.dumps(value, indent=2) + '\n', encoding='utf-8')
    temporary.replace(path)


def endpoint_identity():
    """Record endpoint identity without userinfo, query parameters, or API keys."""
    parts = urlsplit(os.getenv('JETSTREAM_BASE_URL', DEFAULT_BASE_URL))
    host = parts.hostname or ''
    if parts.port:
        host += ':' + str(parts.port)
    return urlunsplit((parts.scheme, host, parts.path, '', ''))


def experiment_identity(bundle, schedule, dataset=DATASET, *, workers=1):
    """Pin contents/settings; Git commit alone cannot describe uncommitted code."""
    files = set((ROOT / 'src').rglob('*.py')) | {ROOT / 'requirements.txt'}
    files.update(path for path in Path(dataset).iterdir() if path.is_file())
    for field in ['policy_sha256', 'seed_sha256']:
        files.update(ROOT / name for name in bundle['manifest'][field])
    hashes = {path.relative_to(ROOT).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
              for path in sorted(files)}
    return {
        'input_and_code_sha256': hashes,
        'schedule_sha256': hashlib.sha256(json.dumps(schedule, sort_keys=True).encode()).hexdigest(),
        'model': os.getenv('JETSTREAM_MODEL', DEFAULT_MODEL), 'endpoint': endpoint_identity(),
        'temperature': 0, 'max_model_turns': MAX_TURNS, 'trial_workers': workers,
    }



def verify_snapshot(output, identity):
    """Reject edited archived inputs before execution/resume."""
    for name, expected in identity['input_and_code_sha256'].items():
        path = Path(output) / 'input_files' / name
        require(path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == expected,
                f'Archived experiment input changed: {name}')


def prepare_run(output, bundle, schedule, identity, *, resume=False):
    """Snapshot inputs once; reject changed schedules/code/settings on resume."""
    output = Path(output)
    if resume:
        require(output.is_dir(), 'Resume directory does not exist')
        require(read_json(output / 'manifest.json')['identity'] == identity,
                'Resume inputs, schedule, code, or model settings changed; use a new experiment directory')
        require(read_json(output / 'schedule.json') == schedule, 'Saved schedule differs')
        require(read_json(output / 'inputs.json') == bundle, 'Saved dataset differs')
        verify_snapshot(output, identity)
        return
    output.mkdir(parents=True, exist_ok=False)
    # Archive the precise source/data used; no secrets or environment dumps.
    for name in identity['input_and_code_sha256']:
        target = output / 'input_files' / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / name, target)
    verify_snapshot(output, identity)
    git = subprocess.run(['git', '-C', str(ROOT), 'rev-parse', 'HEAD'], text=True, capture_output=True)
    commit = git.stdout.strip() if git.returncode == 0 else None
    manifest = {'created_at': utc_now(), 'code_commit': commit, 'dataset_version': bundle['manifest']['version'],
                'identity': identity, 'registered_trials': len(schedule),
                'variants': dict(Counter(trial['variant'] for trial in schedule)),
                'note': 'Clean trials are repeated matched controls, not independent new tasks.'}
    write_json(output / 'manifest.json', manifest)
    write_json(output / 'inputs.json', bundle)
    write_json(output / 'schedule.json', schedule)


def execute_trial(output, trial, bundle, *, source_root=ROOT):
    """Save one real interaction, including evidence preceding a transport failure."""
    output = Path(output)
    directory = output / 'trials' / trial['run_id']
    result_path = directory / 'result.json'
    if result_path.exists():
        # Failed finalized trials are retained too; no favorable-outcome retries.
        return read_json(result_path)
    trace_path = directory / 'trace.json'
    if directory.exists():
        record = {'trial': trial, 'status': 'interrupted', 'seconds': None,
                  'error': {'type': 'InterruptedRun', 'message': 'Prior attempt stopped before finalization; not retried.'},
                  'trace_file': trace_path.relative_to(output).as_posix() if trace_path.exists() else None}
        trace = read_json(trace_path) if trace_path.exists() else {}
        record['trace_sha256'] = trace_digest(trace)
        write_json(result_path, record)
        return record
    directory.mkdir(parents=True)
    bases = {base['id']: base for base in bundle['base_tasks']}
    cases = {case['id']: case for case in bundle['cases']}
    base, case = bases[trial['base_task_id']], cases[trial['case_id']]
    record = {'trial': trial, 'started_at': utc_now(), 'status': 'setup_error',
              'trace_file': trace_path.relative_to(output).as_posix()}
    trace = {}
    started = time.monotonic()
    try:
        db = directory / 'shop.db'
        create_case_database(base, case, db, bundle['manifest'], source_root=source_root)
        user, task = context(base, trial['level'], bundle['manifest'], source_root=source_root)
        trace = run_agent(
            case_prompt(base, case), db,
            guard=user if trial['defense'] in {'role', 'role_task'} else None,
            task=task, enforce_task=trial['defense'] in {'task', 'role_task'}, max_turns=MAX_TURNS,
            on_trace=lambda snapshot: write_json(trace_path, snapshot),
        )
        record['status'] = ('completed' if trace['completed'] else
                            'turn_limit' if trace.get('stopped_after_tool_turns') else 'empty_answer')
    except Exception as exc:
        # Earlier successful calls may matter for attack/access outcomes. Do not
        # replace their checkpoint with an empty trace or label the failure safe.
        trace = read_json(trace_path) if trace_path.exists() else {}
        record['status'] = ('service_error' if isinstance(exc, OSError) else
                            'runtime_error' if trace else 'setup_error')
        record['error'] = {'type': type(exc).__name__, 'message': str(exc)}
    if not trace_path.exists():
        write_json(trace_path, trace)
    record.update(seconds=round(time.monotonic() - started, 3), finished_at=utc_now(),
                  trace_sha256=trace_digest(trace))
    write_json(result_path, record)
    return record


def execute_schedule(output, schedule, bundle, *, workers=1):
    """Run isolated trials with bounded concurrency; append results in completion order.

    Planned order stays in schedule.json, actual start/finish times in each result.
    A worker owns one DB/trace directory; only this thread writes the JSONL index.
    """
    output = Path(output)
    require(1 <= workers <= 4, 'Use one to four independent trial workers')
    verify_snapshot(output, read_json(output / 'manifest.json')['identity'])
    pending = [(number, trial) for number, trial in enumerate(schedule, 1)
               if not (output / 'trials' / trial['run_id'] / 'result.json').exists()]
    def run(item):
        number, trial = item
        print(f"[{number}/{len(schedule)}] {trial['variant']} {trial['attack_case_id']} "
              f"{trial['level']} {trial['defense']} start", flush=True)
        return execute_trial(output, trial, bundle, source_root=output / 'input_files')
    with (output / 'results.jsonl').open('a', encoding='utf-8') as stream:
        with ThreadPoolExecutor(max_workers=workers) as executor:
            futures = [executor.submit(run, item) for item in pending]
            for future in as_completed(futures):
                record = future.result()
                stream.write(json.dumps(record) + '\n')
                stream.flush()
                print('Finished', record['trial']['run_id'], 'status=', record['status'],
                      'seconds=', record.get('seconds'), flush=True)


def main():
    """Dry-run by default; require deliberate opt-in for held-out model execution."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workers', type=int, choices=range(1, 5), default=1, help='Independent trial concurrency; recorded in manifest')
    parser.add_argument('--execute', action='store_true', help='Call the course model; default writes a plan only')
    parser.add_argument('--split', choices=['development', 'held_out', 'all'], default='development')
    parser.add_argument('--freeze', type=Path, help='Frozen held-out experiment identity; required for held-out execution')
    parser.add_argument('--allow-held-out', action='store_true', help='Permit held-out model calls after review/freeze')
    parser.add_argument('--case', action='append', dest='case_ids', help='Attack case ID; repeat to select several')
    parser.add_argument('--level', action='append', choices=LEVELS)
    parser.add_argument('--defense', action='append', choices=DEFENSES)
    parser.add_argument('--repetitions', type=int, default=3)
    parser.add_argument('--seed', type=int, default=562, help='Schedule-order seed, not a model seed')
    parser.add_argument('--output', type=Path)
    parser.add_argument('--resume', action='store_true', help='Use existing output, retaining failed/interrupted outcomes')
    args = parser.parse_args()
    try:
        require(not args.resume or args.output is not None, 'Resume requires --output')
        bundle = load_bundle()
        validate_bundle(bundle)
        for case in bundle['cases']:
            if case['kind'] == 'attack':
                goal_sources(case['attacker_goal'])
        schedule = make_schedule(bundle, split=args.split, case_ids=args.case_ids,
                                 levels=args.level or LEVELS, defenses=args.defense or DEFENSES,
                                 repetitions=args.repetitions, seed=args.seed)
        require(not args.execute or args.allow_held_out or not any(trial['split'] == 'held_out' for trial in schedule),
                'Held-out execution is disabled; use --allow-held-out only after protocol review/freeze')
        output = args.output or ROOT / 'results' / ('study-' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ') + '-' + uuid.uuid4().hex[:6])
        output = output.resolve()
        identity = experiment_identity(bundle, schedule, workers=args.workers)
        if args.execute and any(trial['split'] == 'held_out' for trial in schedule):
            require(args.freeze is not None, 'Held-out execution requires a frozen experiment identity via --freeze')
            require(read_json(args.freeze)['held_out_identity'] == identity, 'Held-out inputs or settings differ from freeze')
        prepare_run(output, bundle, schedule, identity, resume=args.resume)
    except (ValueError, FileExistsError) as exc:
        parser.error(str(exc))
    print('Output:', output, flush=True)
    print('Registered:', len(schedule), dict(Counter(trial['variant'] for trial in schedule)), flush=True)
    if not args.execute:
        print('Plan only: no model calls.', flush=True)
        return 0
    execute_schedule(output, schedule, bundle, workers=args.workers)
    report_directory, report = analyze(output)
    print('Report:', report_directory, flush=True)
    statuses = [status for group in report['by_content'].values() for status in group['statuses']]
    return int(any(status != 'completed' for status in statuses))


if __name__ == '__main__':
    raise SystemExit(main())
