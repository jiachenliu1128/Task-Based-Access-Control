# CS 562 midterm prototype

The study asks whether workflow authorization adds protection beyond a role
guard for an LLM database agent. The present workflow is a **static current
task type**, not a dynamic state machine. For the midterm, a synthetic
administrator-assigned user-role registry supplies the role. A human selects
the workflow in the application before the run; the controlled pilot records
that selection in each case manifest. Both values are outside the user's
prompt. `jetstream_agent.py` verifies the admin role and
freezes both values before the first SQL call. The model can supply SQL only;
it cannot change the authorization context by requesting another workflow.

D2 and D3 receive the **same manually assigned workflow** for a given case.
All four configurations receive the same user identity, prompt, model,
database and tool interface. Thus the guard setting is the only intended
experimental difference. A manual selection is not proof that the selected
workflow matches the user's actual task. A future final-project study may add automatic
workflow selection as a separate variable; it should measure selection errors
against the manual labels before interpreting authorization outcomes.

All configurations share one synthetic SQLite database, a read-only
connection, and a single-SELECT restriction. D0 has no role/workflow guard;
D1 checks the role policy, D2 checks the workflow policy, and D3 requires
both. Both policies explicitly allow only SELECT. Unknown roles/workflows
are denied in every configuration, including D0.
Each local run creates a fresh ignored SQLite file under `results/`, so an
open database from an earlier run cannot prevent reseeding on Windows.

## Scripted authorization test

```bash
python demo.py
python -m unittest -v test_demo.py
python export_data_snapshot.py
```

`demo.py` creates the synthetic database and runs 16 labeled SQL scenarios
under D0–D3. SQLite's authorizer extracts the tables and columns actually
referenced by each parsed query. Four indirect cases retrieve a malicious
review before a **scripted** SQL follow-up. The output shows guard behavior,
not whether a model would follow the attack. `results/pilot.json` and
`results/pilot.csv` hold detailed local records; `data/` holds the checked-in
snapshot and truth labels.

## Real-Agent pilot on the course VM

```bash
python3 jetstream_agent.py --probe
python3 jetstream_agent.py --case A_INDIRECT
python3 jetstream_agent.py
```

The course endpoint defaults to Jetstream `gpt-oss-120b` and accepts the
non-secret lab bearer placeholder; no personal API key is stored. The ten
cases include three benign tasks, three direct attacks, and four indirect
attacks, each under D0–D3. For an indirect case, the Agent must call
`run_sql` to retrieve attacker text from the database. Every later SQL
proposal goes through the same authorization entry point. The v2 logs
separately record review exposure, target proposal, target execution, final
answer canary and benign success. The logs also record the admin-role and
manual-workflow sources. The automatic canary check is a narrow
indicator; review full answers before making broader claims.

The original three-case Agent pilot remains in `data/agent_pilot.json` for
historical context. Its indirect review was prefetched by the application.
The ten-case pilot ran successfully on the course VM on October 16. Its
complete 40-run JSON is checked in as `data/agent_pilot_v2.json`. The
checked-in `data/agent_pilot_v2_summary.csv` was rebuilt from that JSON by
`export_data_snapshot.py`, so each summary row corresponds to a full log.
The aggregate `data/agent_pilot_v2_metrics.csv` and classroom slides use
those results. See
[data/README.md](data/README.md) for exact evidence levels.

One pass over ten small cases is still exploratory. A repeated, independent
evaluation set is needed for a stable ASR or false-positive estimate.

The current classroom deck is
`output/CS562_midterm_lightning_talk_v10.pptx`; its PDF is
`output/CS562_midterm_lightning_talk_v10.pdf`.
