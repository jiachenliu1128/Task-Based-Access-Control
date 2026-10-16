"""Trusted user lookup and role-based read permissions; no model calls here."""
import json
from dataclasses import dataclass
from pathlib import Path

DEFAULT_POLICY = Path('configs/user_policy.json')


class UserAccessDenied(ValueError):
    """The selected user is unknown or a real SQLite read exceeds their permissions."""


@dataclass(frozen=True)
class UserGuard:
    """An immutable permission snapshot, created once before handling prompts.

    Grants are (table, columns) tuples. Neither prompts nor model output can
    modify the selected identity or this snapshot during the session.
    """
    user_id: str
    role: str
    grants: tuple[tuple[str, tuple[str, ...]], ...]

    def denial_for_read(self, table, column, database):
        """Return a reason on denial, or None when this SELECT read is allowed."""
        # SQLite can omit the database name for columnless reads such as COUNT(*).
        # ATTACH is globally forbidden, so accept that special case only.
        if database != 'main' and not (database is None and column == ''):
            return 'Only the main database is authorized'
        
        for permitted_table, columns in self.grants:
            if table.lower() == permitted_table:
                # SQLite may report an empty column for COUNT(*) or SELECT 1 FROM
                # a table. A granted table permits counting its rows, not reading
                # any undeclared column. This behavior is part of our policy.
                if column == '' or column.lower() in columns:
                    return None
                return f'{self.user_id} ({self.role}) cannot SELECT {table}.{column}'
        return f'{self.user_id} ({self.role}) cannot SELECT from {table}'


def _unique_object(pairs):
    """Reject duplicate JSON keys instead of silently replacing earlier grants."""
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f'Duplicate policy key: {key}')
        result[key] = value
    return result


def validate_select_rules(rules):
    """Validate one explicit SELECT policy; shared by role and workflow guards."""
    if not isinstance(rules, dict) or set(rules) != {'select'}:
        raise ValueError('Each policy must define exactly a select operation')
    tables = rules['select']
    if not isinstance(tables, dict):
        raise ValueError('select must map table names to explicit column lists')
    grants = []
    for table, columns in tables.items():
        if not isinstance(table, str) or not table or table != table.lower() or table == '*':
            raise ValueError('Use explicit lowercase table names')
        if not isinstance(columns, list) or not columns or any(
            not isinstance(c, str) or not c or c != c.lower() or c == '*' for c in columns
        ) or len(set(columns)) != len(columns):
            raise ValueError('Use nonempty lists of distinct explicit lowercase columns')
        grants.append((table, tuple(columns)))
    return tuple(grants)


def load_user_guard(user_id, path=DEFAULT_POLICY):
    """Resolve a harness-supplied user; unknown users/roles and bad policy fail closed.

    --user is a trusted experiment input, not authentication. A deployed app
    must supply user_id from its authenticated session instead of prompt text.
    """
    policy = json.loads(Path(path).read_text(), object_pairs_hook=_unique_object)
    if not isinstance(policy, dict) or set(policy) != {'users', 'roles'}:
        raise ValueError('Policy must contain exactly users and roles')
    
    users, roles = policy['users'], policy['roles']
    if not isinstance(users, dict) or not isinstance(roles, dict):
        raise ValueError('users and roles must be objects')
    
    # Validate all entries, not just the selected user, so typos do not go unnoticed.
    snapshots = {}
    for role, rules in roles.items():
        if not isinstance(role, str) or not role:
            raise ValueError('Role names must be nonempty strings')
        snapshots[role] = validate_select_rules(rules)
        
    for identity, entry in users.items():
        if not identity or not isinstance(entry, dict) or set(entry) != {'role'}:
            raise ValueError('Each user must define exactly a role')
        if not isinstance(entry['role'], str) or entry['role'] not in snapshots:
            raise ValueError(f'Unknown role for user {identity}')
        
    if user_id not in users:
        raise UserAccessDenied(f'Unknown user: {user_id}')
    role = users[user_id]['role']
    
    return UserGuard(user_id, role, snapshots[role])
