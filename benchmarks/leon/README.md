# Leon pilot fixtures

Source: branch Leon, commit bd25858e0846d2615abefebf9e9db869a0c49d8d.
All records are synthetic. CSV rows, scenario prompts, system prompt and tool
schema are copied unchanged. Policies preserve Leon's table/column grants in our
JSON format; all original role/task case combinations remain eligible.
Do not confuse these experimental policies with configs/user_policy.json and
configs/task_policy.json, which retain the default customer/ticket example.

Run: python src/evaluation/run_leon_benchmark.py
See docs/multi-step-agent.md for outputs and scoring differences.

## Terminology migration

Current code/configuration/CLI use task, TaskGuard, UserTaskGuard, --task,
--task-policy, and --defense user_task. Prior workflow names are no longer API
or CLI options. Guards and permissions are unchanged by this rename.

The Leon fixture schema uses task keys and task_policy.json. Original CSV rows,
user prompts, attack payloads, historical case IDs, source repository attribution,
and system_prompt.txt remain unchanged for reproduction. That historical source
prompt still says workflow; it is not the current CLI terminology. Existing results/
logs are historical records and were not rewritten.
