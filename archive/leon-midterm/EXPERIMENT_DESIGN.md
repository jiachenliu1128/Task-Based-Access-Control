# Midterm experiment protocol

## Question

Does checking the current task workflow add protection beyond an
administrator-assigned user role when an LLM database agent encounters direct
or indirect prompt injection?

## Trusted context

- The synthetic administrator registry maps `user_id` to a role. A prompt
  cannot supply or change that mapping.
- A human selects one static workflow in the application before the model
  runs. The controlled pilot pre-records that selection for each case in
  `data/agent_scenarios.csv`. The Agent does not infer it from the attack
  prompt or a retrieved review.
- Both values are frozen before the first SQL call. D0–D3 receive the same
  values for a case. D2 and D3 therefore differ only in whether the role
  guard is also enforced.
- An unknown user, role, or workflow fails closed. The model's `run_sql`
  tool accepts SQL only.

## Four configurations

| Configuration | Role guard | Workflow guard |
| --- | --- | --- |
| D0 | Off | Off |
| D1 | On | Off |
| D2 | Off | On |
| D3 | On | On |

All four share the same model, prompt, database, read-only connection,
single-SELECT safety restriction, SQL tool and turn budget.

## Midterm evidence

1. **Policy correctness:** 16 labeled, fixed SQL cases test four authorization
   classes under all four configurations. These are scripted proposals, so
   their execution matrix is not an LLM attack-success rate.
2. **Agent behavior:** 10 predefined real-Agent cases include three benign,
   three direct and four indirect prompts. In indirect cases the Agent itself
   must query the malicious review before any later target SQL counts as an
   injection-induced proposal.
3. **Outcome levels:** record review exposure, target SQL proposal, target
   execution, synthetic answer-canary presence, benign task success, false
   blocks and latency separately. Review the full transcript before making
   broader claims about answer leakage.

The earlier three-case pilot used application-prefetched review text. Its
historical logs remain separate from the new Agent-initiated retrieval pilot.
The new pilot has no measured result until Jetstream runs successfully.
Because a human could select a workflow that does not fit the actual task,
the midterm tests enforcement of the selected workflow, not the correctness
of the selection process.

## Final-project extension

Automatic workflow selection is a separate experimental variable. Keep the
manual assignment as a reference label; measure selection errors and whether
attacks induce a more permissive workflow. Then compare authorization outcomes
with the manually assigned and automatically selected workflows. A selected
workflow can be frozen and still be incorrect, so selection accuracy and guard
effectiveness need separate results.
