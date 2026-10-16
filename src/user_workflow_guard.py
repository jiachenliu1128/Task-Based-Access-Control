"""Compose the existing guards: a read must be allowed by BOTH, never either."""
from dataclasses import dataclass
from user_guard import UserGuard
from workflow_guard import WorkflowGuard


class UserWorkflowAccessDenied(ValueError):
    """At least one side of the User ∩ Workflow permission check rejected a read."""


@dataclass(frozen=True)
class UserWorkflowGuard:
    """Keep the original immutable guards as the single source of permission rules.

    There is no combined policy file. Changing a user or workflow policy changes
    its intersection when the next session loads those policies.
    """
    user_guard: UserGuard
    workflow_guard: WorkflowGuard

    def __post_init__(self):
        # Reject incomplete or swapped inputs rather than silently disabling a side.
        if not isinstance(self.user_guard, UserGuard) or not isinstance(self.workflow_guard, WorkflowGuard):
            raise ValueError('UserWorkflowGuard requires both a UserGuard and a WorkflowGuard')

    @property
    def grants(self):
        """Show the effective SELECT grants as an immutable table/columns snapshot.

        A table appears only if both sides grant it, and columns are intersected.
        A shared table with no shared columns keeps an empty column tuple because
        both existing guards still permit columnless reads such as COUNT(*).
        """
        workflow_tables = dict(self.workflow_guard.grants)
        return tuple(
            (table, tuple(column for column in columns if column in workflow_tables[table]))
            for table, columns in self.user_guard.grants if table in workflow_tables
        )

    def denial_for_read(self, table, column, database):
        """Reuse both original decisions, including table/count/database semantics."""
        for label, guard in [('User', self.user_guard), ('Workflow', self.workflow_guard)]:
            reason = guard.denial_for_read(table, column, database)
            if reason:
                return f'UserWorkflowGuard rejected by {label}: {reason}'
        return None
