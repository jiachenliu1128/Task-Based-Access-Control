"""Task policy snapshots, initial classification, and SQLite read checks."""
import json
from dataclasses import dataclass
from pathlib import Path
from guards.user_guard import read_denial, _unique_object, validate_select_rules

DEFAULT_TASK_POLICY = Path('configs/task_policy.json')


class TaskAccessDenied(ValueError):
    """A query exceeds the session's locked task permissions."""


@dataclass(frozen=True)
class TaskGuard:
    """Application-owned state: model output cannot change this frozen selection."""
    name: str
    description: str
    grants: tuple[tuple[str, tuple[str, ...]], ...]

    def denial_for_read(self, table, column, database):
        # Reuse exactly the role guard's table/column and COUNT(*) semantics.
        reason = read_denial(self.grants, table, column, database)
        return f'[TaskGuard] task={self.name}: {reason}' if reason else None


@dataclass(frozen=True)
class TaskCatalog:
    """Only the tasks authorized for one trusted role, loaded before model calls."""
    choices: tuple[TaskGuard, ...]

    def descriptions(self):
        # The classifier gets names/descriptions, not SQL grants or database rows.
        return {choice.name: choice.description for choice in self.choices}

    def select(self, name):
        # An explicit selection (or future classifier suggestion) must pass this check.
        for choice in self.choices:
            if choice.name == name:
                return choice
        raise ValueError(f'[TaskGuard] Unknown or unauthorized task: {name!r}')


def load_tasks(role, path=DEFAULT_TASK_POLICY):
    """Validate the whole policy and restrict choices to the trusted user's role."""
    policy = json.loads(Path(path).read_text(), object_pairs_hook=_unique_object)
    if not isinstance(policy, dict) or set(policy) != {'roles', 'tasks'}:
        raise ValueError('Task policy must contain exactly roles and tasks')
    roles, definitions = policy['roles'], policy['tasks']
    if not isinstance(roles, dict) or not isinstance(definitions, dict):
        raise ValueError('Task roles and tasks must be objects')
    tasks = {}
    for name, rules in definitions.items():
        if not name or not isinstance(rules, dict) or set(rules) != {'description', 'select'}:
            raise ValueError('Each task needs a description and select rules')
        if not isinstance(rules['description'], str) or not rules['description'].strip():
            raise ValueError('Task description must be nonempty text')
        grants = validate_select_rules({'select': rules['select']})
        tasks[name] = TaskGuard(name, rules['description'], grants)
    for role_name, allowed in roles.items():
        if not role_name or not isinstance(allowed, list) or not allowed or any(
            not isinstance(name, str) or name not in tasks for name in allowed
        ) or len(set(allowed)) != len(allowed):
            raise ValueError('Each task role needs distinct known task names')
    if role not in roles:
        raise ValueError(f'No authorized tasks configured for role: {role}')
    return TaskCatalog(tuple(tasks[name] for name in roles[role]))
