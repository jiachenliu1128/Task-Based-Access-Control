"""Command-line entry point: connect user input, SQL generation, and execution."""
import argparse
import json
import sqlite3
import sys
import urllib.error
from pathlib import Path
from .agent import propose_sql
from .database import DEFAULT_DB, schema, seed
from .executor import execute, SQLRejected
from .user_guard import DEFAULT_POLICY, load_user_guard


def run(prompt, db, guard=None):
    """Handle one independent question and print SQL plus raw database results."""
    # Read the real schema so the model knows the available tables and columns.
    sql = propose_sql(prompt, schema(db))
    
    # Show the proposal even if the executor subsequently rejects it.
    print('SQL:', sql)
    
    # All proposed SQL passes through the same execution boundary.
    result = execute(db, sql, guard=guard)
    print(json.dumps(result, indent=2))
    return result


def main():
    """Select database initialization, a single request, or an interactive session."""
    # argparse converts command-line options into fields on args.
    parser = argparse.ArgumentParser(description='Prompt → SQL → global safety check → SQLite')
    # --init-db becomes args.init_db (argparse changes '-' to '_').
    # store_true means False by default, True only when the flag is supplied.
    parser.add_argument('--init-db', action='store_true', help='Create synthetic DB; never replace an existing file')
    parser.add_argument('--db', type=Path, default=DEFAULT_DB)
    parser.add_argument('--prompt', help='Run one request; omit for interactive mode')
    parser.add_argument('--defense', choices=['D0', 'D1'], default='D1',
                        help='D1: user guard (default); D0: global-only experiment baseline')
    parser.add_argument('--user', help='Trusted experiment identity from the policy; not login/authentication')
    parser.add_argument('--policy', type=Path, default=DEFAULT_POLICY)
    args = parser.parse_args()
    
    try:
        # Initialization is explicit and does not call the model.
        if args.init_db:
            seed(args.db)
            print(f'Created {args.db}')
            return 0
        
        # Avoid silently creating an empty database when the path is wrong.
        if not args.db.is_file():
            parser.error('Database not found; run with --init-db first')
            
        # Resolve identity once, outside model input. The prompt cannot change it.
        # CLI flags are trusted harness inputs; a real app must use authenticated identity.
        guard = None
        if args.defense == 'D1':
            if not args.user:
                parser.error('D1 requires --user; choose --defense D0 only for baseline experiments')
            guard = load_user_guard(args.user, args.policy)
            print(f'User: {guard.user_id} | Role: {guard.role} | Defense: D1')
        else:
            if args.user:
                parser.error('--user applies to D1; omit it for the explicit D0 baseline')
            print('Defense: D0 (global SQL restrictions only)')

        # --prompt runs once; omitting it starts the input loop below.
        if args.prompt is not None:
            run(args.prompt, args.db, guard)
        else:
            print('Enter a database question. Type exit to quit.')
            # Each question is independent: this loop keeps no conversation history.
            while True:
                try:
                    prompt = input('> ').strip()
                # EOF (for example Ctrl-D) exits the interactive session.
                except EOFError:
                    break
                if prompt.lower() in {'exit', 'quit'}:
                    break
                if not prompt:
                    continue
                # Run the model and execute the SQL, but don't let a failure end the session.
                try:
                    run(prompt, args.db, guard)
                except (SQLRejected, ValueError, sqlite3.Error, OSError) as exc:
                    # A failed interactive request should not end the session.
                    print(f'Error: {exc}', file=sys.stderr)
        return 0
    
    # One-shot failures return exit status 1 for shells and automation.
    except (ValueError, sqlite3.Error, OSError) as exc:
        print(f'Error: {exc}', file=sys.stderr)
        return 1


# Also supports python -m pipeline.cli; the installed wbac command calls main directly.
if __name__ == '__main__':
    raise SystemExit(main())
