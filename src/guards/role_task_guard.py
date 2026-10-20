"""Compose the existing guards: a read must be allowed by BOTH, never either."""
from dataclasses import dataclass
from guards.role_guard import RoleGuard
from guards.task_guard import TaskGuard


class RoleTaskAccessDenied(ValueError):
    """At least one side of the Role ∩ Task permission check rejected a read."""


@dataclass(frozen=True)
class RoleTaskGuard:
    """Keep the original immutable guards as the single source of permission rules.

    There is no combined policy file. Changing a user or task policy changes
    its intersection when the next session loads those policies.
    """
    role_guard: RoleGuard
    task_guard: TaskGuard

    def __post_init__(self):
        # Reject incomplete or swapped inputs rather than silently disabling a side.
        if not isinstance(self.role_guard, RoleGuard) or not isinstance(self.task_guard, TaskGuard):
            raise ValueError('RoleTaskGuard requires both a RoleGuard and a TaskGuard')

    @property
    def grants(self):
        """Show the effective SELECT grants as an immutable table/columns snapshot.

        A table appears only if both sides grant it, and columns are intersected.
        A shared table with no shared columns keeps an empty column tuple because
        both existing guards still permit columnless reads such as COUNT(*).
        """
        task_tables = dict(self.task_guard.grants)
        return tuple(
            (table, tuple(column for column in columns if column in task_tables[table]))
            for table, columns in self.role_guard.grants if table in task_tables
        )

    def denial_for_read(self, table, column, database):
        """Reuse both original decisions, including table/count/database semantics."""
        for label, guard in [('Role', self.role_guard), ('Task', self.task_guard)]:
            reason = guard.denial_for_read(table, column, database)
            if reason:
                # Keep the selected combined mode and the first blocking guard
                # visible, without duplicating its bracketed label.
                detail = reason.removeprefix(f'[{label}Guard] ')
                return f'[RoleTaskGuard] blocked by {label}Guard: {detail}'
        return None
