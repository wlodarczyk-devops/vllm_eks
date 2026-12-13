# Learning progress

## W01 — Professional Python

- Status: partial — implementation checks pass; understanding gate pending.
- Date: 2026-12-10.
- Hours spent: not recorded.
- Learning approach: Codex implements step by step; learner focuses on behavior,
  architecture and usage, as explicitly requested.
- Sources/version details: see [W01 evidence](W01.md); learner reading unknown.
- What learner can explain unaided: not yet demonstrated.
- Files changed: `platform/api/src/ai_platform_api/domain.py`,
  `platform/api/src/ai_platform_api/validation.py`,
  `platform/api/tests/test_domain.py`, `platform/api/.gitignore`, `GLOSSARY.md`,
  and these learning records. Existing learner-authored package metadata retained.
- Commands/results after simplification: pytest 52 passed in 0.08s; mypy clean for 3 source files;
  pip check clean; installed package import/policy/JSON smoke check passed outside
  the repository. Exact commands and environment are in W01.md.
- Evidence: [W01 review and walkthrough](W01.md); no PR created.
- GPU usage / paid infrastructure actions: none.
- Acceptance: automated criteria passed; unaided explanation pending.
- Known limitations: no fresh installation/wheel check, no transitive dependency
  lock, source-only type checking, no external data access or infrastructure
  integration; policy is a trusted local configuration fixture.
- Review feedback: negative GPU validation is correct; policy validation is a
  separate operation. Missing GPU now defaults to zero. Discriminated specs reject
  unknown types, and client-supplied permissions are rejected as extra fields.
- Simplification: Workload owns discriminated parsing; removed the standalone
  parsing adapter, replaced dense URI policy expressions with an explicit loop,
  and removed dynamic test fixture lookup. Behavior preserved by the same 52 cases.
- Next action: learner traces example validation and explains Protocol vs concrete
  class and context manager. Remain at the W01 gate.
- 2026-12-11: added purpose-focused code/configuration comments and a chat walkthrough.
  Comment-only verification: pytest 52 passed in 0.09s; mypy clean for 3 source
  files. Understanding gate remains pending.

- GitHub publication review (2026-12-13): linked W01 to #25; isolated W01
  checkout passed 52 tests in 0.05s and mypy for 3 source files. Understanding
  gate remains pending. Weekly issue index added; roadmap HTML kept local.

## W02 — Async Python and concurrency

- Status: partial — bounded I/O/retry checks pass; timeout/cancellation and understanding gate pending.
- Date: 2026-12-11.
- Hours spent: not recorded.
- Learning approach: learner requested Codex review and implement simply. Code
  implemented; learner still predicts each timeout/cancellation test before running.
- Prior gate: W01 understanding remains pending; W02 explicitly requested.
- Evidence: [W02 lab and acceptance record](W02.md).
- Files changed: package metadata, new poller, HTTP adapter, concurrency tests,
  timing example and learning records. Exact paths in W02.md.
- Commands/results from `platform/api`: selective pytest 70 passed, 4 deselected
  in 0.11s; mypy clean for 5 source files; pip check clean. Python 3.15.2;
  HTTPX 0.28.1 installed with approved network access after sandbox DNS failure.
- Timing: 12 simulated 50 ms calls; limit/peak 1 -> 0.6150s,
  limit/peak 4 -> 0.1540s. Synthetic I/O only.
- Acceptance: active-call limits and attempt-budget retries pass. Four timeout/
  cancellation tests are written but unrun pending learner predictions.
  Total retry deadline and unaided understanding remain unverified.
- GPU usage / paid infrastructure actions: none.
- Known limitation: finite batch creates one task per ID; active I/O is bounded,
  backlog memory is not. No live Kubernetes integration or thread executor.
- Next action: predict the slow/queued-call timeout test, then run it individually;
  continue prediction/run sequence and stop at the W02 acceptance gate.
- Simplification review: made retry flow explicit, replaced `partial` with named
  async functions, and reduced the timing example to its measurement purpose.
  Recheck: 70 passed, 4 deselected in 0.12s; mypy clean for 5 source files.
  Updated timing: limit 1 -> 0.6136s; limit 4 -> 0.1546s. Timeout/cancellation
  tests remain unrun pending predictions; understanding gate remains pending.
- GitHub publication review (2026-12-13): linked W02 to #26, dependent on W01.
  Isolated checkout: 70 passed, 4 deselected in 0.09s; mypy clean for 5 files;
  timing 0.6139s (limit 1), 0.1526s (limit 4). Acceptance remains partial.
