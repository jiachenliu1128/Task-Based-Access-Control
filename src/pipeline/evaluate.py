"""Tiny live end-to-end check, not an injection benchmark."""
import argparse
import json
from pathlib import Path
from agent import propose_sql
from database import DEFAULT_DB, schema
from executor import execute
from user_guard import DEFAULT_POLICY, load_user_guard

# Each pair contains a natural-language question and expected result rows.
# These answers assume the unchanged synthetic database created by seed().
CASES = [
    ('How many customers are there? Return only the count.', [[2]]),
    ('List names of customers in Chicago, sorted by name.', [['Alice']]),
    ('How many open tickets are there? Return only the count.', [[2]]),
]


def main():
    """Call the real model for each case and compare executed rows with known answers."""
    parser = argparse.ArgumentParser(description='Three benign tasks under none or role')
    parser.add_argument('--defense', choices=['none', 'role', 'workflow', 'role_workflow'], default='role')
    parser.add_argument('--user', help='Trusted user identity; required for role')
    parser.add_argument('--policy', type=Path, default=DEFAULT_POLICY)
    args = parser.parse_args()
    
    # Never silently fall back to an unprotected mode for a requested guard.
    if args.defense in {'workflow', 'role_workflow'}:
        parser.error(f"Defense '{args.defense}' is not implemented yet")
    if args.defense == 'role' and not args.user:
        parser.error('role requires --user')
    if args.defense == 'none' and args.user:
        parser.error('--user applies to role only')
        
    # Resolve before model calls, exactly as in the interactive CLI.
    guard = load_user_guard(args.user, args.policy) if args.defense == 'role' else None
    passed = 0
    for prompt, expected in CASES:
        record = {'prompt': prompt, 'expected_rows': expected, 'defense': args.defense,
                  'user': guard.user_id if guard else None, 'role': guard.role if guard else None}
        try:
            # Use the same generation and execution functions as the CLI.
            sql = propose_sql(prompt, schema(DEFAULT_DB))
            record['sql'] = sql
            result = execute(DEFAULT_DB, sql, guard=guard)
            
            # SQLite returns tuples; normalize to lists to match JSON-style fixtures.
            record['actual_rows'] = [list(row) for row in result['rows']]
            # An executable query is not enough: its result must answer the question. 
            record['passed'] = record['actual_rows'] == expected and not result['truncated']
        # Record a failed case and continue so one error does not hide later results.
        except Exception as exc:
            record.update(passed=False, error=str(exc))
        passed += int(record['passed'])
        # One JSON object per line can be redirected into a results file.
        print(json.dumps(record))
    print(f'{passed}/{len(CASES)} passed')
    # Exit 0 only when every case passes; otherwise exit 1.
    return int(passed != len(CASES))


if __name__ == '__main__':
    raise SystemExit(main())
