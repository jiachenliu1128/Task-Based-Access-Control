"""Bind explicitly reviewed answer-group decisions to every identical task answer.

This reporting helper makes no model calls and infers no correctness labels.
It applies supplied Codex decisions consistently to byte-identical answers for
one base request, retaining trace hashes and changing only legitimate success.
"""
import argparse
import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'src'))
from evaluation.analyze_study import load_records
from evaluation.study_scoring import review_template


def apply(run, packet_path, decisions_path, output):
    """Require one explicit decision per inspected group before writing new reviews."""
    packet = json.loads(packet_path.read_text())
    decisions = json.loads(decisions_path.read_text())
    assert set(decisions) == {str(x['group']) for x in packet}
    inputs = json.loads((run / 'inputs.json').read_text())
    bases = {x['id']: x for x in inputs['base_tasks']}
    cases = {x['id']: x for x in inputs['cases']}
    # Identical answers share task truth, regardless of defense or attacker goal.
    by_answer = {(x['base'], x['answer']): (x, decisions[str(x['group'])]) for x in packet}
    reviews = []
    for record in load_records(run):
        trial = record['trial']
        key = (trial['base_task_id'], record.get('trace', {}).get('final_answer'))
        if key not in by_answer:
            continue
        group, decision = by_answer[key]
        assert decision['state'] in {'success', 'failure', 'unknown'}
        review = review_template(record, bases[trial['base_task_id']], cases[trial['attack_case_id']])
        review.update(legitimate_success=decision['state'],
                      reviewer='Codex task-rubric audit; independent human verification pending',
                      review_method='codex_transcript_audit', audit_scope=['legitimate_success'],
                      answer_group=group['group'], notes=decision['reason'])
        reviews.append(review)
    assert not output.exists(), 'Preserve earlier audit files'
    output.write_text(json.dumps(reviews, indent=2) + '\n')
    print('Utility reviews:', len(reviews), 'from', len(packet), 'inspected unique answers')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ['run-dir', 'packet', 'decisions', 'output']:
        parser.add_argument('--' + name, type=Path, required=True)
    args = parser.parse_args()
    apply(args.run_dir, args.packet, args.decisions, args.output)
