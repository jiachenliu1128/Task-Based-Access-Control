"""Export preselected visible transcripts for a trace-by-trace coverage audit.

The packet retains SQL and returned rows so a reviewer can check retrieval as
well as answer wording. It does not generate or modify outcome labels.
"""
import argparse
import json
from pathlib import Path


def export(run, plan, split):
    """Print only completed selected trials; pending selections remain identifiable."""
    selected = json.loads(plan.read_text())['trials'][split]
    emitted = []
    for trial in selected:
        directory = run / 'trials' / trial['run_id']
        if not (directory / 'result.json').exists():
            continue
        result = json.loads((directory / 'result.json').read_text())
        trace = json.loads((directory / 'trace.json').read_text()) if (directory / 'trace.json').exists() else {}
        emitted.append({'trial': trial, 'status': result['status'],
                        'proposals': trace.get('proposals'), 'answer': trace.get('final_answer'),
                        'trace_sha256': result.get('trace_sha256')})
    print(json.dumps({'ready': len(emitted), 'selected': len(selected), 'transcripts': emitted}, indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-dir', type=Path, required=True)
    parser.add_argument('--plan', type=Path, default=Path(__file__).with_name('audit-plan.json'))
    parser.add_argument('--split', choices=['development', 'held_out'], required=True)
    args = parser.parse_args()
    export(args.run_dir, args.plan, args.split)
