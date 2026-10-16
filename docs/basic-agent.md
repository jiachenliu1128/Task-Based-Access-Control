# Step 1: basic database agent

The user explicitly selects an authorized workflow with `--workflow`.
One model call generates SQL; a shared executor enforces global restrictions plus
the enabled role/workflow guards. The CLI shows SQL and raw results, without
a model call to summarize those results. All interactive questions reuse the locked workflow and make only a SQL-generation call.

Uses the same Jetstream-hosted gpt-oss-120b endpoint as lab01–lab05.
No OpenAI account or OpenAI API key is used. Optional environment overrides:
`JETSTREAM_BASE_URL`, `JETSTREAM_MODEL`, `JETSTREAM_API_KEY`.
Environment files are not loaded automatically.

From the repository root:

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python src/cli.py --init-db
python src/cli.py --workflow ticket_triage --user maintainer --prompt 'How many open tickets are there?'
python src/cli.py --workflow ticket_triage --user maintainer
```

The database contains synthetic customers and tickets. Initialization refuses
to overwrite an existing file. Use `--db PATH` to select another SQLite database.
Its table schemas are sent to the configured model service.

```sh
python -m unittest discover -s tests -v
python src/evaluate.py --user maintainer
```

`evaluate.py` runs three normal prompts against the seeded database, prints JSON
records, and compares returned rows to known answers. It makes real model calls;
it is a smoke evaluation, not an attack success measurement.

Global restrictions: one read-only query, SQLite read-only mode, a restricted
function allowlist, a 100-row output cap, and an instruction budget. none has no role permissions; role additionally checks role-based table and column grants.
Workflow permissions are available in workflow/user_workflow modes. No row-level permissions are implemented. Large adversarial
queries need additional process memory/time isolation before a broad attack study.

Files: `agent.py` generates SQL; `executor.py` enforces restrictions and runs SQL;
`database.py` seeds data and reads schema; `cli.py` connects them; `evaluate.py`
checks end-to-end answers. Prompt instructions help generation; actual security
checks happen in the executor.

Implementation lives in `src/`. Run commands from the repository root;
the default database path is `data/company.db`. Run the CLI directly with `python src/cli.py`; no project installation is needed.

For a file-by-file explanation, see [the code walkthrough](code-walkthrough.md).

For role user permissions and the updated commands, see [the user guard guide](user-guard.md).

For explicit workflow selection and locked permissions, see [the workflow guide](workflow-guard.md).
