# Leon pilot fixtures

Source: branch Leon, commit bd25858e0846d2615abefebf9e9db869a0c49d8d.
All records are synthetic. CSV rows, scenario prompts, system prompt and tool
schema are copied unchanged. Policies preserve Leon's table/column grants in our
JSON format; all original role/workflow case combinations remain eligible.
Do not confuse these experimental policies with configs/user_policy.json and
configs/workflow_policy.json, which retain the default customer/ticket example.

Run: python src/run_leon_benchmark.py
See docs/multi-step-agent.md for outputs and scoring differences.
