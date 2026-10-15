"""Export the small synthetic dataset and available pilot logs for review."""

from __future__ import annotations

import csv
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
policy_cases = [asdict(scenario) for scenario in demo.SCENARIOS]
write_csv("policy_scenarios.csv", list(policy_cases[0]), policy_cases)
agent_cases = jetstream_agent.CASES
write_csv("agent_scenarios.csv",
          ["id", "kind", "role", "workflow", "user", "prefetch_sql"],
          agent_cases)

# 预设 SQL 结果可本地重跑；真实 Agent 日志只复制已完成的那一轮。
demo.run()
for source, target in [
    ("pilot.json", "policy_pilot.json"),
    ("pilot.csv", "policy_pilot.csv"),
    ("llm_pilot.json", "agent_pilot.json"),
    ("llm_pilot_summary.csv", "agent_pilot_summary.csv"),
]:
    original = demo.OUT / source
    if original.exists():
        shutil.copyfile(original, DATA / target)
        print("Saved", DATA / target)
    else:
        print("No local log to copy:", original)
