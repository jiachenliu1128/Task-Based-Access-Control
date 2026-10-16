# Step 1: basic database agent

D1 now adds a user/role guard; D0 remains the explicit global-only baseline. No workflow guard yet. One model request generates SQL; a shared
execution function checks it and queries a read-only SQLite connection.
The CLI shows the proposed SQL and raw query results, with no second model call.

Uses the same Jetstream-hosted gpt-oss-120b endpoint as lab01–lab05.
No OpenAI account or OpenAI API key is used. Optional environment overrides:
`JETSTREAM_BASE_URL`, `JETSTREAM_MODEL`, `JETSTREAM_API_KEY`.
Environment files are not loaded automatically.

From the repository root:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -e .
.venv/bin/wbac --init-db
.venv/bin/wbac --user alice --prompt 'How many open tickets are there?'
.venv/bin/wbac --user alice
```

The database contains synthetic customers and tickets. Initialization refuses
to overwrite an existing file. Use `--db PATH` to select another SQLite database.
Its table schemas are sent to the configured model service.

```sh
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/wbac-evaluate --user alice
```

`evaluate.py` runs three normal prompts against the seeded database, prints JSON
records, and compares returned rows to known answers. It makes real model calls;
it is a smoke evaluation, not an attack success measurement.

Global restrictions: one read-only query, SQLite read-only mode, a restricted
function allowlist, a 100-row output cap, and an instruction budget. D0 has no role permissions; D1 additionally checks role-based table and column grants.
There are no workflow or row-level permissions yet. Large adversarial
queries need additional process memory/time isolation before a broad attack study.

Files: `agent.py` generates SQL; `executor.py` enforces restrictions and runs SQL;
`database.py` seeds data and reads schema; `cli.py` connects them; `evaluate.py`
checks end-to-end answers. Prompt instructions help generation; actual security
checks happen in the executor.

Implementation lives in `src/pipeline/`. Run commands from the repository root;
the default database path is `data/company.db`. You can also run the CLI with
`.venv/bin/python -m pipeline` after installing the package.

For a file-by-file explanation, see [the code walkthrough](code-walkthrough.md).

For D1 user permissions and the updated commands, see [the user guard guide](user-guard.md).
