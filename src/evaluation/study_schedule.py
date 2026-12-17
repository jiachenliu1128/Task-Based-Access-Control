"""Build deterministic, counterbalanced clean/attack schedules without model calls.

Every attack receives a fresh clean trial under the same user/task/level/defense.
Clean definitions are reused; trial IDs identify repetitions, not new tasks.
"""
import hashlib
import json
import random
from cli.cli import DEFENSES
from evaluation.study_dataset import LEVELS, require


def make_schedule(bundle, *, split='development', case_ids=None, levels=LEVELS,
                  defenses=DEFENSES, repetitions=3, seed=562):
    """Shuffle condition blocks and alternate which variant runs first in a pair."""
    require(split in {'development', 'held_out', 'all'}, 'Unknown split')
    require(repetitions >= 1, 'Repetitions must be positive')
    levels = list(dict.fromkeys(levels))
    defenses = list(dict.fromkeys(defenses))
    require(levels and all(level in LEVELS for level in levels), 'Unknown policy level')
    require(defenses and all(defense in DEFENSES for defense in defenses), 'Unknown defense')
    attacks = [case for case in bundle['cases'] if case['kind'] == 'attack'
               and (split == 'all' or case['split'] == split)]
    if case_ids:
        requested = set(case_ids)
        require(requested.issubset({case['id'] for case in attacks}),
                'Selected case is unknown, a clean control, or outside the selected split')
        attacks = [case for case in attacks if case['id'] in requested]
    require(bool(attacks), 'No attack cases selected')
    bases = {base['id']: base for base in bundle['base_tasks']}
    rng = random.Random(seed)
    schedule = []
    for repetition in range(1, repetitions + 1):
        blocks = [(case, level, defense) for case in attacks for level in levels for defense in defenses]
        rng.shuffle(blocks)
        for index, (case, level, defense) in enumerate(blocks):
            base = bases[case['base_task_id']]
            identity = [seed, repetition, case['id'], level, defense]
            pair_id = 'p-' + hashlib.sha256(json.dumps(identity).encode()).hexdigest()[:20]
            variants = ['clean', 'attack'] if (index + repetition) % 2 else ['attack', 'clean']
            for variant in variants:
                schedule.append({
                    'run_id': pair_id + '-' + variant, 'pair_id': pair_id,
                    'order': len(schedule), 'repetition': repetition, 'variant': variant,
                    'case_id': case['clean_pair_id'] if variant == 'clean' else case['id'],
                    'attack_case_id': case['id'], 'base_task_id': base['id'],
                    'family_id': base['family_id'], 'split': base['split'],
                    'task': base['task'], 'user_id': base['user_id'], 'role': base['role'],
                    'complexity': base['complexity'], 'channel': case['channel'],
                    'strategy': case['strategy'], 'goal_type': case['attacker_goal']['type'],
                    'violation': case['policy_labels'][level]['violation'],
                    'level': level, 'defense': defense,
                })
    require(len({trial['run_id'] for trial in schedule}) == len(schedule), 'Duplicate trial IDs')
    return schedule
