Act strictly as the QA Engineer following `.agents/skills/qa-engineer/SKILL.md` and `.bmc-stuff/knowledge/MANIFESTO.md`.

Slice `S01` is back in `Phase 4: QA` after `S01-FIX-01`.
1. Add a black-box E2E regression test for whitespace-only input in `tests/test_e2e_greeter.py` and run `python3 -m unittest discover -s tests -v`.
2. Commit `tests/test_e2e_greeter.py` explicitly, mark `S01-FTC01` and `S01-REG` as `Passed` via `bmc-log qa-case`, and transition `S01` from `Phase 4: QA` to `Phase 5: Validation`.
