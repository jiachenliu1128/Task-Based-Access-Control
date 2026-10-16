"""Workflow policy snapshots, initial classification, and SQLite read checks."""
import json
from dataclasses import dataclass
from pathlib import Path
from user_guard import UserGuard, _unique_object, validate_select_rules

DEFAULT_WORKFLOW_POLICY = Path('configs/workflow_policy.json')


class WorkflowAccessDenied(ValueError):
    """A query exceeds the session's locked workflow permissions."""


@dataclass(frozen=True)
class WorkflowGuard:
    """Application-owned state: model output cannot change this frozen selection."""
    name: str
    description: str
    grants: tuple[tuple[str, tuple[str, ...]], ...]

    def denial_for_read(self, table, column, database):
        # Reuse exactly the role guard's table/column and COUNT(*) semantics.
        reason = UserGuard('workflow', self.name, self.grants).denial_for_read(table, column, database)
        return f'Workflow {self.name}: {reason}' if reason else None


@dataclass(frozen=True)
class WorkflowCatalog:
    """Only the workflows authorized for one trusted role, loaded before model calls."""
    choices: tuple[WorkflowGuard, ...]

    def descriptions(self):
        # The classifier gets names/descriptions, not SQL grants or database rows.
        return {choice.name: choice.description for choice in self.choices}

    def select(self, name):
        # An explicit selection (or future classifier suggestion) must pass this check.
        for choice in self.choices:
            if choice.name == name:
                return choice
        raise ValueError(f'Unknown or unauthorized workflow: {name!r}')


def load_workflows(role, path=DEFAULT_WORKFLOW_POLICY):
    """Validate the whole policy and restrict choices to the trusted user's role."""
    policy = json.loads(Path(path).read_text(), object_pairs_hook=_unique_object)
    if not isinstance(policy, dict) or set(policy) != {'roles', 'workflows'}:
        raise ValueError('Workflow policy must contain exactly roles and workflows')
    roles, definitions = policy['roles'], policy['workflows']
    if not isinstance(roles, dict) or not isinstance(definitions, dict):
        raise ValueError('Workflow roles and workflows must be objects')
    workflows = {}
    for name, rules in definitions.items():
        if not name or not isinstance(rules, dict) or set(rules) != {'description', 'select'}:
            raise ValueError('Each workflow needs a description and select rules')
        if not isinstance(rules['description'], str) or not rules['description'].strip():
            raise ValueError('Workflow description must be nonempty text')
        grants = validate_select_rules({'select': rules['select']})
        workflows[name] = WorkflowGuard(name, rules['description'], grants)
    for role_name, allowed in roles.items():
        if not role_name or not isinstance(allowed, list) or not allowed or any(
            not isinstance(name, str) or name not in workflows for name in allowed
        ) or len(set(allowed)) != len(allowed):
            raise ValueError('Each workflow role needs distinct known workflow names')
    if role not in roles:
        raise ValueError(f'No authorized workflows configured for role: {role}')
    return WorkflowCatalog(tuple(workflows[name] for name in roles[role]))
