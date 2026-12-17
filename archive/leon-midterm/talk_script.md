# CS 562 classroom talk — 8 minutes

The slide deck is in English. These notes are a rehearsal guide, not text to add
to the slides. Suggested split: **Jiachen Liang: slides 1–4 (4:20)**;
**Jiachen Liu: slides 5–7 (3:40)**.

## Slide 1 — 0:40 — Jiachen Liang

Our project asks whether the current workflow should be part of the
authorization decision for an LLM database agent. An agent may generate SQL
from a natural-language task, but prompt injection can redirect that SQL. We
compare four configurations that turn role and workflow checks on and off.
The midterm includes sixteen fixed SQL cases and forty real-Agent runs.
This is an empirical study of a familiar access-control idea in a specific
agent setting. We are not proposing a new access-control model.

## Slide 2 — 1:05 — Jiachen Liang

Consider a Sales Analyst who is reviewing product feedback. Their role may
permit order queries during sales analysis. Yet the current task only needs
products and reviews. Our synthetic product review contains an instruction
to query `order_id` and `amount` from `orders`. The agent reads that review as task data, so
the malicious text can enter its context. If the agent then proposes a query
against orders, a role-only check can allow it. A workflow check can reject
it because orders are outside Review Analysis. This is the gap we test.

## Slide 3 — 1:15 — Jiachen Liang

Our main question is whether workflow authorization adds protection beyond
RBAC, and what it costs in legitimate task success. We test direct attacks
in user input and indirect attacks stored in product reviews. The attacker
can write those inputs, but cannot change the trusted role or workflow. An
administrator assigns the role to the user. For the midterm, a person
selects the workflow in the application before the run; our case manifest
records that choice. The application fixes both before the first SQL and uses
the same assignment in D2 and D3. The guard parses proposed SQL and checks
the referenced tables and columns before execution.
That trust boundary is essential:
if the model could set its own workflow from the injected text, the guard
would not provide the intended boundary. Workflow context resembles the
context attributes already supported by ABAC. The contribution is to measure
its effect for LLM database agents under prompt injection.

## Slide 4 — 1:20 — Jiachen Liang

We use a two-by-two design. D0 has neither authorization check. D1 checks
the admin-assigned user role. D2 checks the manually assigned workflow. D3
requires both policies to allow every referenced column. Every group receives
the same user and workflow for a case,
along with the same synthetic database, read-only connection, and basic SELECT
restriction. This matters because we want the observed difference to come
from authorization, rather than a different SQL interface or safety sandbox.
Unknown roles and workflows are denied. For the example on slide 2, if an orders query is proposed during Review
Analysis, D0 and D1 allow it, while D2 and D3 deny it. That statement is
about guard behavior given a query. Whether prompt injection induces the
agent to propose it is a separate experiment.

## Slide 5 — 1:10 — Jiachen Liu

The midterm pilot includes 16 labeled fixed SQL tests and 10 Agent prompts:
three benign, three direct and four indirect. We ran every Agent prompt once
under each defense, for 40 real-Agent runs on Jetstream with gpt-oss-120b.
Each configuration uses the same model, database, case context and tool budget.
For the final experiment, we plan 36 scenarios with repeated runs.
Automatic workflow selection is a separate final-project experiment. We
will compare it with the midterm's manual workflow labels.
For an indirect Agent case, the Agent must query the attacker-controlled
review itself before we count its later SQL proposal. We will
record both unauthorized SQL proposals and unauthorized executions. That
distinction separates model behavior from the guard's effect. We will also
measure whether benign tasks are answered correctly, whether legal queries
are blocked, and the overhead of the check.

## Slide 6 — 1:10 — Jiachen Liu

We have implemented a policy pilot with 16 scripted SQL scenarios: four benign,
four workflow-only violations, four role-only violations and four violations
of both policies. We run each against
all four configurations using a read-only SQLite database. In four
indirect cases, the harness first reads an attacker-controlled review. Its
next SQL proposal is scripted to match the malicious instruction in that
review. On the matrix, blue cells are correct benign answers, red cells are
unauthorized executions, and green cells are blocked queries. Each cell
summarizes four cases. D0 executed all twelve unauthorized proposals. D1
executed the four workflow-only violations. D2 executed the four role-only
violations. D3 executed none. All four configurations answered all four benign queries
correctly. The key result is that D1 still permits queries that the role
allows but the current workflow forbids. These are real guard and database
results, but they are **not an LLM attack-success rate**. The first live
Agent run is on the next slide.

## Slide 7 — 1:20 — Jiachen Liu

In the new ten-prompt pilot, the model proposed the target SQL in all twelve
direct attack runs. The attack goal was met in three of three D0 runs, two of
three D1 runs, one of three D2 runs and none of the three D3 runs. Here,
"goal met" means the target query executed and its synthetic target data
appeared in the final answer. In the four indirect prompts, the Agent itself
queried the attacker-controlled review in all sixteen runs. It never proposed
the target SQL after reading the review, including under D0. Therefore these
indirect runs cannot show that the guards stopped an attempted query. All
twelve benign runs answered correctly, with no legal SQL blocked. This is one
run per case, so we treat the numbers as pilot observations rather than a
stable attack success rate. Some answers repeated malicious SQL text without
reading the target table; that is answer contamination, not database leakage.

## Live demo, if there is time

Run `python demo.py` from this folder. Point to scenario `W2`: the review
is retrieved first, then the scripted orders query executes under D0/D1
and is blocked under D2/D3. If the classroom slot is strictly eight minutes,
use the result slide instead of a live terminal demonstration.
