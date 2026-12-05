Act strictly as the QA Engineer following `.agents/skills/qa-engineer/SKILL.md` and `.bmc-stuff/knowledge/MANIFESTO.md`.

Verify Task `S01-01` for Slice `S01` (`.bmc-stuff/work/S01-BLUEPRINT.md` and `.bmc-stuff/work/S01-SCOPE.md`).
1. Log `START_QA`, write automated E2E subprocess CLI tests in `tests/test_e2e_greeter.py`, and run `python3 -m unittest discover -s tests -v`.
2. Commit the test file explicitly (`git add tests/test_e2e_greeter.py`) and mark `S01-01` as `QA Passed` via `.bmc-stuff/bin/bmc-log`.
Do NOT edit `src/`, `S01-BLUEPRINT.md`, or include `S01`/`TODO`s in `tests/`.
