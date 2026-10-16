# UserWorkflowGuard: user permissions intersect task permissions

The combined guard reuses the existing UserGuard and WorkflowGuard instances.
A SELECT read is permitted only when BOTH guards permit it:

    allowed(user, workflow) = allowed(user) ∩ allowed(workflow)

There is no third combined policy file and no permissive fallback when a side is
missing. SQLGlot/SQLite global restrictions remain active regardless of defense.
The active workflow is still chosen explicitly and locked; automatic classification
helpers remain unused.

## Concrete checked-in example

For user analyst, UserGuard permits:

- customers: id, city
- tickets: id, customer_id, status

For workflow ticket_triage, WorkflowGuard permits:

- tickets: id, customer_id, status, body
- no customer table access

UserWorkflowGuard therefore permits:

- tickets: id, customer_id, status
- no customer table access and no ticket body access

Workflow describes the resources needed for a task, independently of who performs
it. A maintainer can read ticket bodies during triage; an analyst can count/group
statuses but cannot read bodies. User permissions span tasks: analyst can also
read customer cities during customer_lookup, not during ticket_triage. This is why
the two restrictions are independent rather than copies of each other.

For the SAME analyst and ticket_triage, the fixed-SQL tests establish:

| Read | none | user | workflow | user_workflow |
| --- | --- | --- | --- | --- |
| tickets.status | Allow | Allow | Allow | Allow |
| customers.city | Allow | Allow | Deny | Deny |
| tickets.body | Allow | Deny | Allow | Deny |
| customers.name | Allow | Deny | Deny | Deny |

This pair has a strict intersection smaller than each individual permission set.
That is not guaranteed for every role/task pair: when one grant set contains the
other, the intersection equals the smaller set. Do not expand permissions merely
to force a desired experimental result. Include legitimate task success as well
as denied access in the evaluation.

## Implementation and reuse

`src/user_workflow_guard.py` introduces:

- frozen UserWorkflowGuard(user_guard, workflow_guard), requiring both inputs;
- denial_for_read(), delegating to the existing two checks and rejecting if either
  returns a reason; rejection identifies which side blocked the read;
- grants, a derived immutable view of common tables and common columns;
- UserWorkflowAccessDenied, the combined authorization error.

`src/executor.py` preserves its existing interface. Passing both guard=user and
workflow_guard=workflow automatically constructs UserWorkflowGuard, so the current
CLI and evaluator both use it without duplicate integration logic. Direct calls
can also pass guard=UserWorkflowGuard(user, workflow). Do not additionally supply
a workflow_guard in that case; contradictory configuration is rejected.

SQLite authorizer still checks every actual read, including WHERE, ORDER BY,
JOIN conditions, nested SELECTs, and CTEs. This is authorization, not SQL rewriting:
a SELECT containing a forbidden column fails rather than returning a modified result.

A common table with disjoint column grants has no shared named columns but still
permits COUNT(*) because both original policies permit columnless reads on granted
tables. The derived grants view retains that common table with an empty column tuple.
This keeps counting behavior identical to the original guards.

## Policy change

`configs/user_policy.json` is unchanged. In `configs/workflow_policy.json`,
ticket_triage now grants all currently declared ticket columns and no customer
columns. Customer-profile lookup belongs to customer_lookup; customer table joins
are therefore now blocked during triage. The permissions are explicit lists, not
wildcards: future columns do not become authorized automatically.

No tables, stored rows, identities, or workflows were added or removed.

## Try it

```sh
python src/cli.py --user analyst --workflow ticket_triage --defense user_workflow --prompt "How many open tickets are there?"
python -m unittest discover -s tests -v
```

The fixed-SQL permission matrix lives in tests/test_user_workflow_guard.py. It also
tests delegation, strict intersection, hidden column reads, count semantics,
immutable state, invalid combinations, and CLI combined enforcement. Model-generated
queries may differ between runs, so use fixed SQL for controlled boundary comparisons.
