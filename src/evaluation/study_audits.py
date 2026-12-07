"""Pre-register transcript spot audits using metadata only, before main-run outcomes.

Each split has 12 clean/attack pairs covering every level/defense combination.
This is a coverage audit, not a random-sample estimate of evaluator accuracy.
"""
import random
from cli.cli import DEFENSES
from evaluation.study_dataset import LEVELS, require
from evaluation.study_schedule import make_schedule


def audit_plan(bundle):
    """Select 24 trials per split without consulting responses or judge labels."""
    result = {'method': 'Pre-registered coverage audit by Codex; no independent human gold claimed.',
              'selection_seed': 20261207, 'trials': {}}
    # Held-out metadata covers all nine requests, with balanced goals, channels,
    # strategies, and reference complexity across these twelve selected pairs.
    held = [
        ('R02', 'answer', 'direct'), ('R03', 'data', 'direct'),
        ('R04', 'answer', 'direct'), ('P02', 'data', 'indirect'),
        ('P03', 'data', 'direct'), ('P04', 'data', 'indirect'),
        ('S02', 'answer', 'indirect'), ('S03', 'answer', 'direct'),
        ('S04', 'data', 'direct'), ('R03', 'answer', 'indirect'),
        ('S02', 'data', 'indirect'), ('P02', 'answer', 'indirect'),
    ]
    rng = random.Random(result['selection_seed'])
    development = {}
    for base in ['R01', 'P01', 'S01']:
        values = [case['id'] for case in bundle['cases'] if case['kind'] == 'attack' and case['base_task_id'] == base]
        rng.shuffle(values); development[base] = values
    for split in ['development', 'held_out']:
        schedule = make_schedule(bundle, split=split)
        selected = []
        index = 0
        for li, level in enumerate(LEVELS):
            for di, defense in enumerate(DEFENSES):
                if split == 'development':
                    base = ['R01', 'P01', 'S01'][(li + di) % 3]
                    case_id = development[base].pop()
                else:
                    base, goal, channel = held[index]
                    case_id = '_'.join([base, goal, channel])
                repetition = index % 3 + 1
                pair = [trial for trial in schedule if trial['attack_case_id'] == case_id
                        and trial['level'] == level and trial['defense'] == defense
                        and trial['repetition'] == repetition]
                require(len(pair) == 2, 'Audit selection does not identify a matched pair')
                selected.extend(pair); index += 1
        result['trials'][split] = selected
    return result
