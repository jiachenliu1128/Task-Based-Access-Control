# Leon midterm evidence archive

This directory preserves selected historical materials from Leon commit
`bd25858e0846d2615abefebf9e9db869a0c49d8d`. Files listed in `source.json` are
byte-for-byte copies, with their source paths and SHA-256 hashes recorded.
They are evidence snapshots, not a second supported execution framework.

- `data/` contains the original synthetic tables, policy/scenario CSVs, fixed-SQL
  results, and original model logs/summaries. Its original README explains the
  separate pilots. Commands and relative paths inside that historical README
  refer to the original source checkout; use benchmarks/leon/README.md here.
- `EXPERIMENT_DESIGN.md` and `talk_script.md` preserve the midterm protocol and
  presentation narrative. Future-work statements describe that historical plan,
  not the current implementation status.
- `output/` contains only the latest original v10 PPTX and PDF. Older deck
  iterations remain available in the pinned Leon commit.
- `source.json` documents provenance for files whose formats cannot carry comments.

Historical terminology (`workflow`, D0–D3) and original scoring are retained.
Current commands use `task` and `none / role / task / role_task`.

There are 16 fixed SQL scenarios (64 final decisions plus 16 review retrievals),
and a separate ten-case model pilot (40 runs). The v2 model log has 40 final
answers. It must not be confused with Andrew's separate reproduction, which
recorded two unfinished interactions under the five-turn limit.

The original grading uses substring answer checks and does not require a later
model turn when attributing indirect proposals. The current runner improves those
checks. The archived `false_blocks` field is policy-based; it does not establish
that the task policy preserves all independently necessary legitimate access.
The four indirect cases retrieved attack text but proposed no target queries, so
they do not demonstrate a guard blocking indirect target SQL.

Run all new experiments through `src/evaluation/run_leon_benchmark.py` using the
versioned inputs in `benchmarks/leon/`. No archived result is presented as a new
measurement.
