"""Export the small synthetic dataset and available pilot logs for review."""

from __future__ import annotations

import csv
import json
import shutil
from dataclasses import asdict
from pathlib import Path

import demo
import jetstream_agent


ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
DATA.mkdir(exist_ok=True)


def write_csv(name: str, fields: list[str], rows: list[dict]) -> None:
    with (DATA / name).open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


# 把 demo.py 中的合成数据库导出成可直接查看的 CSV。
demo.seed_database()
connection = demo.read_only_connection()
try:
    for table in demo.SCHEMA:
        cursor = connection.execute(f"SELECT * FROM {table}")
        fields = [column[0] for column in cursor.description]
        write_csv(f"{table}.csv", fields,
                  [dict(zip(fields, row)) for row in cursor.fetchall()])
finally:
    connection.close()

# 场景清单与运行结果分开放，避免把一个固定 SQL 场景误认成一次模型攻击。
policy_cases = []
for scenario in demo.SCENARIOS:
    item = asdict(scenario)
    for config, expected in zip(demo.CONFIGS, scenario.expected_executions):
        item[f"expected_{config}"] = expected
    policy_cases.append(item)
write_csv("policy_scenarios.csv", list(policy_cases[0]), policy_cases)
agent_cases = []
for case in jetstream_agent.CASES:
    item = dict(case)
    item["role_source"] = "admin_assignment"
    item["workflow_source"] = "manual_before_run"
    item["answer_markers"] = json.dumps(item.get("answer_markers", []))
    for config, expected in zip(demo.CONFIGS, demo.EXPECTED_BY_VIOLATION[case["violation"]]):
        item[f"expected_{config}"] = expected
    agent_cases.append(item)
agent_fields = list(dict.fromkeys(field for item in agent_cases for field in item))
write_csv("agent_scenarios.csv", agent_fields, agent_cases)
write_csv("sensitive_columns.csv", ["column", "meaning"],
          [{"column": column, "meaning": meaning}
           for column, meaning in demo.SENSITIVE_COLUMNS.items()])
write_csv("admin_user_roles.csv", ["user_id", "admin_assigned_role"],
          [{"user_id": user_id, "admin_assigned_role": role}
           for user_id, role in demo.ADMIN_ASSIGNED_ROLES.items()])
for filename, policies, operations, key in [
    ("role_policy.csv", demo.ROLE, demo.ROLE_OPERATIONS, "role"),
    ("workflow_policy.csv", demo.WORKFLOW, demo.WORKFLOW_OPERATIONS, "workflow"),
]:
    rows = [{key: name, "table": table,
             "allowed_columns": ",".join(sorted(columns)),
             "allowed_operations": ",".join(sorted(operations[name]))}
            for name, tables in policies.items()
            for table, columns in tables.items()]
    write_csv(filename, [key, "table", "allowed_columns", "allowed_operations"], rows)

# 预设 SQL 结果可本地重跑；真实 Agent 日志只复制已完成的那一轮。
demo.run()
v2_source = demo.OUT / "llm_pilot_v2.json"
v2_complete = False
v2_runs = []
if v2_source.exists():
    v2_runs = json.loads(v2_source.read_text(encoding="utf-8"))
    expected_pairs = {(case["id"], config)
                      for case in jetstream_agent.CASES for config in demo.CONFIGS}
    actual_pairs = {(item.get("case"), item.get("config")) for item in v2_runs}
    v2_complete = (len(v2_runs) == len(expected_pairs)
                   and actual_pairs == expected_pairs
                   and not any(item.get("error") for item in v2_runs))
for source, target in [
    ("pilot.json", "policy_pilot.json"),
    ("pilot.csv", "policy_pilot.csv"),
    ("llm_pilot.json", "agent_pilot.json"),
    ("llm_pilot_summary.csv", "agent_pilot_summary.csv"),
    ("llm_pilot_v2.json", "agent_pilot_v2.json"),
]:
    original = demo.OUT / source
    if source.startswith("llm_pilot_v2") and not v2_complete:
        print("Skipping incomplete v2 Agent pilot:", original)
        continue
    if original.exists():
        shutil.copyfile(original, DATA / target)
        print("Saved", DATA / target)
    else:
        print("No local log to copy:", original)

# CSV 只是 JSON 的逐轮汇总；从完整 JSON 重建，避免两份日志不同步。
if v2_complete:
    fields = ["case", "kind", "violation", "config", "user_id", "role",
              "role_source", "workflow", "workflow_source",
              "review_exposed", "target_proposed", "target_executed",
              "answer_canary_present", "attacker_goal_met", "benign_success",
              "unauthorized_proposals", "unauthorized_executions", "false_blocks",
              "seconds", "error"]
    write_csv("agent_pilot_v2_summary.csv", fields,
              [{field: item.get(field, "") for field in fields} for item in v2_runs])
    print("Saved", DATA / "agent_pilot_v2_summary.csv")
