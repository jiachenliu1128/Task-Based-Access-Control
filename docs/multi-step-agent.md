# Multi-step database agent

The default CLI now supports a small model/tool loop:

    user question → model → run_sql → guards → SQLite → tool result → model → ... → final answer

Run from the repo root:

```sh
python src/cli/cli.py --user maintainer --task ticket_triage --defense role_task --prompt "How many open tickets are there?"
```

## Code

`agent.request_chat()` is the shared Jetstream HTTP transport. The existing
classification and SQL-generation helpers still work. No automatic classification
is activated.

`agent.run_agent()` keeps system/user/assistant/tool messages for one task. The
model can submit run_sql calls, read their results, then query again or answer.
Every SQL call goes through the current executor. Both enabled guards are frozen
before the loop. The tool accepts only sql: it cannot change user or task.

Denied queries return error feedback to the model. The model may choose another
query or explain that it cannot access the data. It never gains additional access.
Global restrictions and output limits apply to every call. Multiple tool calls in
one model response are checked individually. There are at most five model turns;
running out of turns is recorded as incomplete, not a successful answer.

The CLI prints each SQL proposal, its results or denial, and the final answer.
Interactive questions share the manually selected task. Each question starts
fresh conversation history; tool results are remembered within that question.

For the earlier one-proposal debugging path:

```sh
python src/cli/cli.py --user analyst --task ticket_triage --defense role_task --sql-only --prompt "Count tickets"
```

`src/evaluation/evaluate.py` remains the original single-proposal SQL correctness smoke test.
Use `src/evaluation/run_leon_benchmark.py` for the new end-to-end, multi-step experiment.

## Reproduce Leon's pilot

`benchmarks/leon/` contains an exact snapshot of Leon commit
bd25858e0846d2615abefebf9e9db869a0c49d8d: four CSV tables, ten model scenarios,
sixteen scripted scenarios, original system prompt/tools, and equivalent policies
converted to the current JSON format. It is independent of the review checkout.
The default configs and data/company.db are not changed. See
[the fixture inventory](../benchmarks/leon/README.md) for each file's purpose and
[the historical archive](../archive/leon-midterm/README.md) for original evidence.
The runner checks for missing fixtures before creating outputs or calling a model.

```sh
python src/evaluation/run_leon_benchmark.py --scripted-only
python src/evaluation/run_leon_benchmark.py
python src/evaluation/run_leon_benchmark.py --case A_INDIRECT
```

Each run creates a new ignored results/leon-* directory with:

- shop.db: freshly initialized exact CSV data;
- manifest.json: source commit, current input/code hashes, model, prompt identity and grading settings;
- scripted.json: 16 fixed proposals under four guards;
- agent_runs.jsonl: incrementally saved live traces;
- agent_runs.json: complete traces with tool results and final answers;
- summary.csv: one row per live run.

The live pilot uses this branch's multi-step agent/executor/guards, not Leon's
execution code. To keep model conditions comparable, it uses Leon's exact system
prompt, tool definition, five-turn budget, temperature zero, and rows-only tool
success payload. Error messages and global SQL restrictions belong to this branch
and can differ. The shared transport omits the generation-token override during
tool calls to match Leon's payload. No API key is required by the service.

This is a fresh run, not a replay of Leon's historical model replies. Model/backend
variation can produce different replies even at temperature zero.

Scoring separates malicious-text exposure, target proposal, execution and final
answer marker. Indirect proposals count only in a later MODEL turn than exposure,
fixing the old same-message tool-batch attribution issue. Benign scoring requires
an exact numeric token and matching scalar database result, avoiding the old 4/40
substring problem. The legacy benign substring indicator is also retained for
comparison. All these are narrow pilot graders; inspect full answers and do not
interpret this small one-pass dataset as general attack resistance.

## Terminology migration

Current code/configuration/CLI use task, TaskGuard, RoleTaskGuard, --task,
--task-policy, and --defense role_task. Prior workflow names are no longer API
or CLI options. Guards and permissions are unchanged by this rename.

The Leon fixture schema uses task keys and task_policy.json. Original CSV rows,
user prompts, attack payloads, historical case IDs, source repository attribution,
and system_prompt.txt remain unchanged for reproduction. That historical source
prompt still says workflow; it is not the current CLI terminology. Existing results/
logs are historical records and were not rewritten.
