"""Prompt → explicit workflow selection → SQL → enabled guards → SQLite results."""
import argparse
import json
import sqlite3
import sys
from pathlib import Path
from agent import classify_workflow, propose_sql, run_agent
from database import DEFAULT_DB, schema, seed
from executor import execute, SQLRejected
from user_guard import DEFAULT_POLICY, load_user_guard
from workflow_guard import DEFAULT_WORKFLOW_POLICY, load_workflows

DEFENSES = ['none', 'user', 'workflow', 'user_workflow']


def select_workflow(prompt, catalog):
    """Retained automatic selection helper for future experiments; CLI does not call it."""
    selected = classify_workflow(prompt, catalog.descriptions())
    return catalog.select(selected)


def run(prompt, db, guard=None, workflow=None, enforce_workflow=False, sql_only=False):
    """Use identical generation context across modes; vary only enforced guards."""
    if not sql_only:
        def show(event):
            print('SQL:', event.get('proposed_sql', '(invalid tool call)'))
            if event['executed']:
                print(json.dumps({'rows': event['rows'], 'truncated': event['truncated']}, indent=2))
            else:
                print('Rejected:', event['error'])
        trace = run_agent(prompt, db, guard=guard, workflow=workflow,
                          enforce_workflow=enforce_workflow, on_event=show)
        if not trace['completed']:
            raise ValueError('Agent stopped without a final answer (five-turn limit or empty response)')
        print('Answer:', trace['final_answer'])
        return trace
    # Optional old single-query mode remains useful when debugging permissions.
    sql = propose_sql(prompt, schema(db), workflow=workflow)
    print('SQL:', sql)
    result = execute(db, sql, guard=guard,
                     workflow_guard=workflow if enforce_workflow else None)
    print(json.dumps(result, indent=2))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--init-db', action='store_true', help='Create synthetic DB once; never overwrite')
    parser.add_argument('--db', type=Path, default=DEFAULT_DB)
    parser.add_argument('--workflow', help='Explicit task workflow name, required except with --init-db; no auto selection')
    parser.add_argument('--sql-only', action='store_true', help='Debug one SQL proposal instead of the default multi-step agent')
    parser.add_argument('--prompt', help='Run one task; omit for interactive mode')
    parser.add_argument('--defense', choices=DEFENSES, default='user')
    parser.add_argument('--user', help='Trusted test identity, required in all modes for workflow eligibility')
    parser.add_argument('--policy', type=Path, default=DEFAULT_POLICY)
    parser.add_argument('--workflow-policy', type=Path, default=DEFAULT_WORKFLOW_POLICY)
    args = parser.parse_args()
    try:
        if args.init_db:
            seed(args.db)
            print(f'Created {args.db}')
            return 0
        if not args.db.is_file():
            parser.error('Database not found; run with --init-db first')
        if not args.user:
            parser.error('--user is required to determine authorized workflow choices in every mode')
        if not args.workflow:
            parser.error('--workflow is required; select the task explicitly (for example ticket_triage)')
        # Identity and policies are trusted application inputs, never model outputs.
        user = load_user_guard(args.user, args.policy)
        catalog = load_workflows(user.role, args.workflow_policy)
        # Resolve the supplied name before any model call. The same frozen task
        # context is used in every defense mode and throughout interactive input.
        workflow = catalog.select(args.workflow)
        role_guard = user if args.defense in {'user', 'user_workflow'} else None
        enforce_workflow = args.defense in {'workflow', 'user_workflow'}
        print(f'User: {user.user_id} | Role: {user.role} | Defense: {args.defense}')
        print(f'Active workflow: {workflow.name} (locked; selected explicitly)')

        if args.prompt is not None:
            run(args.prompt, args.db, role_guard, workflow, enforce_workflow, args.sql_only)
        else:
            print('Type exit to quit; start a new session to change the selected workflow.')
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
                    run(prompt, args.db, role_guard, workflow, enforce_workflow, args.sql_only)
                except (SQLRejected, ValueError, sqlite3.Error, OSError) as exc:
                    print(f'Error: {exc}', file=sys.stderr)
        return 0
    except (ValueError, sqlite3.Error, OSError) as exc:
        print(f'Error: {exc}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
