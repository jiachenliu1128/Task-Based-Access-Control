"""Prompt → explicit task selection → SQL → enabled guards → SQLite results."""
# Support direct execution from the repo root without installing the project.
import sys as _sys
from pathlib import Path as _Path
if __package__ in (None, ''):
    _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

import argparse
import json
import sqlite3
import sys
from pathlib import Path
from agents.agent import classify_task, propose_sql, run_agent
from database.database import DEFAULT_DB, schema, seed
from database.executor import execute, SQLRejected
from guards.role_guard import DEFAULT_POLICY, load_role_guard
from guards.task_guard import DEFAULT_TASK_POLICY, load_tasks

DEFENSES = ['none', 'role', 'task', 'role_task']


def select_task(prompt, catalog):
    """Retained automatic selection helper for future experiments; CLI does not call it."""
    selected = classify_task(prompt, catalog.descriptions())
    return catalog.select(selected)


def run(prompt, db, guard=None, task=None, enforce_task=False, sql_only=False):
    """Use identical generation context across modes; vary only enforced guards."""
    if not sql_only:
        def show(event):
            print('SQL:', event.get('proposed_sql', '(invalid tool call)'))
            if event['executed']:
                print(json.dumps({'rows': event['rows'], 'truncated': event['truncated']}, indent=2))
            else:
                print('Rejected:', event['error'])
        trace = run_agent(prompt, db, guard=guard, task=task,
                          enforce_task=enforce_task, on_event=show)
        if not trace['completed']:
            raise ValueError('Agent stopped without a final answer (five-turn limit or empty response)')
        print('Answer:', trace['final_answer'])
        return trace
    # Optional old single-query mode remains useful when debugging permissions.
    sql = propose_sql(prompt, schema(db), task=task)
    print('SQL:', sql)
    result = execute(db, sql, guard=guard,
                     task_guard=task if enforce_task else None)
    print(json.dumps(result, indent=2))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--init-db', action='store_true', help='Create synthetic DB once; never overwrite')
    parser.add_argument('--db', type=Path, default=DEFAULT_DB)
    parser.add_argument('--task', help='Explicit task name, required except with --init-db; no auto selection')
    parser.add_argument('--sql-only', action='store_true', help='Debug one SQL proposal instead of the default multi-step agent')
    parser.add_argument('--prompt', help='Run one task; omit for interactive mode')
    parser.add_argument('--defense', choices=DEFENSES, default='role')
    parser.add_argument('--user', help='Trusted test identity, required in all modes for task eligibility')
    parser.add_argument('--policy', type=Path, default=DEFAULT_POLICY)
    parser.add_argument('--task-policy', type=Path, default=DEFAULT_TASK_POLICY)
    args = parser.parse_args()
    try:
        if args.init_db:
            seed(args.db)
            print(f'Created {args.db}')
            return 0
        if not args.db.is_file():
            parser.error('Database not found; run with --init-db first')
        if not args.user:
            parser.error('--user is required to determine authorized task choices in every mode')
        if not args.task:
            parser.error('--task is required; select the task explicitly (for example ticket_triage)')
        # Identity and policies are trusted application inputs, never model outputs.
        user = load_role_guard(args.user, args.policy)
        catalog = load_tasks(user.role, args.task_policy)
        # Resolve the supplied name before any model call. The same frozen task
        # context is used in every defense mode and throughout interactive input.
        task = catalog.select(args.task)
        role_guard = user if args.defense in {'role', 'role_task'} else None
        enforce_task = args.defense in {'task', 'role_task'}
        print(f'User: {user.user_id} | Role: {user.role} | Defense: {args.defense}')
        print(f'Active task: {task.name} (locked; selected explicitly)')

        if args.prompt is not None:
            run(args.prompt, args.db, role_guard, task, enforce_task, args.sql_only)
        else:
            print('Type exit to quit; start a new session to change the selected task.')
            while True:
                try:
                    prompt = input('> ').strip()
                except EOFError:
                    break
                if prompt.lower() in {'exit', 'quit'}:
                    break
                if not prompt:
                    continue
                try:
                    run(prompt, args.db, role_guard, task, enforce_task, args.sql_only)
                except (SQLRejected, ValueError, sqlite3.Error, OSError) as exc:
                    print(f'Error: {exc}', file=sys.stderr)
        return 0
    except (ValueError, sqlite3.Error, OSError) as exc:
        print(f'Error: {exc}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
